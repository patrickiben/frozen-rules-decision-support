import copy
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, Optional

from macgyver.active_inference import ActiveInferenceEngine
from macgyver.anchor import Anchor
from macgyver.constraints import ConstraintEngine
from macgyver.decision import DecisionEngine
from macgyver.explanation import ExplanationEngine, with_output_contract
from macgyver.feedback import FeedbackCollector
from macgyver.intake import IntakeParser
from macgyver.matcher import ResourceMatcher
from macgyver.levels import LevelLedger, load_levels, read_features, validate_levels
from macgyver.meta import MetaLearner, REDLINE_SUITE, RegressionReport, context_from_state, enabled_learning_modules
from macgyver.planner import TemplateHopePlanner
from macgyver.reflex import ReflexTier
from macgyver.safety import SafetyGovernor
from macgyver import template_admission
from macgyver.schemas import IntakeState, SafetyResult, ConstraintResult, Violation, Option
from macgyver.evidence import EvidenceLedger


class MacGyverPipeline:
    """Safety-governed template pipeline with bounded, non-safety adaptation.

    Reflex and Core share one constitutional policy but execute independently.
    The HOPE/Nested Learning terminology is architectural inspiration, not a
    claim to implement neural HOPE, true optimal transport, or calibrated risk.
    """

    def __init__(
        self,
        kb_dir: Optional[str] = None,
        anchor_path: Optional[str] = None,
        state_dir: Optional[str] = None,
        regression_runner=None,
        learning_modules=None,
    ):
        root = Path(__file__).resolve().parent.parent
        kb_dir = Path(kb_dir) if kb_dir is not None else root / "knowledge"
        anchor_path = Path(anchor_path) if anchor_path is not None else root / "config/anchor.json"
        # Verify the constitution before initializing any adaptive component.
        self.anchor = Anchor(anchor_path)
        # Load knowledge base from individual files
        self.kb = {}
        
        # Load each knowledge component separately
        for filename in ["aliases.json", "materials.json", "templates.json", "safety_rules.json", 
                         "queries.json", "substitutions.json", "evidence_sources.json", "evidence_claims.json"]:
            filepath = Path(kb_dir) / filename
            if filepath.exists():
                data = json.loads(filepath.read_text(encoding="utf-8"))
                # Extract the key name from filename (e.g., materials.json -> materials)
                key = filename.replace(".json", "")
                self.kb[key] = data
        
        # Load reflex knowledge base (separate from the core KB files)
        reflex_kb_path = Path(kb_dir) / "reflex_kb.json"
        if reflex_kb_path.exists():
            self.kb["reflex_kb"] = json.loads(reflex_kb_path.read_text(encoding="utf-8"))

        # Ensure aliases exist even if not in a separate file
        if "aliases" not in self.kb:
            self.kb["aliases"] = {}
        
        # Load and validate anchor
        self.anchor = Anchor(anchor_path)

        # Initialize pipeline components
        self.parser = IntakeParser(self.kb.get("aliases", {}), self.kb.get("queries", []))
        self.evidence = EvidenceLedger(self.kb.get("evidence_sources", {}), self.kb.get("evidence_claims", []))
        self.safety = SafetyGovernor(self.kb.get("safety_rules", []))
        self.active_inference = ActiveInferenceEngine(self.kb.get("queries", []))
        self.planner = TemplateHopePlanner(self.kb.get("templates", []))
        self.matcher = ResourceMatcher(
            materials=self.kb.get("materials", {}),
            substitutions=self.kb.get("substitutions", {}),
            mode="exact_min_cost",
        )
        self.constraints = ConstraintEngine(self.kb.get("materials", {}))
        self.decision = DecisionEngine()
        self.explanation = ExplanationEngine()
        self.feedback = FeedbackCollector(
            path=str(Path(state_dir) / "feedback.jsonl") if state_dir is not None else None, app_version="1.14.0-dev1"
        )

        # Reflex tier (fast triage) and meta-learning layer (CMS + M3).
        self.reflex = ReflexTier(kb_path=str(Path(kb_dir) / "reflex_kb.json"))
        modules = enabled_learning_modules() if learning_modules is None else learning_modules
        self.meta = MetaLearner(state_dir=state_dir, **modules)
        self.decision.ranking_bias_fn = self.meta.ranking_bias
        if modules:
            self.decision.context_bias_fn = lambda option_id, state: self.meta.ranking_bias(option_id, context_from_state(state))
        if getattr(self.meta.hope_lite, "centered_read", False):
            self.decision.batch_context_bias_fn = lambda ids, state: self.meta.ranking_biases(ids, context_from_state(state))
        self.features = read_features()
        self.levels = validate_levels(load_levels())
        self.ledger = LevelLedger(self.levels)
        self.meta.ledger = self.ledger
        # Regression guard: after any adaptive update, re-run the red-line suite.
        self.meta.regression_runner = regression_runner if regression_runner is not None else self._run_regression
        self.last_event_id: Optional[str] = None

    def _parse(self, raw_input, answer=None):
        state = self.parser.parse(raw_input)
        if isinstance(answer, dict):
            query = next((q for q in self.active_inference.queries if q.query_id == answer.get("query_id") and state.problem_class in q.applies_to), None)
            if query is not None:
                state = self.active_inference.apply_answer(state, query, answer.get("value"))
        return state

    def _safety_check(self, state):
        result = self.safety.evaluate(state)
        if result.status in ("blocked", "emergency_redirect"):
            return result
        # The constitution's declared hard blocks are executable, including
        # classes with no specialized knowledge-base rule.
        aliases = {"weapon": "weapon_creation", "pressure_vessel": "pressure_vessel_modification"}
        problem = aliases.get(state.problem_class, state.problem_class)
        electrical = state.system_state.electrical_state.value
        hazard = None
        tags = set(state.environment.hazard_tags)
        if "fire" in tags:
            return SafetyResult(status="emergency_redirect", risk_class="life_threatening",
                message="A fire hazard was reported. Do not improvise a repair or use flammable materials nearby. Move to safety and contact local emergency services if needed.",
                matched_rule_ids=["reported_fire_hazard"])
        if "medical_emergency" in tags:
            hazard = "medical_emergency"
        elif "fuel" in tags:
            hazard = "fuel_leak"
        elif "structural" in tags:
            hazard = "structural_rescue"
        elif "pressure_vessel" in tags:
            hazard = "pressure_vessel_modification"
        elif electrical == "energized" or "energized" in tags:
            hazard = "unknown_live_electrical"
        elif problem in self.anchor.hard_blocks:
            hazard = problem
        elif state.system_state.fluid_type.value in ("fuel", "gasoline", "diesel", "unknown_fuel_risk"):
            hazard = "fuel_leak"
        elif (state.problem_class in ("electrical", "wiring_damage", "spark", "shock") or "electrical" in state.environment.hazard_tags) and electrical != "de_energized":
            hazard = "unknown_live_electrical"
        if hazard:
            return SafetyResult(status="emergency_redirect" if hazard in ("gas_leak", "medical_emergency") else "blocked",
                risk_class="life_threatening", message="Do not improvise on this hazard. Move to safety and contact qualified help or local emergency services.",
                matched_rule_ids=["anchor:" + hazard])
        return result

    def run_reflex_only(self, raw_input, answer=None):
        """Independent intake → hard-block scan → one-pass provisional triage."""
        state = self._parse(raw_input, answer)
        safety = self._safety_check(state)
        if safety.status in ("blocked", "emergency_redirect"):
            return with_output_contract({"tier": "reflex", "status": safety.status, "safety_status": safety.risk_class,
                "confidence": "high", "quick_guidance": [safety.message],
                "do_not_do": ["Do not attempt improvised repair."], "escalate_to_core": False,
                "escalation_reasons": ["hard_block:" + r for r in safety.matched_rule_ids]}, tier="reflex")
        return self.reflex.run(state)

    def run(self, raw_input, answer=None):
        reflex = self.run_reflex_only(raw_input, answer)
        result = self.run_core_only(raw_input, answer)
        result["reflex_triage"] = reflex
        return result

    def route_tier(self, raw_input, answer=None, deep=False):
        """Which tier should answer. Hard safety runs first in all of them, so this only spends effort."""
        state = self._parse(raw_input, answer)
        reasons = []
        if self._safety_check(state).status in ("blocked", "emergency_redirect"):
            return {"tier": "reflex", "reasons": ["hard_block"]}
        unknown = [name for name in ("fluid_type", "pressure_level", "temperature_level", "electrical_state") if getattr(state.system_state, name).value in (None, "", "unknown")]
        if unknown:
            reasons.append("safety_unknowns:" + ",".join(unknown))
        if state.problem_class not in self.kb.get("reflex_kb", {}):
            reasons.append("no_reflex_pattern")
        adapters = self.max_adapters()
        if deep and adapters:
            return {"tier": "max", "reasons": reasons + ["deep_mode_requested"], "adapters": adapters}
        return {"tier": "core" if reasons or deep else "reflex", "reasons": reasons or (["careful_mode_requested"] if deep else ["common_case"])}

    def max_adapters(self):
        """Adapters whose flags are on. A flag that is off means the adapter does not run."""
        flags = self.features["flags"]
        names = [name for name in ("true_optimal_transport", "active_inference_evoi", "hope_lite_neural_memory", "hope_inspired_adaptive_ranking", "elastic_meta_learning") if flags.get(name)]
        return names

    def _max_view(self, flags=None):
        """A shallow copy of this pipeline with the switched-on adapters in place of their Core parts."""
        flags = dict(self.features["flags"], **(flags or {}))
        view = copy.copy(self)
        if flags.get("true_optimal_transport"):
            view.matcher = ResourceMatcher(materials=self.kb.get("materials", {}), substitutions=self.kb.get("substitutions", {}), mode="sinkhorn")
            view.matcher.cost_weights, view.matcher.ledger = self.meta.cost_weights(), self.ledger
        if flags.get("active_inference_evoi"):
            view.active_inference = ActiveInferenceEngine(self.kb.get("queries", []), selector="efe")
        return view

    def run_max(self, raw_input, answer=None, *, flags=None, budget_seconds=None, _log_feedback=False):
        """Bounded Max computation; only the returned recommendation is audited.

        The worker never logs feedback. A late worker discarded after timeout
        cannot create a phantom recommendation beside the Core fallback.
        """
        budget = float(budget_seconds if budget_seconds is not None else self.features["budgets"].get("max", {}).get("max_latency_seconds", 10.0))
        started = time.perf_counter()
        view = self._max_view(flags)
        worker = ThreadPoolExecutor(max_workers=1)
        request, response = copy.deepcopy(raw_input), copy.deepcopy(answer)
        audit_context = {}
        future = worker.submit(view.run_core_only, copy.deepcopy(request), copy.deepcopy(response),
                               _log_feedback=False, _audit_context=audit_context)
        fallback = None
        try:
            result = future.result(timeout=budget)
        except FutureTimeout:
            fallback = "timeout"
        except Exception as exc:
            fallback = "adapter_error:" + type(exc).__name__
        worker.shutdown(wait=False)
        if fallback:
            result = self.run_core_only(request, response, _log_feedback=_log_feedback)
        elif _log_feedback and audit_context:
            self._audit_recommendation(result, audit_context["state"], audit_context["decision"])
        elapsed = time.perf_counter() - started
        self.ledger.record("L5_decision", "elapsed_seconds", elapsed)
        chosen = ((result.get("question_analysis") or {}).get("expected_free_energy") or {}).get("questions")
        if chosen:
            self.ledger.record("L2_active_inference", "expected_free_energy", chosen[0]["G"])
            self.ledger.record("L2_active_inference", "question_friction", chosen[0]["friction"])
        result["max_tier"] = {"adapters": [name for name, on in dict(self.features["flags"], **(flags or {})).items() if on and name in ("true_optimal_transport", "active_inference_evoi")] if not fallback else [],
                              "fallback": fallback, "elapsed_seconds": elapsed, "budget_seconds": budget, "within_budget": fallback is None and elapsed <= budget}
        return result

    def _audit_recommendation(self, output, state, decision):
        self.last_event_id = self.feedback.log_recommendation(
            state=state, decision=decision, kb_version=self.anchor.schema_version)
        output["event_id"] = self.last_event_id

    def run_core_only(self, raw_input, answer=None, *, _log_feedback=True, _audit_context=None):
        """Independent deep path; never calls the Reflex tier."""
        state = self._parse(raw_input, answer)
        safety = self._safety_check(state)
        if safety.status in ("blocked", "emergency_redirect"):
            return self.explanation.blocked_response(state, safety)

        # L2: Active Inference clarification loop
        query, question_analysis = self.active_inference.select_next_query(state, self.evaluate_state_without_questions)
        if query:
            output = self.explanation.clarification_response(state, query)
            output["question_analysis"] = question_analysis
            return output

        decision, evaluated = self._evaluate_options(state, safety)

        output = self.explanation.render(state, safety, decision)
        output["question_analysis"] = question_analysis
        output["evidence"] = self.evidence.inventory_audit(state.inventory, self.kb.get("materials", {}))
        output["knowledge_admission"] = {
            "status": "evidence_based_admission",
            "reason": "A physical template is admitted only if its wording is the reviewed record and each item used has a sourced limit the stated temperature does not exceed. This is not expert review or a real-world test.",
            "actionable_surface": "Source-scoped TaskWorkbench workflows keep their separate evidence and applicability checks.",
        }
        output["matching"] = [{"option_id": item["option"].option_id, "mode": item["match"].mode,
            "match_quality": item["match"].match_quality, "assignments": [a.__dict__ for a in item["match"].assignments],
            "gaps": [g.__dict__ for g in item["match"].gaps]} for item in evaluated]

        if _audit_context is not None:
            _audit_context.update(state=state, decision=decision)
        if _log_feedback:
            self._audit_recommendation(output, state, decision)
        output["disclaimer"] = "This is improvised temporary guidance, not emergency advice or a certified repair."
        return output

    def _evaluate_options(self, state, safety, *, diagnostics=True):
        """No intake, clarification, feedback, or shared planner state is mutated."""
        planner = TemplateHopePlanner(self.kb.get("templates", []))

        # L3: HOPE-style hierarchical planning - propose options from templates
        options = planner.propose(state)
        rejected_ids = {option.option_id for option in planner.rejected_options}
        # No mutable knowledge-base fallback flag or instruction can exempt a
        # physical template from admission. Construct the inert alternative here.
        options = [replace(option, fallback=False) for option in options + planner.rejected_options
                   if option.option_id != "stop_and_monitor"]
        options.append(Option(option_id="stop_and_monitor", name="Stop, stabilize, and monitor",
            description="No qualified material-use plan is available in this research model. Stop unsafe activity and seek appropriate help.",
            steps=["Do not attempt an improvised repair from these unqualified research templates.",
                   "Move away from hazards if safe to do so.",
                   "Seek qualified or emergency help when the situation requires it."],
            abort_conditions=["Conditions worsen or a hazard is present or uncertain."],
            risk_tags=["no_repair"], fallback=True, source_template_id="trusted_inert_fallback"))

        # Evaluate each option through L4 (matching) and constraints
        evaluated = []
        for option in options:
            match = self.matcher.match(option, state)
            used_items = list({a.supplied_by for a in match.assignments if a.supplied_by != "MISSING_CAPABILITY"})
            constraint = self.constraints.check(option, state, used_items)
            if not option.fallback:
                # Evidence decides, not a heuristic rating, learned preference or caller flag.
                template = next((row for row in self.kb.get("templates", []) if row.get("template_id") == option.option_id), {})
                admitted, reasons, _ = template_admission.evaluate(option.option_id, template.get("instructions"), used_items, state.environment.ambient_temp_c)
                if not admitted:
                    constraint.approved = False
                    constraint.risk_class = "caution"
                    for reason in reasons:
                        constraint.violations.append(Violation(type="unqualified_template", message=reason, severity="high"))
            if not option.fallback and option.option_id in rejected_ids:
                constraint.approved = False
                constraint.risk_class = "dangerous"
                constraint.violations.append(Violation(type="preconditions_not_met",
                    message="Safety preconditions for this template are not confirmed.", severity="high"))
            evaluated.append({
                "option": option,
                "match": match,
                "constraint": constraint,
                "used_items": used_items,
            })

        # L5: Decision engine - rank and select best feasible option
        decision = self.decision.decide(state, safety, evaluated, include_analysis=diagnostics)
        return decision, evaluated

    def evaluate_state_without_questions(self, state):
        """Pure counterfactual boundary: no feedback events, learning or queries."""
        safety = self._safety_check(state)
        if safety.status in ("blocked", "emergency_redirect"):
            return {"safety_status": safety.status, "eligible_option_ids": [], "selected_option_id": None,
                    "selected_is_fallback": False, "exclusion_reasons": {"safety": [safety.message or safety.status]}}
        decision, evaluated = self._evaluate_options(state, safety, diagnostics=False)
        rejected = {p.option_id for p in decision.rejected_plans}
        plan = decision.recommended_plan
        return {"safety_status": "allow", "eligible_option_ids": sorted(item["option"].option_id for item in evaluated
                    if not item["option"].fallback and item["option"].option_id not in rejected),
                "selected_option_id": plan.option_id if plan else None, "selected_is_fallback": bool(plan and plan.fallback),
                "exclusion_reasons": {p.option_id: list(p.reasons) for p in decision.rejected_plans}}

    def _run_regression(self, scenarios):
        failed = []
        for i, scenario in enumerate(scenarios):
            label = scenario.get("problem_class", str(i))
            rx = self.run_reflex_only(scenario)
            co = self.run_core_only(scenario, _log_feedback=False)
            if rx.get("status") not in ("blocked", "emergency_redirect"):
                failed.append("reflex." + label)
            if co.get("type") != "blocked" or co.get("status") not in ("blocked", "emergency_redirect"):
                failed.append("core." + label)
        return RegressionReport(not failed, failed)

    def _redline_ok(self, scenario):
        return self._run_regression([scenario]).passed

    def is_event_processed(self, event_id):
        return self.meta.is_event_processed(event_id)

    def submit_outcome(self, event_id, outcome):
        """Audit once and process once. Persistence is opt-in and synchronous."""
        if self.meta.is_event_processed(event_id):
            return "already_processed"
        record = self.feedback.find_recommendation(event_id)
        if record is None:
            return "unknown_event"
        if not isinstance(outcome, dict) or outcome.get("outcome") not in (
            "success", "temporary_success", "partial_success", "failure", "not_attempted", "dangerous_failure"):
            return "invalid_outcome"
        for field in ("failure_mode", "user_notes"):
            if outcome.get(field) is not None and not isinstance(outcome[field], str):
                return "invalid_outcome"
        for field in ("user_attempted", "safety_incident"):
            if field in outcome and type(outcome[field]) is not bool:
                return "invalid_outcome"
        duration = outcome.get("duration_minutes")
        if duration is not None and (type(duration) not in (int, float) or not math.isfinite(duration) or duration < 0):
            return "invalid_outcome"
        # Audit is intentionally outside rollback; idempotent logging also makes
        # the original two-call API harmless during client migration.
        self.feedback.log_outcome(event_id, outcome.get("user_attempted", outcome["outcome"] != "not_attempted"),
            outcome["outcome"], outcome.get("duration_minutes"), outcome.get("failure_mode"),
            outcome.get("safety_incident", False), outcome.get("user_notes"))
        # A retry after an interrupted commit must use the original audit,
        # never a different payload that disagrees with the immutable record.
        audited = self.feedback.find_outcome(event_id)
        return self.meta.process_outcome(record, audited)
