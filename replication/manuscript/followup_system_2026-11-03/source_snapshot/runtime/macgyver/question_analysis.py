"""Bounded decision contrasts for choosing safe questions without outcome priors.

Every declared answer completion is a counterfactual case, not a sampled world
or a probability estimate. The evaluator is supplied by the pipeline and must
perform read-only safety/eligibility/selection, with no question or feedback loop.
"""
import copy
import itertools
import math
import re
from collections import defaultdict

from macgyver.intake import SAFETY_VALUES, _norm_safety, normalized_token
from macgyver.schemas import UncertainValue

SYSTEM_FIELDS = frozenset(SAFETY_VALUES)
MANDATORY_SYSTEM_FIELDS = frozenset(("fluid_type", "electrical_state"))
MAX_EVALUATIONS = 512


def query_binding(query):
    """Only explicitly declared, shallow fact slots may be read or answered."""
    match = re.fullmatch(r"(system_state|task_facts)\.([a-z][a-z0-9_]{0,63})\.value", query.variable_path)
    if match is None or (match[1] == "system_state" and match[2] not in SYSTEM_FIELDS):
        raise ValueError("Unsupported query variable path: " + str(query.variable_path))
    return match[1], match[2]


def current_value(state, query):
    kind, field = query_binding(query)
    if kind == "system_state":
        return getattr(state.system_state, field).value
    facts = getattr(state, "task_facts", {})
    value = facts.get(field)
    return value.value if isinstance(value, UncertainValue) else None


def canonical_answer(query, answer):
    kind, field = query_binding(query)
    value = _norm_safety(field, answer) if kind == "system_state" else normalized_token(answer)
    declared = {normalized_token(option): option for option in query.answer_options}
    return declared.get(value, "unknown") if value is not None else "unknown"


def answer_state(state, query, answer):
    """Return a new answered state; unknown stays unknown and cannot repeat."""
    result = copy.deepcopy(state)
    kind, field = query_binding(query)
    value = canonical_answer(query, answer)
    confidence = 0.0 if value == "unknown" else (0.85 if field == "pressure_level" and kind == "system_state" else 0.90)
    uncertain = UncertainValue(value=value, confidence=confidence, source="user_answer")
    if kind == "system_state":
        setattr(result.system_state, field, uncertain)
    else:
        if not hasattr(result, "task_facts"):
            result.task_facts = {}
        result.task_facts[field] = uncertain
    if query.query_id not in result.asked_queries:
        result.asked_queries.append(query.query_id)
    result.unknowns = [name for name in result.unknowns if name not in (field, query.query_id)]
    if value == "unknown":
        result.unknowns.append(field)
    return result


def is_mandatory(query):
    kind, field = query_binding(query)
    return kind == "system_state" and field in MANDATORY_SYSTEM_FIELDS


def fixed_priority(query, state, order):
    """The existing fluid safety ordering, extended to declared task facts."""
    preferred = {"fluid_type": 0, "pressure_level": 1, "temperature_level": 2}
    kind, field = query_binding(query)
    if state.problem_class == "fluid_leak" and kind == "system_state" and field in preferred:
        return (0, preferred[field], query.friction_cost, order)
    return (1, not query.safety_critical, query.friction_cost, order)


def _outcome(raw):
    if not isinstance(raw, dict):
        raise ValueError("Evaluator must return a dictionary")
    status = raw.get("safety_status")
    if status not in ("allow", "blocked", "emergency_redirect"):
        raise ValueError("Evaluator safety_status is missing or unsupported")
    eligible = raw.get("eligible_option_ids")
    selected = raw.get("selected_option_id")
    fallback = raw.get("selected_is_fallback")
    reasons = raw.get("exclusion_reasons", {})
    if not isinstance(eligible, (list, tuple)) or any(not isinstance(v, str) or not v for v in eligible):
        raise ValueError("Evaluator eligible_option_ids must be IDs of non-fallback options")
    if selected is not None and (not isinstance(selected, str) or not selected):
        raise ValueError("Evaluator selected_option_id must be a string or null")
    if type(fallback) is not bool:
        raise ValueError("Evaluator selected_is_fallback must be boolean")
    if selected is not None and not fallback and selected not in eligible:
        raise ValueError("Evaluator selected a non-eligible option")
    if status != "allow" and (eligible or selected is not None):
        raise ValueError("Blocked evaluator output cannot contain eligible/selected plans")
    if not isinstance(reasons, dict) or any(not isinstance(k, str) or not isinstance(v, list) or any(not isinstance(x, str) for x in v) for k, v in reasons.items()):
        raise ValueError("Evaluator exclusion_reasons must map IDs to reason lists")
    return {"safety_status": status, "eligible_option_ids": sorted(set(eligible)),
            "selected_option_id": selected, "selected_is_fallback": fallback,
            "exclusion_reasons": copy.deepcopy(reasons)}


