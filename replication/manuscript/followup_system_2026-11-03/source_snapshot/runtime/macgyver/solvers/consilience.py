"""Combine independent solver votes by consilience: agreement across lines, disagreement kept in view.

Following the consilience-engine idea that no single lens sees everything: each line
votes in logit space, weighted by its dev skill and discounted for redundancy with other
lines. Disagreement pulls the estimate toward the base rate and goes to L2.
"""
import math

from macgyver.solvers.logistic import logit, sigmoid


def combine(votes, params):
    """votes: {solver: calibrated p or None}. Abstentions stay visible and carry no weight."""
    weights = params["weights"]
    live = {k: p for k, p in votes.items() if p is not None and weights.get(k, 0.0) > 0}
    if not live:
        return {"p": None, "raw": None, "disagreement": None, "agreement": None, "lines": 0, "weights": {}}
    total = sum(weights[k] for k in live)
    center = sum(weights[k] * logit(p) for k, p in live.items()) / total
    spread = math.sqrt(sum(weights[k] * (logit(p) - center) ** 2 for k, p in live.items()) / total)
    prior = logit(params["base_rate"])
    shrink = 1 / (1 + params["disagreement_penalty"] * spread)
    # Each further agreeing line may push past the mean only if dev showed that adds skill.
    boosted = center + params["agreement_gain"] * (len(live) - 1) * (center - prior) * (1 / (1 + spread))
    raw = prior + shrink * (boosted - prior)
    side = center >= prior
    agreement = sum(weights[k] for k, p in live.items() if (logit(p) >= prior) == side) / total
    return {"p": sigmoid(params["final_a"] + params["final_b"] * raw), "raw": raw, "disagreement": spread, "agreement": agreement,
            "lines": len(live), "weights": {k: weights[k] / total for k in live}}


def combine_many(rows, params):
    return [combine(row, params) for row in rows]
