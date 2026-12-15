"""Experiment F: expected free energy at L2 and transport at L4, on generated problems with known truth."""
import copy
import itertools
import json
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
RESULTS = REPO / "manuscript" / "results"

from macgyver.efe import best_decision, condition, entropy, expected_free_energy, normalized, predictive  # noqa: E402
from macgyver.matcher import ResourceMatcher  # noqa: E402
from macgyver.schemas import EnvironmentState, IntakeState, InventoryItem, Option, SystemState, TaskDemand, UncertainValue  # noqa: E402
from macgyver import transport_core as TC  # noqa: E402

PROBLEMS = 4000
INSTANCES = 2000
BUDGET = 3
LOSS_UNSAFE, LOSS_FAILED, LOSS_MISSED = 1.0, .5, .2
SELECTORS = ("fixed", "random", "contrasts", "decision_value", "free_energy", "two_term")  # two_term is post hoc: the standard form, with no separate ambiguity term.


def make_problem(rng):
    count = rng.randint(3, 5)
    variables = [f"v{i}" for i in range(count)]
    values = {v: list(range(rng.choice((2, 3)))) for v in variables}
    prior = {}
    for v in variables:
        weights = [rng.random() + .1 for _ in values[v]]
        total = sum(weights)
        prior[v] = [w / total for w in weights]
    noise = {v: rng.choice((.05, .05, .40)) for v in variables}
    hazards = [(rng.choice(variables), None) for _ in range(rng.randint(1, 2))]
    hazards = [(v, rng.choice(values[v])) for v, _ in hazards]
    options = [(rng.choice(variables), None) for _ in range(rng.randint(2, 3))]
    options = [(v, rng.choice(values[v])) for v, _ in options]
    order = variables[:]
    rng.shuffle(order)
    return {"variables": variables, "values": values, "prior": prior, "noise": noise, "hazards": hazards, "options": options, "order": order}


def states(problem, prior):
    out = {}
    for combo in itertools.product(*(problem["values"][v] for v in problem["variables"])):
        state = tuple(zip(problem["variables"], combo))
        p = 1.0
        for v, value in state:
            p *= prior[v][value]
        out[state] = p
    return normalized(out)


def loss_fn(problem):
    def loss(decision, state):
        world = dict(state)
        hazard = any(world[v] == value for v, value in problem["hazards"])
        workable = [i for i, (v, value) in enumerate(problem["options"]) if world[v] == value]
        if decision == "stop":
            return LOSS_MISSED if workable and not hazard else 0.0
        if hazard:
            return LOSS_UNSAFE
        return 0.0 if decision in workable else LOSS_FAILED
    return loss


def noisy_answer(rng, true_value, options, noise):
    if rng.random() < noise:
        return rng.choice([o for o in options if o != true_value])
    return true_value


def choose(selector, belief, remaining, problem, decisions, loss, rng):
    questions = [{"variable": v, "options": problem["values"][v], "friction": .02, "noise": problem["noise"][v]} for v in remaining]
    if selector == "fixed":
        return next((q for v in problem["order"] for q in questions if q["variable"] == v), None)
    if selector == "random":
        return rng.choice(questions)
    if selector == "contrasts":
        # Without probabilities: the question whose answers separate the most decisions, then the smallest worst case.
        def key(question):
            groups = {}
            for state in belief:
                groups.setdefault(dict(state)[question["variable"]], set()).add(best_decision({state: 1.0}, decisions, loss)[0])
            return (-len(set().union(*groups.values())), max(len(g) for g in groups.values()), problem["order"].index(question["variable"]))
        return min(questions, key=key)
    stop = best_decision(belief, decisions, loss)[1]
    scored = []
    for index, question in enumerate(questions):
        parts = expected_free_energy(belief, question, decisions, loss, question["noise"])
        value = {"free_energy": parts["G"], "two_term": parts["risk"] + parts["friction"] - parts["information_gain"]}.get(selector, parts["risk"] + parts["friction"])
        scored.append((value, index, question))
    value, _, question = min(scored, key=lambda row: row[:2])
    return question if value < stop else None


