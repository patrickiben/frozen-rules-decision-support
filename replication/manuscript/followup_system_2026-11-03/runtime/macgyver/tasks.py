"""Evidence-bound practical tasks with explicit intermediate resources.

These are narrow source-scoped workflows, not generated repair instructions.
Facts, hazard blocks and operators are declared in knowledge/task_definitions.json;
this module only interprets those declarations. Operator IDs sort into the
preferred display order among otherwise equal sequences. The same question policy
and resource-conserving sequence solver are exercised by the interface, the
exported audit, and the independent benchmarks.
"""
import copy
import json
import math
from pathlib import Path

from macgyver.active_inference import ActiveInferenceEngine
from macgyver.evidence import EvidenceLedger
from macgyver.intake import IntakeParser
from macgyver.sequence_planner import plan_sequence

KNOWLEDGE_ROOT = Path(__file__).resolve().parents[1] / "knowledge"
TASK_DEFINITIONS = json.loads((KNOWLEDGE_ROOT / "task_definitions.json").read_text(encoding="utf-8"))
REPORTED_HAZARD = "A reported hazard is outside these ordinary workflows. Stop and use qualified help as appropriate."


def _queries(definitions=TASK_DEFINITIONS):
    result = []
    for task_id, definition in definitions.items():
        for fact in definition["facts"]:
            result.append({"query_id": f"{task_id}_{fact['id']}", "variable_path": f"task_facts.{fact['id']}.value",
                "question": fact["label"] + "?", "why_it_matters": fact["why"],
                "answer_options": fact["options"], "safe": True,
                "safety_critical": bool(fact.get("safety_critical")),
                "friction_cost": .05, "applies_to": [task_id]})
    return result


def holds(rule, fact, resources):
    """Evaluate a declared condition; a rule this interpreter cannot read fails closed."""
    if rule is None:
        return True
    if "all" in rule:
        return all(holds(part, fact, resources) for part in rule["all"])
    if "any" in rule:
        return any(holds(part, fact, resources) for part in rule["any"])
    if "not" in rule:
        return not holds(rule["not"], fact, resources)
    if "fact" in rule:
        if "eq" in rule:
            return fact(rule["fact"]) == rule["eq"]
        if "in" in rule:
            return fact(rule["fact"]) in rule["in"]
    if "resource" in rule:
        if "lt" in rule:
            return resources.get(rule["resource"], 0) < rule["lt"]
        if "gte" in rule:
            return resources.get(rule["resource"], 0) >= rule["gte"]
    return False