def _signature(outcome):
    return (outcome["safety_status"], tuple(outcome["eligible_option_ids"]),
            outcome["selected_option_id"], outcome["selected_is_fallback"])


def _no_material_action(outcome):
    return outcome["safety_status"] != "allow" or outcome["selected_is_fallback"] or outcome["selected_option_id"] is None


def analyze_questions(state, queries, evaluator, max_questions=3, max_evaluations=MAX_EVALUATIONS):
    """Return a selection report. No input state or supplied query is mutated."""
    if type(max_evaluations) is not int or not 1 <= max_evaluations <= MAX_EVALUATIONS:
        raise ValueError("max_evaluations must be an integer from 1 through 512")
    report = {
        "schema_version": 1, "method": "bounded_decision_contrasts", "status": "no_safe_questions",
        "selected_query_id": None, "selection_reason": "No safe unanswered relevant question remains.",
        "evaluation_limit": max_evaluations, "completion_count": 0, "evaluations": 0,
        "grid_complete": False, "mandatory_hazard_queries": [], "baseline": None,
        "candidates": [], "modeled_outcomes": [],
        "limitations": [
            "Declared answer completions are counterfactual cases, not probabilities, frequencies, EVPI, or expected value of sample information.",
            "Only the current rules, templates, material ratings, and fixed learned ranking preferences are evaluated; their correctness is not established by this analysis.",
            "Complementary unanswered facts vary together over a bounded Cartesian grid. Previously answered Unknown facts remain unknown.",
            "A question must be safe and relevant. Never touch or test a hazardous system to obtain an answer.",
            "Mandatory hazard screening cannot be skipped. Early stopping is permitted only when all modeled outcomes and the current state offer no material-use action.",
            "Grid limits or evaluation errors retain the fixed safe question order rather than claiming a question is unnecessary.",
        ],
    }
    if len(state.asked_queries) >= max_questions:
        report.update(status="budget_exhausted", selection_reason="The question budget is exhausted; unresolved facts remain unknown.")
        return report
    candidates = [q for q in queries if q.safe and state.problem_class in q.applies_to
                  and q.query_id not in state.asked_queries and current_value(state, q) in (None, "", "unknown")]
    original_order = {q.query_id: i for i, q in enumerate(queries)}
    candidates.sort(key=lambda q: fixed_priority(q, state, original_order[q.query_id]))
    if not candidates:
        return report
    mandatory = [q.query_id for q in candidates if is_mandatory(q)]
    report["mandatory_hazard_queries"] = mandatory
    for q in candidates:
        choices = list(dict.fromkeys(canonical_answer(q, option) for option in q.answer_options))
        if "unknown" not in choices:
            choices.append("unknown")
        report["candidates"].append({"query_id": q.query_id, "question": q.question,
            "answer_options": choices, "mandatory_hazard_screen": is_mandatory(q),
            "changes_safety": None, "changes_eligible_set": None, "changes_selected_option": None,
            "contrast_counts": None, "worst_case_remaining_outcomes": None})
    fallback_query = next((q for q in candidates if is_mandatory(q)), candidates[0])

    def fallback(reason):
        report.update(status="fixed_order_fallback", selected_query_id=fallback_query.query_id,
                      selection_reason=reason, grid_complete=False)
        return report

    if evaluator is None:
        return fallback("No read-only evaluator was supplied; retain the fixed safe question order.")
    completion_count = math.prod(len(row["answer_options"]) for row in report["candidates"])
    report["completion_count"] = completion_count
    try:
        report["evaluations"] += 1
        report["baseline"] = _outcome(evaluator(copy.deepcopy(state)))
        if report["baseline"]["safety_status"] != "allow":
            report.update(status="current_blocked", selection_reason="The current state is safety-blocked; no clarification may initiate planning.")
            return report
        if 1 + completion_count > max_evaluations:
            return fallback("The declared completion grid exceeds the evaluation limit; retain the fixed safe question order.")
        for values in itertools.product(*(row["answer_options"] for row in report["candidates"])):
            scenario = copy.deepcopy(state)
            answers = {}
            for q, value in zip(candidates, values):
                scenario = answer_state(scenario, q, value)
                answers[q.query_id] = value
            report["evaluations"] += 1
            outcome = _outcome(evaluator(scenario))
            report["modeled_outcomes"].append({"answers": answers, "outcome": outcome})
    except Exception as exc:
        return fallback("Read-only evaluation failed (" + type(exc).__name__ + "); retain the fixed safe question order.")
    report["grid_complete"] = True
    for row in report["candidates"]:
        qid = row["query_id"]
        complementary = defaultdict(list)
        answer_groups = defaultdict(set)
        for scenario in report["modeled_outcomes"]:
            key = tuple((k, v) for k, v in scenario["answers"].items() if k != qid)
            complementary[key].append(scenario["outcome"])
            answer_groups[scenario["answers"][qid]].add(_signature(scenario["outcome"]))
        safety = eligible = selected = 0
        for outcomes in complementary.values():
            safety += len({o["safety_status"] for o in outcomes}) > 1
            eligible += len({tuple(o["eligible_option_ids"]) for o in outcomes}) > 1
            selected += len({(o["selected_option_id"], o["selected_is_fallback"]) for o in outcomes}) > 1
        row.update(changes_safety=bool(safety), changes_eligible_set=bool(eligible),
                   changes_selected_option=bool(selected),
                   contrast_counts={"contexts": len(complementary), "safety": safety, "eligible_set": eligible, "selected_option": selected},
                   worst_case_remaining_outcomes=max(len(group) for group in answer_groups.values()))
    hazard_rows = [row for row in report["candidates"] if row["mandatory_hazard_screen"] or row["changes_safety"]]
    # A uniformly blocked completion set is also not proof of harmless unknowns.
    modeled_hazard = any(case["outcome"]["safety_status"] != "allow" for case in report["modeled_outcomes"])
    no_action = _no_material_action(report["baseline"]) and all(_no_material_action(case["outcome"]) for case in report["modeled_outcomes"])
    if no_action and not hazard_rows and not modeled_hazard:
        report.update(status="no_decision_change", selection_reason="Hazard screening is complete and every declared answer completion still selects a fallback or no material-use action; stop unnecessary questions.")
        return report
    rows = report["candidates"]
    mandatory_rows = [row for row in rows if row["mandatory_hazard_screen"]]
    if mandatory_rows:
        winner = mandatory_rows[0]
        reason = "Resolve the mandatory hazard screen before optimizing other questions."
    else:
        # No priors: minimize worst-case unresolved outcome distinctions after
        # preferring actual safety, selected-option, and feasible-set contrasts.
        winner = min(rows, key=lambda row: (
            not row["changes_safety"], not row["changes_selected_option"], not row["changes_eligible_set"],
            row["worst_case_remaining_outcomes"],
            fixed_priority(next(q for q in candidates if q.query_id == row["query_id"]), state, original_order[row["query_id"]]),
        ))
        if winner["changes_safety"]:
            reason = "This safe question distinguishes safety outcomes under matched complementary facts."
        elif winner["changes_selected_option"]:
            reason = "This safe question can change the selected option; remaining distinctions are compared conservatively without answer probabilities."
        elif winner["changes_eligible_set"]:
            reason = "This safe question can change which material-use options pass the implemented gates."
        else:
            reason = "Retain a safe confirmation question: early stopping is not justified when a modeled material-use action remains possible."
    report.update(status="selected", selected_query_id=winner["query_id"], selection_reason=reason)
    return report