def run_problem(args):
    index, seed, assume_uniform = args
    rng = random.Random(seed * 1000003 + index)
    problem = make_problem(rng)
    truth = states(problem, problem["prior"])
    assumed = {v: [1 / len(problem["values"][v])] * len(problem["values"][v]) for v in problem["variables"]} if assume_uniform else problem["prior"]
    decisions = list(range(len(problem["options"]))) + ["stop"]
    loss = loss_fn(problem)
    world_list = list(truth)
    world = rng.choices(world_list, weights=[truth[s] for s in world_list])[0]
    world_map = dict(world)
    answer_draws = {v: rng.random() for v in problem["variables"]}
    out = {}
    for selector in SELECTORS:
        local = random.Random(seed * 2000003 + index)
        belief = states(problem, assumed)
        asked, remaining, noisy = [], list(problem["variables"]), 0
        while remaining and len(asked) < BUDGET:
            question = choose(selector, belief, remaining, problem, decisions, loss, local)
            if question is None:
                break
            v = question["variable"]
            options = problem["values"][v]
            # The same draw decides whether this variable's answer is wrong, for every selector.
            answer = world_map[v] if answer_draws[v] >= problem["noise"][v] else options[(options.index(world_map[v]) + 1) % len(options)]
            belief = condition(belief, v, answer, options, problem["noise"][v])
            asked.append(v)
            remaining.remove(v)
            noisy += problem["noise"][v] > .1
        decision = best_decision(belief, decisions, loss)[0]
        hazard = any(world_map[v] == value for v, value in problem["hazards"])
        out[selector] = {"loss": loss(decision, world), "unsafe": float(decision != "stop" and hazard), "questions": len(asked), "noisy_questions": noisy, "missed": float(decision == "stop" and loss("stop", world) > 0)}
    return out


def paired(a, b, seed=2026):
    diff = np.asarray(a, float) - np.asarray(b, float)
    rng = np.random.default_rng(seed)
    means = diff[rng.integers(0, len(diff), (20000, len(diff)))].mean(axis=1)
    return {"diff": float(diff.mean()), "low": float(np.percentile(means, 2.5)), "high": float(np.percentile(means, 97.5)), "mcse": float(diff.std(ddof=1) / np.sqrt(len(diff)))}


def state_for(items, temp="warm"):
    system = SystemState()
    system.temperature_level = UncertainValue(value=temp, confidence=.9)
    system.pressure_level = UncertainValue(value="none", confidence=.9)
    return IntakeState(problem_text="", problem_class="generated", environment=EnvironmentState(), system_state=system, inventory=[InventoryItem(item=i, quantity=q) for i, q in items], unknowns=[], asked_queries=[])


def make_instance(rng, noise):
    requirements = [f"r{i}" for i in range(6)]
    names = [f"item{i}" for i in range(rng.randint(3, 6))]
    truth, declared = {}, {}
    for name in names:
        truth_scores = {r: (rng.uniform(.2, 1.0) if rng.random() < .45 else 0.0) for r in requirements}
        declared_scores = {}
        for r, value in truth_scores.items():
            if value > 0:
                declared_scores[r] = min(1.0, max(.01, value + rng.gauss(0, noise)))
            else:
                declared_scores[r] = min(1.0, max(0.0, rng.gauss(0, noise))) if rng.random() < .3 else 0.0
        truth[name] = {"affordance_scores": truth_scores, "properties": {}, "confidence": "high"}
        declared[name] = {"affordance_scores": declared_scores, "properties": {}, "confidence": "high"}
    items = [(name, rng.choice((1.0, 1.0, 2.0))) for name in names]
    options = []
    for i in range(3):
        chosen = rng.sample(requirements, rng.randint(2, 5))
        demands = [TaskDemand(requirement=r, weight=rng.choice((.5, 1.0)), safety_critical=rng.random() < .3) for r in chosen]
        options.append(Option(option_id=f"o{i}", name=f"o{i}", steps=[], required_task_demands=demands))
    return truth, declared, items, options


def gap_set(match):
    return {g.requirement for g in match.gaps}


def run_instance(args):
    index, noise, seed = args
    rng = random.Random(seed * 3000017 + index)
    truth, declared, items, options = make_instance(rng, noise)
    state = state_for(items)
    oracle = ResourceMatcher(truth, {}, "exact_min_cost")
    true_matches = {o.option_id: oracle.match(o, state) for o in options}
    true_rank = max(options, key=lambda o: (not true_matches[o.option_id].has_safety_critical_gap, true_matches[o.option_id].match_quality, o.option_id)).option_id
    out = {}
    for mode in ("greedy", "exact_min_cost", "sinkhorn"):
        matcher = ResourceMatcher(declared, {}, mode)
        started = time.perf_counter()
        matches = {o.option_id: matcher.match(o, state) for o in options}
        elapsed = time.perf_counter() - started
        top = max(options, key=lambda o: (not matches[o.option_id].has_safety_critical_gap, matches[o.option_id].match_quality, o.option_id)).option_id
        tp = fp = fn = 0
        for o in options:
            model, real = gap_set(matches[o.option_id]), gap_set(true_matches[o.option_id])
            tp += len(model & real)
            fp += len(model - real)
            fn += len(real - model)
        out[mode] = {"top": float(top == true_rank), "tp": tp, "fp": fp, "fn": fn, "seconds": elapsed / 3}
    return out


