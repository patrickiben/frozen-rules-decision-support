"""Read-only sensitivity of an already safety-filtered candidate ranking.

Inspired by CRT leave-one-metric-out and equal-weight ranking checks. This is a
new, small implementation: omissions are renormalized to preserve the score
scale against the fixed fallback, and relative +/-20% perturbations are added.
It never changes eligibility, learns parameters, or selects the actual plan.
"""
import copy
from typing import Any, Dict, List, Optional

BASELINE_WEIGHTS = {
    "constraint_quality": 0.40,
    "capability_match": 0.35,
    "input_confidence": 0.15,
    "ease": 0.10,
}
TIE_TOLERANCE = 1e-9


def weighted_score(components: Dict[str, float], weights: Dict[str, float]):
    """Keep the original four-term arithmetic order, before any rounding."""
    raw = (
        weights["constraint_quality"] * components["constraint_quality"] +
        weights["capability_match"] * components["capability_match"] +
        weights["input_confidence"] * components["input_confidence"] +
        weights["ease"] * components["ease"]
    )
    return raw, max(0.0, min(1.0, raw))


def _normalized(weights):
    total = sum(weights.values())
    return {name: value / total for name, value in weights.items()}


def weight_scenarios():
    """A declared finite set of alternatives, not a sampled weight distribution."""
    scenarios = [
        {"id": "baseline", "label": "Current weights", "weights": dict(BASELINE_WEIGHTS)},
        {"id": "equal_weights", "label": "Equal weights", "weights": {name: .25 for name in BASELINE_WEIGHTS}},
    ]
    for name in BASELINE_WEIGHTS:
        omitted = dict(BASELINE_WEIGHTS)
        omitted[name] = 0.0
        scenarios.append({"id": "without_" + name,
                          "label": "Omit " + name.replace("_", " ") + "; renormalize",
                          "weights": _normalized(omitted)})
    for name in BASELINE_WEIGHTS:
        for suffix, factor, text in (("minus_20pct", .8, "−20%"), ("plus_20pct", 1.2, "+20%")):
            perturbed = dict(BASELINE_WEIGHTS)
            perturbed[name] *= factor
            scenarios.append({"id": name + "_" + suffix,
                              "label": name.replace("_", " ").capitalize() + " " + text + "; renormalize",
                              "weights": _normalized(perturbed)})
    return scenarios


def analyze_ranking(eligible_records: List[Dict[str, Any]], selected_option_id: Optional[str] = None) -> Dict[str, Any]:
    """Inspect a frozen eligible set and its once-evaluated ranking biases.

    Caller supplies only options that passed all gates, plus fixed fallbacks.
    Returned records are deep copies. No callback, pipeline, or mutable state is
    reachable through this analysis, so it cannot alter the actual decision.
    """
    records = copy.deepcopy(eligible_records)
    scenarios = []
    for specification in weight_scenarios():
        scores = {}
        for record in records:
            if record["fallback"]:
                score = .30
            elif specification["id"] == "baseline":
                # Use the score actually ranked, preserving exact baseline behavior.
                score = record["score"]
            else:
                _, base = weighted_score(record["components"], specification["weights"])
                score = max(0.0, min(1.0, base + record["ranking_bias"]))
            scores[record["option_id"]] = score
        best = max(scores.values()) if scores else None
        winners = sorted(name for name, score in scores.items() if best - score <= TIE_TOLERANCE) if scores else []
        scenarios.append({**specification, "scores": scores, "winner_ids": winners})
    baseline_winners = scenarios[0]["winner_ids"]
    changed = []
    for scenario in scenarios:
        scenario["changes_winner_set"] = scenario["winner_ids"] != baseline_winners
        if scenario["changes_winner_set"]:
            changed.append(scenario["id"])
    repair_count = sum(not record["fallback"] for record in records)
    if not records:
        status = "no_eligible_options"
        summary = "No eligible option is available for a ranking comparison."
    elif repair_count == 0:
        status = "fallback_only"
        summary = "Only a fixed fallback is eligible; there is no material-use ranking to compare."
    elif repair_count == 1:
        status = "single_candidate"
        summary = "Only one material-use candidate is eligible. The displayed weight checks cannot establish stability between material-use alternatives."
    elif len(baseline_winners) > 1:
        status = "baseline_tie"
        summary = "The current scores are tied within the declared tolerance. The selected plan retains the existing input-order tie-break."
    elif changed:
        status = "weight_sensitive"
        summary = "The leading option or tie set changes under at least one declared weight scenario."
    else:
        status = "stable_within_scenarios"
        summary = "The same unique option leads in these 14 declared weight scenarios. This does not establish stability outside them."
    return {
        "schema_version": 1,
        "method": "weight_sensitivity",
        "status": status,
        "summary": summary,
        "baseline_weights": dict(BASELINE_WEIGHTS),
        "tie_tolerance": TIE_TOLERANCE,
        "selected_option_id": selected_option_id,
        "eligible_repair_count": repair_count,
        "eligible_options": records,
        "baseline_winner_ids": baseline_winners,
        "changed_scenario_ids": changed,
        "scenarios": scenarios,
        "limitations": [
            "Only the already-eligible options are compared. Safety-vetoed plans cannot re-enter through different weights.",
            "Equal weights, four renormalized omissions, and eight renormalized relative ±20% changes are declared sensitivity scenarios, not a probability distribution.",
            "Each material-use option uses its stored non-safety ranking bias once after clipping the weighted score; the fallback stays fixed at 0.30.",
            "This diagnostic does not change the selected plan, safety rules, or learning state, and it does not estimate success or real-world safety.",
            "Facts, material ratings, and current ranking biases stay fixed. These checks do not test uncertainty or error in those inputs.",
            "Fewer than two eligible material-use candidates is insufficient to assess ranking stability between material-use alternatives.",
        ],
    }
