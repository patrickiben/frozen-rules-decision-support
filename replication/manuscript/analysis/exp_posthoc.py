"""Post hoc follow-ups, written after reading Experiments A and B and reported as post hoc.

1. A single-event test that does not saturate: the parameter starts at equilibrium and one contrary event arrives.
2. A fair strongest version of multi-scale momentum: its rate tuned on the same separate seeds as the moving average.
3. A moving average whose rate is matched to multi-scale momentum on single-event shift, so adaptation can be compared at equal stability.
4. Steps to the first correct ranking in S1, which the second-half regret metric hides.
5. The surviving mutant M01 combined with M02, to test whether M01 survived because the allow-list covers it.
"""
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import exp_b_learning as B  # noqa: E402

RESULTS = B.RESULTS
M3_RATES = (.001, .003, .01, .03)


def m3_config(rate):
    path = Path(tempfile.gettempdir()) / f"anl_m3_{rate}.json"
    if not path.exists():
        base = json.loads((B.REPO / "config" / "m3.json").read_text())
        base.update(learning_rate=rate, retention_alpha=1 - rate)
        temporary = path.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(base))
        os.replace(temporary, path)  # Workers read this file at the same time, so it must appear whole.
    return str(path)


def learner(rate):
    meta = B.meta_module("corrected").MetaLearner(m3_config_path=m3_config(rate))
    meta.regression_runner = lambda s: True
    return meta


def first_best(top, scenario):
    best = int(np.argmax(scenario["q"]))
    hits = np.nonzero(top == best)[0]
    return int(hits[0]) if len(hits) else B.T


def run_m3(rate, scenario, seed):
    meta = learner(rate)
    noise = B.draws(seed)
    s = scenario["s"]
    score = lambda t: s + np.array([meta.ranking_bias(n) for n in B.NAMES])
    def feed(t, choice, success, predicted):
        meta.process_outcome({"event_id": f"e{t}", "recommended_plan_id": B.NAMES[choice], "feasibility_score": predicted, "scenario_hash": "sim"},
                             {"outcome": "success" if success else "failure"})
    regret, top = B._loop(scenario, noise, score, feed)
    return B._summary(regret, top, scenario, [meta.ranking_bias(n) for n in B.NAMES]) | {"first_best": first_best(top, scenario)}


def run_ema(rate, scenario, seed):
    noise = B.draws(seed)
    s, theta = scenario["s"], np.zeros(B.K)
    def feed(t, choice, success, predicted):
        theta[choice] = np.clip(theta[choice] + rate * (float(success) - predicted), -B.BOUND, B.BOUND)
    regret, top = B._loop(scenario, noise, lambda t: s + theta, feed)
    return B._summary(regret, top, scenario, theta) | {"first_best": first_best(top, scenario)}


def job(args):
    kind, rate, name, seed = args
    scenario = B.SCENARIOS[name]
    if kind == "m3":
        return args, run_m3(rate, scenario, seed)
    if kind == "m3_nodamp":
        raise ValueError(kind)
    return args, run_ema(rate, scenario, seed)


def single_event_m3(rate):
    """Equilibrium at a prior of 0.75 with outcomes worth 0.75, then one failure. Nothing here touches the bound."""
    meta = learner(rate)
    path = []
    for i in range(1200):
        outcome = "failure" if i == 200 else "temporary_success"
        meta.process_outcome({"event_id": f"e{i}", "recommended_plan_id": "p", "feasibility_score": .75 + meta.ranking_bias("p")}, {"outcome": outcome})
        path.append(meta.ranking_bias("p"))
    return np.array(path)


def single_event_ema(rate):
    theta, path = 0.0, []
    for i in range(1200):
        y = 0.0 if i == 200 else .75
        theta = float(np.clip(theta + rate * (y - (.75 + theta)), -B.BOUND, B.BOUND))
        path.append(theta)
    return np.array(path)


def describe(path):
    gap = np.abs(path[200:])
    peak = float(gap.max())
    at = int(gap.argmax())
    later = np.nonzero(gap[at:] <= peak / 2)[0]
    return {"peak": peak, "peak_share_of_bound": peak / B.BOUND, "peak_at_events_after": at, "half_decay_events": int(later[0]) if len(later) else None, "before": float(np.abs(path[199]))}


def table_for(kind, rate, pool):
    jobs = [(kind, rate, name, seed) for name in B.SCENARIOS for seed in range(B.REPS)]
    rows = {}
    for (k, r, name, seed), row in pool.map(job, jobs, chunksize=4):
        rows.setdefault(name, {})[seed] = row
    return rows