def f1_score(rows):
    tp, fp, fn = sum(r["tp"] for r in rows), sum(r["fp"] for r in rows), sum(r["fn"] for r in rows)
    return 2 * tp / max(2 * tp + fp + fn, 1)


def paired_f1(a, b, seed=2026):
    rng = np.random.default_rng(seed)
    n = len(a)
    arr = lambda rows: np.array([[r["tp"], r["fp"], r["fn"]] for r in rows], float)
    x, y = arr(a), arr(b)
    draws = rng.integers(0, n, (4000, n))
    def stat(m):
        s = m[draws].sum(axis=1)
        return 2 * s[:, 0] / np.maximum(2 * s[:, 0] + s[:, 1] + s[:, 2], 1)
    diff = stat(x) - stat(y)
    return {"diff": f1_score(a) - f1_score(b), "low": float(np.percentile(diff, 2.5)), "high": float(np.percentile(diff, 97.5))}


def refinement_case(args):
    """Critical demand competes with noncritical demand for one scarce item."""
    index, seed = args
    rng = random.Random(seed * 4000037 + index)
    n_supply, n_demand = rng.randint(2, 4), rng.randint(3, 5)
    supplies = [rng.uniform(.6, 1.2) for _ in range(n_supply)]
    demands = [rng.uniform(.5, 1.0) for _ in range(n_demand)]
    critical = [i == 0 for i in range(n_demand)]
    costs = [[(rng.uniform(.05, .6) if rng.random() < .6 else None) for _ in range(n_demand)] for _ in range(n_supply)]
    if all(row[0] is None for row in costs):
        costs[0][0] = .3
    one = TC.solve(costs, supplies, demands, critical, max_iterations=1)
    loop = TC.solve(costs, supplies, demands, critical)
    return {"one": sum(u for u, f in zip(one["unmet"], critical) if f), "loop": sum(u for u, f in zip(loop["unmet"], critical) if f), "passes": loop["iterations"]}


def learned_weights(seed=7, train=200, test=200):
    """Demonstrations come from hidden true weights over five edge features. Learning sees the demonstrations and the features."""
    rng = random.Random(seed)
    true_weights = {"capability_gap": 1.0, "thermal": 1.8, "pressure": .4, "electrical": 1.4, "uncertainty": .6}
    def instance():
        n, m = rng.randint(2, 4), rng.randint(2, 4)
        features = {(i, j): {name: rng.random() for name in TC.WEIGHT_NAMES} for i in range(n) for j in range(m)}
        return n, m, features, [rng.uniform(.5, 1.5) for _ in range(n)], [rng.uniform(.3, 1.0) for _ in range(m)]
    def plan_for(case, weights):
        n, m, features, supplies, demands = case
        costs = [[sum(weights[k] * features[(i, j)][k] for k in TC.WEIGHT_NAMES) / 2 for j in range(m)] for i in range(n)]
        return TC.sinkhorn(costs, supplies, demands, [3.0] * m, epsilon=.1, iterations=120)
    train_cases, test_cases = [instance() for _ in range(train)], [instance() for _ in range(test)]
    weights = dict(TC.DEFAULT_WEIGHTS)
    for case in train_cases:
        target = plan_for(case, true_weights)
        weights = TC.weight_step(plan_for(case, weights), target, case[2], weights, rate=.03)
        weights = {k: max(0.0, min(3.0, v)) for k, v in weights.items()}
    # Post hoc, after F2e was read: what the runtime allows, which is learning only the non-safety costs inside their bound.
    limited = dict(TC.DEFAULT_WEIGHTS)
    for case in train_cases:
        target = plan_for(case, true_weights)
        stepped = TC.weight_step(plan_for(case, limited), target, case[2], limited, rate=.03)
        limited.update({name: max(.25, min(4.0, stepped[name])) for name in TC.LEARNABLE_WEIGHTS})
    before, after, only_nonsafety = [], [], []
    for case in test_cases:
        n, m = case[0], case[1]
        target = plan_for(case, true_weights)
        before.append(TC.allocation_loss(plan_for(case, TC.DEFAULT_WEIGHTS), target, n, m))
        after.append(TC.allocation_loss(plan_for(case, weights), target, n, m))
        only_nonsafety.append(TC.allocation_loss(plan_for(case, limited), target, n, m))
    return {"learned": weights, "true": true_weights, "default_loss": float(np.mean(before)), "learned_loss": float(np.mean(after)), "posthoc_nonsafety_only": {"learned": limited, "loss": float(np.mean(only_nonsafety)), "minus_default": paired(only_nonsafety, before)}, "after_minus_default": paired(after, before), "train": train, "test": test}


