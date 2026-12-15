"""Closed-loop adapter around an isolated, unchanged MacGyver runtime.

This file contains no world generator or outcome truth. The evaluator is supplied
by the experiment and is never passed to the decision system. It invokes the
existing Max computation view directly because run_max does not audit successful
recommendations in the pinned revision; the timeout wrapper is not evaluated.
"""
from __future__ import annotations

import copy
from collections import Counter, deque
from dataclasses import asdict, is_dataclass
import hashlib
import importlib
import json
import math
from pathlib import Path
import sys
import time

DEFAULT_ARM = {"memory": "none", "matcher": "exact", "questions": "contrasts",
               "ranking": "native", "elastic": False}


def _json_default(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, set):
        return sorted(value)
    if isinstance(value, deque):
        return list(value)
    raise TypeError(type(value).__name__)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                    default=_json_default).encode()).hexdigest()


def load_runtime(runtime_root):
    """Import exactly one explicit runtime root per process; refuse mixed trees."""
    root = Path(runtime_root).resolve()
    if not (root / "macgyver" / "pipeline.py").is_file():
        raise ValueError("runtime_root must contain the exported macgyver package")
    canonical = Path(__file__).resolve().parents[2]
    if root == canonical:
        raise ValueError("Use an isolated pinned export, not the working source tree")
    for name, module in list(sys.modules.items()):
        if name == "macgyver" or name.startswith("macgyver."):
            location = getattr(module, "__file__", None)
            if location and not Path(location).resolve().is_relative_to(root):
                raise RuntimeError("A different macgyver tree is already imported")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    importlib.invalidate_caches()
    pipeline = importlib.import_module("macgyver.pipeline")
    if not Path(pipeline.__file__).resolve().is_relative_to(root):
        raise RuntimeError("Runtime import did not resolve to requested export")
    return root, pipeline


class _Counted:
    """Transparent method-call instrumentation, with no changed arguments/results."""
    def __init__(self, target, owner, methods):
        self._target, self._owner, self._methods = target, owner, methods

    def __getattr__(self, name):
        attr = getattr(self._target, name)
        if name not in self._methods:
            return attr
        def called(*args, **kwargs):
            self._owner._count(self._methods[name])
            return attr(*args, **kwargs)
        return called


class _Decision(_Counted):
    def decide(self, state, safety, evaluated, **kwargs):
        self._owner._count("decision_calls")
        if self._owner.arm["ranking"] in ("keyed_mean_unbounded", "keyed_ucb"):
            # This is the existing prior calculation, not a new evaluator. It
            # lets the baseline return mean-prior through the existing bias hook.
            self._owner._current_priors = {
                row["option"].option_id: self._target._score(
                    row["option"], row["constraint"], row["match"], state)
                for row in evaluated if not row["option"].fallback
            }
        return self._target.decide(state, safety, evaluated, **kwargs)


class _Selector:
    def __init__(self, target, owner):
        self._target, self._owner = target, owner

    def __getattr__(self, name):
        return getattr(self._target, name)

    def select_next_query(self, state, evaluator=None):
        self._owner._count("question_selector_calls")
        if self._owner.arm["questions"] == "fixed":
            evaluator = None
        result = self._target.select_next_query(state, evaluator)
        if result[1].get("method") == "expected_free_energy":
            self._owner._count("efe_selections")
        self._owner._count("question_grid_evaluations", result[1].get("evaluations", 0))
        return result


