"""L3, HOPE-style in the chat's sense only: score objective, subgoal and option coverage of a plan.

This follows the spec's objective graph and option evaluation. It does not implement Hope or M3.
macgyver/hope_block.py builds a small Hope from the paper's equations, and macgyver/hope_lite.py
is a smaller residual memory. Both are off by flag.
"""
from macgyver.solvers import text as T
from macgyver.solvers.logistic import score as linear

NAME = "L3 HOPE-style planner"
KEY = "hope"
UNSOLVABLE = ("unsolvable", "not possible", "cannot be solved", "impossible", "no way to", "can't be solved")


def features(problem, solution, parsed=None):
    parsed = parsed or T.parse_problem(problem)
    tools = parsed["tools"]
    steps = T.plan_steps(solution)
    sol_words = set(T.words(solution))
    goal_terms = set(T.content(parsed["goal"]))
    scenario_terms = set(T.content(parsed["scenario"])) - goal_terms
    sol_stems = {T.stem(w) for w in sol_words}
    used = [t for t in tools if T.mentions(t, sol_words)]
    with_item = valid_pairs = pairs = verb_steps = 0
    for step in steps:
        step_words = set(T.words(step))
        demands = T.demands_of(step)
        named = [t for t in tools if T.mentions(t, step_words)]
        verb_steps += bool(demands)
        with_item += bool(named)
        for demand in demands:
            for tool in named:
                pairs += 1
                valid_pairs += T.capabilities(tool).get(demand, 0.0) >= 0.3
    last = set(T.content(steps[-1])) if steps else set()
    n = max(len(steps), 1)
    low = str(solution).lower()
    return {"objective_coverage": len(goal_terms & sol_stems) / max(len(goal_terms), 1),
            "scenario_coverage": len(scenario_terms & sol_stems) / max(len(scenario_terms), 1),
            "objective_in_last_step": len(goal_terms & last) / max(len(goal_terms), 1),
            "subgoals_with_item": with_item / n, "subgoals_with_action": verb_steps / n,
            "option_validity": valid_pairs / pairs if pairs else 0.0, "option_pairs": min(pairs, 12) / 12,
            "tools_used": len(used) / max(len(tools), 1), "n_steps": min(len(steps), 12) / 12,
            "outside_items": min(len(T.object_mentions(sol_words, tools)), 6) / 6,
            "claims_unsolvable": float(any(term in low for term in UNSOLVABLE))}


def vote(problem, solution, params, parsed=None, structured=None):
    """`structured` carries coverage from a plan's real assignments; benchmark text has none and is read as words."""
    f = features(problem, solution, parsed)
    if structured:
        f.update({k: structured[k] for k in ("objective_coverage", "subgoals_with_item", "option_validity")})
        reason = f"Serves {structured['served']} of {structured['of']} objective subgoals, with a declared fit of {structured['fit']:.2f}."
        return {"solver": KEY, "abstain": False, "p": linear(params, f), "reason": reason, "features": f}
    if f["n_steps"] == 0 or len(T.words(solution)) < 3:
        return {"solver": KEY, "abstain": True, "p": None, "reason": "No plan steps to score."}
    reason = (f"Objective {f['objective_coverage']:.0%} covered; {f['subgoals_with_item']:.0%} of steps use a listed item; "
              f"{f['option_validity']:.0%} of item uses fit the action.")
    return {"solver": KEY, "abstain": False, "p": linear(params, f), "reason": reason, "features": f}