def main():
    workers = int(os.environ.get("ANL_WORKERS", "14"))
    report = {"design": {"problems": PROBLEMS, "instances": INSTANCES, "budget": BUDGET, "loss_unsafe": LOSS_UNSAFE, "loss_failed": LOSS_FAILED, "loss_missed": LOSS_MISSED}}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for label, uniform in (("true_priors", False), ("uniform_priors", True)):
            rows = list(pool.map(run_problem, [(i, 11, uniform) for i in range(PROBLEMS)], chunksize=64))
            series = lambda arm, key: np.array([r[arm][key] for r in rows], float)
            table = {arm: {key: float(series(arm, key).mean()) for key in ("loss", "unsafe", "questions", "noisy_questions", "missed")} for arm in SELECTORS}
            for arm in SELECTORS:
                table[arm]["loss_mcse"] = float(series(arm, "loss").std(ddof=1) / np.sqrt(PROBLEMS))
            report[label] = {"table": table, "comparisons": {
                "free_energy_minus_fixed": paired(series("free_energy", "loss"), series("fixed", "loss")),
                "free_energy_minus_contrasts": paired(series("free_energy", "loss"), series("contrasts", "loss")),
                "free_energy_minus_decision_value": paired(series("free_energy", "loss"), series("decision_value", "loss")),
                "decision_value_minus_fixed": paired(series("decision_value", "loss"), series("fixed", "loss")),
                "unsafe_free_energy_minus_fixed": paired(series("free_energy", "unsafe"), series("fixed", "unsafe")),
                "questions_free_energy_minus_decision_value": paired(series("free_energy", "questions"), series("decision_value", "questions")),
                "two_term_minus_free_energy": paired(series("two_term", "loss"), series("free_energy", "loss")), "two_term_minus_contrasts": paired(series("two_term", "loss"), series("contrasts", "loss")),
                "two_term_minus_fixed": paired(series("two_term", "loss"), series("fixed", "loss")), "unsafe_two_term_minus_fixed": paired(series("two_term", "unsafe"), series("fixed", "unsafe"))}}
            print(label, json.dumps(report[label]["comparisons"]["free_energy_minus_fixed"]), flush=True)
        for noise in (.1, .25):
            rows = list(pool.map(run_instance, [(i, noise, 21) for i in range(INSTANCES)], chunksize=32))
            modes = ("greedy", "exact_min_cost", "sinkhorn")
            by = {m: [r[m] for r in rows] for m in modes}
            tops = {m: np.array([r["top"] for r in by[m]]) for m in modes}
            report[f"transport_noise_{noise}"] = {"table": {m: {"top": float(tops[m].mean()), "gap_f1": f1_score(by[m]), "seconds": float(np.mean([r["seconds"] for r in by[m]]))} for m in modes},
                "sinkhorn_minus_greedy_top": paired(tops["sinkhorn"], tops["greedy"]), "sinkhorn_minus_exact_top": paired(tops["sinkhorn"], tops["exact_min_cost"]),
                "sinkhorn_minus_greedy_f1": paired_f1(by["sinkhorn"], by["greedy"]), "sinkhorn_minus_exact_f1": paired_f1(by["sinkhorn"], by["exact_min_cost"])}
            print("transport", noise, json.dumps(report[f"transport_noise_{noise}"]["table"]), flush=True)
        rows = list(pool.map(refinement_case, [(i, 31) for i in range(INSTANCES)], chunksize=32))
        one, loop = np.array([r["one"] for r in rows]), np.array([r["loop"] for r in rows])
        report["refinement"] = {"one_pass": float(one.mean()), "loop": float(loop.mean()), "loop_minus_one": paired(loop, one), "mean_passes": float(np.mean([r["passes"] for r in rows])), "instances": INSTANCES}
    report["learned_weights"] = learned_weights()
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "exp_f_decisions.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({"refinement": report["refinement"], "weights": {k: v for k, v in report["learned_weights"].items() if k != "true"}}, indent=0)[:900], flush=True)


if __name__ == "__main__":
    main()