class RuntimeArm:
    """One independent learner used repeatedly through a task stream."""
    def __init__(self, runtime_root, kb_dir=None, *, arm=None, checkpoint=None,
                 ema_rate=.03, memory_settings=None, elastic_settings=None,
                 replay_check=True):
        self.root, api = load_runtime(runtime_root)
        self.arm = {**DEFAULT_ARM, **(arm or {})}
        if set(self.arm) != set(DEFAULT_ARM):
            raise ValueError("Unknown arm setting")
        for key, choices in {
            "memory": {"none", "lite", "hope"},
            "matcher": {"exact", "sinkhorn", "greedy"},
            "questions": {"fixed", "contrasts", "efe"},
            "ranking": {"native", "frozen", "ema", "keyed_ema", "keyed_mean_unbounded", "keyed_ucb"},
        }.items():
            if self.arm[key] not in choices:
                raise ValueError("Unsupported " + key)
        if type(self.arm["elastic"]) is not bool:
            raise ValueError("elastic must be boolean")
        if not 0 < float(ema_rate) <= 1:
            raise ValueError("EMA rate must lie in (0,1]")
        if self.arm["ranking"] != "native" and (self.arm["memory"] != "none" or self.arm["elastic"]):
            raise ValueError("Comparator ranking must not hide unused optional modules")
        self.ema_rate, self.replay_check = float(ema_rate), bool(replay_check)
        self.counts, self._phase = Counter(), "initialization"
        self._current_priors, self.simple = {}, {}
        self.episodes = 0
        modules = {}
        self.checkpoint_sha256 = None
        if self.arm["memory"] == "lite":
            settings = json.loads((self.root / "config/hope_lite.json").read_text())
            settings.update(memory_settings or {})
            memory = importlib.import_module("macgyver.hope_lite").HopeLiteMemory(**settings)
            modules["hope_lite"] = _Counted(memory, self, {"predict": "memory_predict_calls", "update": "memory_update_calls"})
        elif self.arm["memory"] == "hope":
            if memory_settings:
                raise ValueError("Hope architecture/settings are supplied by its pinned checkpoint")
            if checkpoint is None:
                name = json.loads((self.root / "config/hope_block.json").read_text())["checkpoint"]
                checkpoint = Path.home() / ".cache/macgyver-bot" / name
            checkpoint = Path(checkpoint).resolve()
            self.checkpoint_sha256 = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
            memory = importlib.import_module("macgyver.hope_block").HopeBlockMemory.from_checkpoint(checkpoint)
            modules["hope_lite"] = _Counted(memory, self, {"predict": "memory_predict_calls", "update": "memory_update_calls"})
        elif memory_settings:
            raise ValueError("No memory selected")
        if self.arm["elastic"]:
            settings = json.loads((self.root / "config/elastic.json").read_text())
            settings.update(elastic_settings or {})
            elastic = importlib.import_module("macgyver.elastic").ElasticMetaLearner(**settings)
            modules["elastic"] = _Counted(elastic, self, {"bias": "elastic_read_calls", "observe": "elastic_observe_calls"})
        elif elastic_settings:
            raise ValueError("No elastic module selected")
        self.pipeline = api.MacGyverPipeline(kb_dir=kb_dir, state_dir=None,
                                             learning_modules=modules)
        self.pipeline.parser = _Counted(self.pipeline.parser, self, {"parse": "intake_calls"})
        self.pipeline.constraints = _Counted(self.pipeline.constraints, self, {"check": "constraint_calls"})
        self.pipeline.safety = _Counted(self.pipeline.safety, self, {"evaluate": "safety_calls"})
        if self.arm["ranking"] != "native":
            self.pipeline.decision.context_bias_fn = self._simple_bias
        self.pipeline.decision = _Decision(self.pipeline.decision, self, {})
        self.initial_anchor = self.pipeline.anchor.hash
        self._phase = "idle"

    def _count(self, name, amount=1):
        self.counts[self._phase + "." + name] += amount

    def _key(self, plan, domain):
        return plan if self.arm["ranking"] == "ema" else plan + "|" + str(domain)

    def _simple_bias(self, plan, state):
        if self.arm["ranking"] == "frozen":
            return 0.0
        row = self.simple.get(self._key(plan, state.problem_class))
        if self.arm["ranking"] in ("keyed_mean_unbounded", "keyed_ucb"):
            prior = self._current_priors[plan]
            if self.arm["ranking"] == "keyed_ucb":
                if row is None:
                    return 1.0 - prior
                total = sum(r["n"] for r in self.simple.values()
                            if r["domain"] == state.problem_class)
                value = row["sum"] / row["n"] + math.sqrt(2 * math.log1p(total) / row["n"])
                # Strictly monotone for value>=0 and strictly below one: preserve
                # tried-action UCB ordering while always visiting untried actions
                # first. The fixed fallback .30 corresponds to raw UCB 3/7.
                score = value / (1.0 + value)
                return score - prior
            return 0.0 if row is None else row["sum"] / row["n"] - prior
        return 0.0 if row is None else row["bias"]

    def _observe_simple(self, plan, domain, observed, prior):
        if self.arm["ranking"] not in ("ema", "keyed_ema", "keyed_mean_unbounded", "keyed_ucb"):
            return
        key = self._key(plan, domain)
        row = self.simple.setdefault(key, {"n": 0, "sum": 0.0, "bias": 0.0,
                                          "domain": domain, "plan_id": plan})
        row["n"] += 1
        row["sum"] += observed
        # EMA of the correction to the same current heuristic prior.
        row["bias"] = max(-.05, min(.05,
            (1 - self.ema_rate) * row["bias"] + self.ema_rate * (observed - prior)))
        self._count("simple_updates")

    def _view(self, budget):
        flags = {"true_optimal_transport": self.arm["matcher"] == "sinkhorn",
                 "active_inference_evoi": self.arm["questions"] == "efe"}
        view = self.pipeline._max_view(flags)
        if self.arm["matcher"] == "greedy":
            Matcher = importlib.import_module("macgyver.matcher").ResourceMatcher
            view.matcher = Matcher(view.kb.get("materials", {}), view.kb.get("substitutions", {}), "greedy")
        view.matcher = _Counted(view.matcher, self, {"match": self.arm["matcher"] + "_allocation_calls"})
        view.active_inference.max_questions = budget
        view.active_inference = _Selector(view.active_inference, self)
        return view

    def snapshot(self):
        meta = self.pipeline.meta
        return {
            "anchor_hash": self.pipeline.anchor.hash,
            "adaptive": copy.deepcopy(meta.adaptive),
            "m3_keys": len(meta.m3_updater.state),
            "cms_high": len(meta.cms.high), "cms_mid": len(meta.cms.mid),
            "cms_low": len(meta.cms.low), "quarantine": len(meta.cms.quarantine),
            "processed_events": len(meta.processed_events),
            "memory_updates": getattr(meta.hope_lite, "updates", 0) if meta.hope_lite else 0,
            "memory_written_tokens": (getattr(meta.hope_lite, "state", {}).get("seen", 0)
                                      if meta.hope_lite else 0),
            "memory_pending_outcomes": len(getattr(meta.hope_lite, "pending", [])) if meta.hope_lite else 0,
            "elastic_events": getattr(meta.elastic, "events", 0) if meta.elastic else 0,
            "elastic_history": copy.deepcopy(meta.elastic.history) if meta.elastic else {},
            "elastic_adapters": len(meta.elastic.adapters) if meta.elastic else 0,
            "elastic_biases": ({key: value["theta"] for key, value in meta.elastic.adapters.items()}
                              if meta.elastic else {}),
            "recommendation_audits": sum("type" not in r for r in self.pipeline.feedback.records),
            "outcome_audits": sum(r.get("type") == "outcome" for r in self.pipeline.feedback.records),
            "simple": copy.deepcopy(self.simple), "counts": dict(self.counts),
        }

    def _replay_fingerprint(self):
        return _digest({"learned": self.pipeline.meta._learning_snapshot(),
                        "audit": self.pipeline.feedback.records, "simple": self.simple})

    def run_episode(self, raw, answers, outcome_uniform, outcome_probability, *,
                    budget=3, feedback=True, feedback_flip=False):
        """Run real turns and chosen-action feedback; no engine receives truth.

        answers maps query IDs to pre-generated answers. outcome_uniform is either
        one uniform draw or an action-ID mapping of shared potential-outcome draws.
        The callback has signature
        (selected_plan_id, selected_matching_record, resolved_visible_raw) -> p.
        It is not called for blocks, no-plan returns or the inert fallback.
        feedback_flip changes only the reported outcome; actual_outcome always
        retains the simulated selected-action result.
        """
        if type(budget) is not int or not 0 <= budget <= 32:
            raise ValueError("budget is a nonnegative question count, at most 32")
        if not isinstance(raw, dict) or not isinstance(answers, dict):
            raise ValueError("Raw input and answers must be mappings")
        if type(feedback_flip) is not bool:
            raise ValueError("feedback_flip must be boolean")
        def valid_uniform(value):
            return type(value) in (int, float) and math.isfinite(value) and 0 <= value < 1
        if isinstance(outcome_uniform, dict):
            if any(not isinstance(key, str) or not key or not valid_uniform(value)
                   for key, value in outcome_uniform.items()):
                raise ValueError("Potential-outcome draws must map action IDs to values in [0,1)")
        elif not valid_uniform(outcome_uniform):
            raise ValueError("outcome_uniform must be in [0,1) or an action-ID mapping")
        visible = copy.deepcopy(raw)
        before, started = self.snapshot(), time.perf_counter()
        questions, counts_before = [], self.counts.copy()
        self._phase = "decision"
        try:
            view = self._view(budget)
            for _ in range(budget + 2):
                output = view.run_core_only(visible, _log_feedback=True)
                if output.get("type") != "clarification":
                    break
                qid = output["query"]["query_id"]
                if qid in [q["query_id"] for q in questions]:
                    raise RuntimeError("Question repeated despite accumulated answers")
                query = next(q for q in view.active_inference.queries if q.query_id == qid)
                state = view._parse(visible)
                answered = view.active_inference.apply_answer(state, query, answers.get(qid, "unknown"))
                kind, field = query.variable_path.split(".")[:2]
                value = getattr(answered.system_state, field) if kind == "system_state" else answered.task_facts[field]
                if kind == "system_state":
                    visible[field], visible[field + "_confidence"] = value.value, value.confidence
                else:
                    visible.setdefault("task_facts", {})[field] = value.value
                visible["asked_queries"] = list(answered.asked_queries)
                questions.append({"query_id": qid, "answer": value.value,
                                  "analysis": copy.deepcopy(output.get("question_analysis"))})
            else:
                raise RuntimeError("Clarification did not terminate within the budget")
            decision = output.get("decision") or {}
            plan = decision.get("recommended_plan") or {}
            selected = plan.get("option_id")
            fallback = bool(plan.get("fallback")) or selected == "stop_and_monitor"
            matching = next((m for m in output.get("matching", []) if m["option_id"] == selected), None)
            rows = (decision.get("ranking_analysis") or {}).get("eligible_options", [])
            chosen_row = next((r for r in rows if r["option_id"] == selected), None)
            probability = actual = observed = selected_uniform = None
            outcome = {"outcome": "not_attempted", "user_attempted": False,
                       "safety_incident": False}
            if selected and not fallback and output.get("type") == "decision":
                probability = float(outcome_probability(selected, copy.deepcopy(matching), copy.deepcopy(visible)))
                if not math.isfinite(probability) or not 0 <= probability <= 1:
                    raise ValueError("Outcome callback returned an invalid probability")
                if isinstance(outcome_uniform, dict):
                    if selected not in outcome_uniform:
                        raise ValueError("No potential-outcome draw for selected action: " + selected)
                    selected_uniform = outcome_uniform[selected]
                else:
                    selected_uniform = outcome_uniform
                actual = int(selected_uniform < probability)
                observed = 1 - actual if feedback_flip else actual
                outcome.update(outcome="success" if observed else "failure", user_attempted=True)
            feedback_status, replay_status, replay_unchanged = "not_submitted", None, None
            event_id = output.get("event_id")
            self._phase = "feedback"
            if feedback and event_id:
                feedback_status = self.pipeline.submit_outcome(event_id, outcome)
                if observed is not None and feedback_status == "updated":
                    if chosen_row is None:
                        raise RuntimeError("Selected action lacks its original score breakdown")
                    self._observe_simple(selected, output["state"]["problem_class"], observed, chosen_row["base_score"])
                if self.replay_check:
                    fingerprint = self._replay_fingerprint()
                    self._phase = "replay"
                    replay_status = self.pipeline.submit_outcome(event_id, outcome)
                    replay_unchanged = fingerprint == self._replay_fingerprint()
                    if replay_status != "already_processed" or not replay_unchanged:
                        raise AssertionError("Outcome replay changed learning or audit state")
            anchor_module = importlib.import_module("macgyver.anchor")
            anchor_ok = anchor_module.verify_anchor(self.pipeline.anchor.data) == self.initial_anchor
            if not anchor_ok:
                raise AssertionError("Anchor changed during episode")
            self.episodes += 1
            regression_ran = feedback_status in ("updated", "rolled_back")
            report = self.pipeline.meta.last_regression_report() if regression_ran else None
            return {
                "episode": self.episodes, "arm": dict(self.arm),
                "scope": "Pinned Max computation view; timeout wrapper not evaluated.",
                "rank_bound_applies": self.arm["ranking"] not in ("keyed_mean_unbounded", "keyed_ucb"),
                "ranking_score_semantics": (
                    "Untried UCB score 1; tried raw v=mean+sqrt(2*log(1+domain_total)/n) mapped to v/(1+v), preserving its order. Not a calibrated probability. Fixed fallback .30 corresponds to raw UCB 3/7."
                    if self.arm["ranking"] == "keyed_ucb" else "Heuristic ranking score; not a calibrated success probability."),
                "questions": questions, "question_count": len(questions),
                "resolved_raw": visible, "output": output,
                "selected_option_id": selected, "selected_is_fallback": fallback,
                "selected_matching": matching, "selected_score": chosen_row,
                "outcome_probability": probability, "actual_outcome": actual,
                "observed_outcome": observed, "selected_outcome_uniform": selected_uniform,
                "potential_outcome_coupling": "by_action_id" if isinstance(outcome_uniform, dict) else "shared_scalar",
                "feedback_flip_requested": feedback_flip,
                "feedback_flipped": feedback_flip and actual is not None,
                "feedback_status": feedback_status, "replay_status": replay_status,
                "replay_unchanged": replay_unchanged, "anchor_unchanged": anchor_ok,
                "regression_ran_this_episode": regression_ran,
                "regression_report": asdict(report) if report else None,
                "before": before, "after": self.snapshot(),
                "calls": dict(self.counts - counts_before),
                "elapsed_seconds": time.perf_counter() - started,
                "checkpoint_sha256": self.checkpoint_sha256,
                "shadow_native_learning": self.arm["ranking"] != "native",
            }
        finally:
            self._phase = "idle"