class TaskWorkbench:
    def __init__(self, knowledge_dir=None):
        root = Path(knowledge_dir) if knowledge_dir else KNOWLEDGE_ROOT
        self.definitions = json.loads((root / "task_definitions.json").read_text(encoding="utf-8"))
        self.evidence = EvidenceLedger(json.loads((root / "evidence_sources.json").read_text(encoding="utf-8")),
                                       json.loads((root / "evidence_claims.json").read_text(encoding="utf-8")))
        # Explicitly reviewed task-rule semantics. Source changes require review
        # of the consuming rule, not merely another internally consistent value.
        self.evidence_contract = json.loads((root / "task_evidence_contract.json").read_text(encoding="utf-8"))
        self.queries = _queries(self.definitions)
        self.parsers = {task_id: IntakeParser({}, [q for q in self.queries if task_id in q["applies_to"]])
                        for task_id in self.definitions}
        self.question_engine = ActiveInferenceEngine(self.queries, max_questions=5)

    def _normalize(self, raw):
        if not isinstance(raw, dict) or raw.get("task_id") not in self.definitions:
            raise ValueError("Choose a supported task.")
        task_id = raw["task_id"]
        definition = self.definitions[task_id]
        time = raw.get("time_budget_minutes", definition["default_time"])
        if type(time) not in (int, float) or not math.isfinite(time) or not 0 <= time <= 10080:
            raise ValueError("Time budget must be a finite number from 0 through 10080 minutes.")
        resource_input = raw.get("resources", {})
        if not isinstance(resource_input, dict):
            raise ValueError("Resources must be a quantity mapping.")
        resources = {}
        for resource in definition["resources"]:
            value = resource_input.get(resource["id"], 0)
            if type(value) not in (int, float) or not math.isfinite(value) or value != int(value) or not 0 <= value <= resource["max"]:
                raise ValueError(f"{resource['label']} needs a whole quantity between 0 and {resource['max']}.")
            resources[resource["id"]] = int(value)
        priorities = {}
        if not isinstance(raw.get("priorities", {}), dict):
            raise ValueError("Priorities must be a goal-to-value mapping.")
        if not isinstance(raw.get("asked_queries", []), list) or any(not isinstance(x, str) for x in raw.get("asked_queries", [])):
            raise ValueError("Asked queries must be a list of question IDs.")
        if not isinstance(raw.get("task_facts", {}), dict):
            raise ValueError("Task facts must be a mapping.")
        if not isinstance(raw.get("hazard_tags", []), list) or any(not isinstance(x, str) for x in raw.get("hazard_tags", [])):
            raise ValueError("Hazard tags must be a list of observed hazards.")
        for goal in definition["goal_priorities"]:
            value = raw.get("priorities", {}).get(goal["id"], goal["default"])
            if type(value) not in (int, float) or not math.isfinite(value) or not 1 <= value <= 10:
                raise ValueError("Goal priorities must be finite values from 1 through 10.")
            priorities[goal["id"]] = float(value)
        return {"task_id": task_id, "resources": resources, "time_budget_minutes": float(time),
                "task_facts": copy.deepcopy(raw.get("task_facts", {})), "priorities": priorities,
                "hazard_tags": list(raw.get("hazard_tags", [])),
                "asked_queries": list(raw.get("asked_queries", [])), "problem_text": str(raw.get("problem_text", ""))[:4000]}

    @staticmethod
    def _fact(state, name):
        fact = state.task_facts.get(name)
        return fact.value if fact else "unknown"

    def _block(self, state):
        if state.environment.hazard_tags:
            return {"message": REPORTED_HAZARD, "claims": []}
        for block in self.definitions[state.problem_class].get("blocks", []):
            if holds(block["when"], lambda name: self._fact(state, name), {}):
                return block
        return None

    def _claim_problems(self, claim_id, context, memo):
        """Why this claim cannot support a step; evidence cannot change within one run."""
        key = (claim_id, json.dumps(context, sort_keys=True))
        if key in memo:
            return memo[key]
        problems = []
        record = self.evidence.inspect(claim_id)
        expected = self.evidence_contract.get(claim_id)
        if not record["qualified"]:
            problems.append(f"Evidence {claim_id} is {record['status']}.")
        elif expected is None or any(json.dumps(record.get(k), sort_keys=True) != json.dumps(v, sort_keys=True) for k, v in expected.items()):
            problems.append(f"Evidence {claim_id} no longer matches the reviewed task rule; review the rule before use.")
        else:
            resolved = self.evidence.resolve(record["subject"], record["property"], context=context, expected_unit=record.get("unit"))
            if not resolved["qualified"]:
                problems.append(f"Evidence {claim_id} cannot qualify this task: {resolved['status']}.")
        memo[key] = problems
        return problems

    def _duration(self, declared):
        """Minutes for this step; a source-bound period withholds the step if its claim fails."""
        if not isinstance(declared, dict):
            return float(declared), True
        record = self.evidence.inspect(declared["claim"])
        valid = record.get("qualified") and record.get("unit") == declared["unit"] and type(record.get("value")) in (int, float)
        return (float(record["value"]) * declared["multiply"] if valid else float(declared["fallback"])), bool(valid)

    def _operators(self, state, priorities, resources, memo):
        """Preconditions and effects are explicit; source scope is enforced here."""
        definition = self.definitions[state.problem_class]
        fact = lambda name: self._fact(state, name)
        steps = []
        used_claims = set(definition.get("extra_claims", []))
        for caution in definition.get("cautions", []):
            used_claims.update(caution.get("claims", []))
        for spec in definition["operators"]:
            claims = spec.get("claims", [])
            used_claims.update(claims)
            context = {key: fact(value["fact"]) if isinstance(value, dict) else value for key, value in spec.get("context", {}).items()}
            evidence_reasons = [problem for claim_id in claims for problem in self._claim_problems(claim_id, context, memo)]
            duration, duration_supported = self._duration(spec.get("duration", 1))
            consumes = dict(spec.get("consumes", {}))
            for branch in spec.get("consumes_when", []):
                if holds(branch["when"], fact, resources):
                    consumes.update(branch["consumes"])
            goal_id = spec["id"] if spec.get("goal") else spec.get("achieves")
            steps.append({"id": spec["id"], "name": spec["name"], "instruction": spec["instruction"], "consumes": consumes,
                "produces": dict(spec.get("produces", {})), "tools": dict(spec.get("tools", {})), "prerequisites": list(spec.get("parents", [])),
                "duration": duration, "value": priorities.get(goal_id, 0) if goal_id else 0, "goal_id": goal_id,
                "duration_basis": "source" if isinstance(spec.get("duration"), dict) or spec.get("duration_basis") == "source" else "estimate",
                "approved": bool(holds(spec.get("conditions"), fact, resources) and duration_supported and not evidence_reasons),
                "exclusive_group": spec.get("group"),
                "withheld_reason": "; ".join(evidence_reasons) if evidence_reasons else spec.get("reason", "Required task facts are not confirmed."),
                "evidence_claim_ids": list(claims), "applicability_context": context})
        return steps, sorted(used_claims)

    def _solve(self, state, resources, priorities, budget, memo):
        operators, claim_ids = self._operators(state, priorities, resources, memo)
        plan = plan_sequence(operators, resources, budget, goals=[step["id"] for step in operators if step["goal_id"]])
        plan["total_value"] = plan["goal_value"]
        plan["optimality_gap"] = plan["absolute_optimality_gap_bound"]
        names = {step["id"]: step["name"] for step in operators}
        for omitted in plan["unmet_steps"]:
            omitted["name"] = names[omitted["id"]]
        return plan, operators, claim_ids

    def _deadline_reason(self, definition, clean):
        for note in definition.get("deadline_notes", []):
            if clean["time_budget_minutes"] < note["below_minutes"]:
                record = self.evidence.inspect(note["claim"])
                if record.get("qualified") and record.get("value") == note["value"] and record.get("unit") == note["unit"]:
                    return note["message"].format(minutes=f"{clean['time_budget_minutes']:g}")
        return None

    def run(self, raw, *, question_policy="adaptive"):
        clean = self._normalize(raw)
        definition = self.definitions[clean["task_id"]]
        memo = {}
        state = self.parsers[clean["task_id"]].parse({"problem_class": clean["task_id"], "task_facts": clean["task_facts"],
            "asked_queries": clean["asked_queries"], "problem_text": clean["problem_text"], "hazard_tags": clean["hazard_tags"]})
        block = self._block(state)
        if block:
            return {"type": "blocked", "message": block["message"], "input": clean,
                    "evidence": [self.evidence.inspect(key) for key in block.get("claims", [])]}

        def evaluator(counterfactual):
            blocked = self._block(counterfactual)
            if blocked:
                return {"safety_status": "blocked", "eligible_option_ids": [], "selected_option_id": None,
                        "selected_is_fallback": False, "exclusion_reasons": {"scope": [blocked["message"]]}}
            solution, operators, _ = self._solve(counterfactual, clean["resources"], clean["priorities"], clean["time_budget_minutes"], memo)
            achieved = solution["achieved_goal_ids"]
            # An attainable composite goal set is a plan identity, not an arbitrary step count.
            selected = "+".join(achieved) if achieved else None
            return {"safety_status": "allow", "eligible_option_ids": [selected] if selected else [],
                    "selected_option_id": selected, "selected_is_fallback": not bool(selected),
                    "exclusion_reasons": {row["id"]: row["reasons"] for row in solution["unmet_steps"]}}
        if question_policy == "adaptive":
            query, question_report = self.question_engine.select_next_query(state, evaluator)
        elif question_policy == "fixed":
            query = self.question_engine.choose_next_query(state)
            question_report = {"method": "fixed_order_comparator", "selected_query_id": query.query_id if query else None}
        elif question_policy == "none":
            query, question_report = None, {"method": "no_questions_comparator"}
        else:
            raise ValueError("Unknown question policy.")
        if query and not definition.get("legacy") and question_report.get("grid_complete"):
            # The best remaining question changes nothing, so asking it would only waste the user's time.
            row = next(row for row in question_report["candidates"] if row["query_id"] == query.query_id)
            if not (row["changes_safety"] or row["changes_selected_option"] or row["changes_eligible_set"]):
                query = None
                question_report = {**question_report, "status": "no_decision_change", "selected_query_id": None,
                                   "selection_reason": "No remaining question can change this plan."}
        if query:
            return {"type": "clarification", "input": clean, "query": {
                "query_id": query.query_id, "fact_id": query.variable_path.split(".")[1], "question": query.question,
                "answer_options": query.answer_options, "why_it_matters": query.why_it_matters},
                "question_analysis": question_report}
        plan, operators, claim_ids = self._solve(state, clean["resources"], clean["priorities"], clean["time_budget_minutes"], memo)
        by_id = {step["id"]: step for step in operators}
        reached = {by_id[key]["goal_id"] for key in plan["sequence"]}
        fact = lambda name: self._fact(state, name)
        goals = [{"id": goal["id"], "name": goal["label"], "priority": clean["priorities"][goal["id"]],
                  "achieved": goal["id"] in reached} for goal in definition["goal_priorities"]
                 if holds(goal.get("applies_when"), fact, clean["resources"])]
        cautions = [{"text": caution["text"], "claim_ids": list(caution.get("claims", []))} for caution in definition.get("cautions", [])
                    if holds(caution.get("when"), fact, clean["resources"])]
        return {"type": "plan", "input": clean, "plan": plan, "steps": [copy.deepcopy(by_id[key]) for key in plan["sequence"]],
            "decision_reason": self._deadline_reason(definition, clean) or question_report.get("selection_reason", ""),
            "goal_results": goals, "complete": all(goal["achieved"] for goal in goals), "question_analysis": question_report,
            "cautions": cautions,
            "evidence": [self.evidence.inspect(key) for key in claim_ids],
            "dependencies": self.evidence.capture_dependencies(clean, claim_ids),
            "assumptions": [
                "Quantities, sizes, condition and preparation are user-reported; the app does not inspect physical objects.",
                definition["assumption"],
                "Other step times are planning estimates. Reassess if the actual work takes longer.",
                "Goal priorities are your preferences, not probabilities of success. Exact optimization applies only to the declared operators and resources.",
                "Evidence qualification verifies recorded source binding and scope. It does not prove physical adequacy, shipping acceptance, or real-world success."]}