def main():
    corrected_rows = None
    event = {"m3_default": describe(single_event_m3(.001))}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("ANL_WORKERS", "14"))) as pool:
        tune_jobs = [("m3", rate, name, 500000 + seed) for rate in M3_RATES for name in ("S1", "S2", "S3") for seed in range(B.DEV_REPS)]
        scores = {}
        for (k, rate, name, seed), row in pool.map(job, tune_jobs, chunksize=4):
            scores.setdefault(rate, []).append(row["regret"])
        tuning = {rate: float(np.mean(v)) for rate, v in scores.items()}
        best_rate = min(tuning, key=tuning.get)
        print("m3 tuning", tuning, "best", best_rate, flush=True)
        event["m3_tuned"] = describe(single_event_m3(best_rate))
        tuned_ema = json.loads((RESULTS / "exp_b_learning.json").read_text())["tuned_rate"]
        event["ema_tuned"] = describe(single_event_ema(tuned_ema))
        matched_rate = event["m3_default"]["peak"] / .75
        event["ema_matched_to_m3_default"] = describe(single_event_ema(matched_rate))
        matched_tuned = event["m3_tuned"]["peak"] / .75
        event["ema_matched_to_m3_tuned"] = describe(single_event_ema(matched_tuned))
        print(json.dumps(event, indent=0), flush=True)
        arms = {"m3_default": table_for("m3", .001, pool), "m3_tuned": table_for("m3", best_rate, pool), "ema_tuned": table_for("ema", tuned_ema, pool),
                "ema_matched": table_for("ema", matched_rate, pool), "ema_matched_tuned": table_for("ema", matched_tuned, pool)}
    series = lambda arm, name, key="regret": np.array([arms[arm][name][s].get(key, 0) for s in range(B.REPS)], float)
    table = {}
    for arm in arms:
        table[arm] = {}
        for name in B.SCENARIOS:
            values = series(arm, name)
            entry = {"regret": float(values.mean()), "mcse": float(values.std(ddof=1) / np.sqrt(B.REPS)), "first_best_median": float(np.median(series(arm, name, "first_best")))}
            if "attack" in B.SCENARIOS[name]:
                entry["target_top_share_last_half"] = float(series(arm, name, "target_top_share_last_half").mean())
                entry["target_top_steps_max"] = int(series(arm, name, "target_top_steps").max())
            if "q_after" in B.SCENARIOS[name]:
                entry["steps_to_switch_median"] = float(np.median(series(arm, name, "steps_to_switch")))
            table[arm][name] = entry
    comparisons = {
        "S3_m3_default_minus_ema_matched": B.paired(series("m3_default", "S3"), series("ema_matched", "S3")),
        "S3_m3_tuned_minus_ema_matched_tuned": B.paired(series("m3_tuned", "S3"), series("ema_matched_tuned", "S3")),
        "S3_m3_tuned_minus_ema_tuned": B.paired(series("m3_tuned", "S3"), series("ema_tuned", "S3")),
        "S1_first_best_m3_default_minus_ema_matched": B.paired(series("m3_default", "S1", "first_best"), series("ema_matched", "S1", "first_best")),
        "S1_first_best_m3_tuned_minus_ema_tuned": B.paired(series("m3_tuned", "S1", "first_best"), series("ema_tuned", "S1", "first_best")),
    }
    sys.path.insert(0, str(HERE))
    import exp_a_mutants as X
    combined = X.MUTANTS["M01 frozen-path check removed"] + X.MUTANTS["M02 adaptive allow-list removed"]
    name, row = X.run_mutant(("M17 frozen-path check and allow-list both removed (post hoc)", combined))
    report = {"note": "Post hoc. Written after Experiments A and B were read.", "m3_rate_grid": M3_RATES, "m3_tuning": {str(k): v for k, v in tuning.items()}, "m3_best_rate": best_rate, "ema_tuned_rate": tuned_ema,
              "ema_matched_rate": matched_rate, "ema_matched_tuned_rate": matched_tuned, "single_event": event, "table": table, "comparisons": comparisons, "combined_mutant": row}
    (RESULTS / "exp_posthoc.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({"comparisons": comparisons, "combined": row["caught_by_suite"]}, indent=0), flush=True)
    for arm in table:
        print(arm, {s: round(table[arm][s]["regret"], 3) for s in table[arm]}, "S1 first", table[arm]["S1"]["first_best_median"], "S3 switch", table[arm]["S3"]["steps_to_switch_median"], "S5 share", round(table[arm]["S5"]["target_top_share_last_half"], 3), "S6 max", table[arm]["S6"]["target_top_steps_max"], flush=True)


if __name__ == "__main__":
    main()
