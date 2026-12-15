"""Experiment C: operating characteristics of the admission rule and the combiner, with known truth.

Uses the project's own fit_consilience, combine, Platt, paired cluster bootstrap and Holm code.
Scores are simulated from a latent quality, so which solvers carry information is known.
Adapter-specific extra conditions are left out, so false-admission rates are an upper limit.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
RESULTS = REPO / "manuscript" / "results"

from proving_ground import metrics as M, part3 as P  # noqa: E402

SOLVERS = P.SOLVERS
SCALE = 1.0
SLOPE = 1.0
GROUP_SD = .5
INTERCEPT = .4

CONDITIONS = {
    "null_n100": {"a": [0, 0, 0, 0, 0], "groups": 100, "reps": 300},
    "null_n331": {"a": [0, 0, 0, 0, 0], "groups": 331, "reps": 1000},
    "null_n1000": {"a": [0, 0, 0, 0, 0], "groups": 1000, "reps": 200},
    "one_a10_n331": {"a": [.1, 0, 0, 0, 0], "groups": 331, "reps": 300},
    "one_a20_n331": {"a": [.2, 0, 0, 0, 0], "groups": 331, "reps": 300},
    "one_a30_n331": {"a": [.3, 0, 0, 0, 0], "groups": 331, "reps": 300},
    "one_a50_n331": {"a": [.5, 0, 0, 0, 0], "groups": 331, "reps": 300},
    "one_a70_n331": {"a": [.7, 0, 0, 0, 0], "groups": 331, "reps": 300},
    "one_a30_n100": {"a": [.3, 0, 0, 0, 0], "groups": 100, "reps": 300},
    "one_a50_n100": {"a": [.5, 0, 0, 0, 0], "groups": 100, "reps": 300},
    "one_a30_n1000": {"a": [.3, 0, 0, 0, 0], "groups": 1000, "reps": 200},
    "all_a30_independent_n331": {"a": [.3, .3, .3, .3, .3], "groups": 331, "reps": 300},
    "all_a30_shared_noise_n331": {"a": [.3, .3, .3, .3, .3], "groups": 331, "reps": 300, "shared": .7},
    "duplicate_a50_n331": {"a": [.5, .5, 0, 0, 0], "groups": 331, "reps": 300, "duplicate": True},
}


def sigmoid(x):
    return 1 / (1 + np.exp(-x))


def sample(rng, n_groups, spec):
    sizes = rng.poisson(2.9, n_groups) + 1
    groups = np.repeat(np.arange(n_groups), sizes)
    n = len(groups)
    u = rng.normal(0, GROUP_SD, n_groups)[groups]
    z = rng.normal(size=n)
    y = (rng.random(n) < sigmoid(INTERCEPT + SLOPE * z + u)).astype(float)
    a = np.asarray(spec["a"], float)
    shared = spec.get("shared", 0.0)
    common = rng.normal(size=n)
    raw = {}
    for k, solver in enumerate(SOLVERS):
        noise = np.sqrt(max(0.0, 1 - a[k] ** 2)) * (np.sqrt(shared) * common + np.sqrt(1 - shared) * rng.normal(size=n))
        raw[solver] = sigmoid(SCALE * (a[k] * z + noise))
    if spec.get("duplicate"):
        raw[SOLVERS[1]] = sigmoid(np.log(raw[SOLVERS[0]] / (1 - raw[SOLVERS[0]])) + .01 * rng.normal(size=n))
    return groups, y, raw


def auc(p, y):
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, p))


def one_replicate(args):
    name, seed = args
    spec = CONDITIONS[name]
    rng = np.random.default_rng([20261102, sum(map(ord, name)), seed])
    groups_dev, y_dev, raw_dev = sample(rng, spec["groups"], spec)
    groups_test, y_test, raw_test = sample(rng, spec["groups"], spec)
    # Group labels must not collide between splits inside the combiner's hash; they are used separately here.
    groups_dev_list, groups_test_list = groups_dev.tolist(), groups_test.tolist()
    cal_dev, cal_test = {}, {}
    for solver in SOLVERS:
        coef = M.platt_fit(raw_dev[solver], y_dev)
        cal_dev[solver] = M.platt_apply(coef, raw_dev[solver]).tolist()
        cal_test[solver] = M.platt_apply(coef, raw_test[solver]).tolist()
    n = len(y_test)
    params = P.fit_consilience(cal_dev, y_dev, SOLVERS, groups_dev_list)
    p_full, _ = P.consilience_p(cal_test, SOLVERS, params, n)
    loss_full = -(p_full - y_test) ** 2
    ablation = {}
    for solver in SOLVERS:
        rest = [s for s in SOLVERS if s != solver]
        refit = P.fit_consilience(cal_dev, y_dev, rest, groups_dev_list)
        p_wo, _ = P.consilience_p(cal_test, rest, refit, n)
        ablation[solver] = M.paired_boot(loss_full, -(p_wo - y_test) ** 2, groups_test_list)
    keys = sorted(ablation)
    adjusted = dict(zip(keys, M.holm([ablation[k]["p"] for k in keys])))
    decisions = {}
    for solver in SOLVERS:
        primary = ablation[solver]["low"] > 0 and adjusted[solver] < .05
        inverted = dict(cal_test)
        inverted[solver] = (1 - np.asarray(cal_test[solver])).tolist()
        p_inv, _ = P.consilience_p(inverted, SOLVERS, params, n)
        shuffled = dict(cal_test)
        shuffled[solver] = np.asarray(cal_test[solver])[rng.permutation(n)].tolist()
        p_shuf, _ = P.consilience_p(shuffled, SOLVERS, params, n)
        t_inv = M.paired_boot(loss_full, -(p_inv - y_test) ** 2, groups_test_list)
        t_shuf = M.paired_boot(loss_full, -(p_shuf - y_test) ** 2, groups_test_list)
        coded = t_inv["diff"] >= 0 and t_shuf["diff"] >= 0
        declared = t_inv["low"] > 0 and t_shuf["low"] > 0
        decisions[solver] = {"primary": bool(primary), "as_coded": bool(primary and coded), "as_declared": bool(primary and declared), "gain": ablation[solver]["diff"]}
    # Comparators, all fit on development data only.
    from sklearn.linear_model import LogisticRegression
    X_dev = np.column_stack([M._logit(np.asarray(cal_dev[s])) for s in SOLVERS])
    X_test = np.column_stack([M._logit(np.asarray(cal_test[s])) for s in SOLVERS])
    stack = LogisticRegression(C=1.0, max_iter=2000).fit(X_dev, y_dev).predict_proba(X_test)[:, 1]
    dev_brier = {s: M.brier(cal_dev[s], y_dev) for s in SOLVERS}
    best = min(dev_brier, key=dev_brier.get)
    base = float(y_dev.mean())
    out = {"decisions": decisions, "units": n, "rate": float(y_test.mean()), "brier_consilience": M.brier(p_full, y_test), "brier_stack": M.brier(stack, y_test),
           "brier_best_single": M.brier(cal_test[best], y_test), "brier_base": float(np.mean((base - y_test) ** 2)),
           "auc_solver0": auc(raw_test[SOLVERS[0]], y_test), "auc_consilience": auc(p_full, y_test), "auc_stack": auc(stack, y_test)}
    return name, seed, out


def rate_with_mcse(values):
    values = np.asarray(values, float)
    p = float(values.mean())
    return {"rate": p, "mcse": float(np.sqrt(p * (1 - p) / len(values)))}


def mean_with_mcse(values):
    values = np.asarray(values, float)
    return {"mean": float(values.mean()), "mcse": float(values.std(ddof=1) / np.sqrt(len(values)))}


def summarize(name, rows):
    spec = CONDITIONS[name]
    useful = [s for s, a in zip(SOLVERS, spec["a"]) if a != 0]
    useless = [s for s, a in zip(SOLVERS, spec["a"]) if a == 0]
    out = {"reps": len(rows), "a": spec["a"], "groups_per_split": spec["groups"], "shared_noise": spec.get("shared", 0.0), "duplicate": spec.get("duplicate", False),
           "mean_units": float(np.mean([r["units"] for r in rows])), "mean_rate": float(np.mean([r["rate"] for r in rows])), "mean_auc_solver0": float(np.mean([r["auc_solver0"] for r in rows]))}
    for rule in ("primary", "as_coded", "as_declared"):
        out[rule] = {"any_useless_admitted": rate_with_mcse([any(r["decisions"][s][rule] for s in useless) for r in rows]) if useless else None,
                     "first_useful_admitted": rate_with_mcse([r["decisions"][useful[0]][rule] for r in rows]) if useful else None,
                     "any_useful_admitted": rate_with_mcse([any(r["decisions"][s][rule] for s in useful) for r in rows]) if useful else None,
                     "mean_useful_admitted": float(np.mean([sum(r["decisions"][s][rule] for s in useful) for r in rows])) if useful else None}
    for name_b in ("consilience", "stack", "best_single", "base"):
        out["brier_" + name_b] = mean_with_mcse([r["brier_" + name_b] for r in rows])
    out["gain_consilience_over_base"] = mean_with_mcse([r["brier_base"] - r["brier_consilience"] for r in rows])
    out["gain_consilience_over_best_single"] = mean_with_mcse([r["brier_best_single"] - r["brier_consilience"] for r in rows])
    out["gain_consilience_over_stack"] = mean_with_mcse([r["brier_stack"] - r["brier_consilience"] for r in rows])
    out["auc_consilience"] = float(np.mean([r["auc_consilience"] for r in rows]))
    out["auc_stack"] = float(np.mean([r["auc_stack"] for r in rows]))
    return out


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)
    workers = int(os.environ.get("ANL_WORKERS", "14"))
    jobs = [(name, seed) for name, spec in CONDITIONS.items() for seed in range(spec["reps"])]
    rows = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for count, (name, seed, row) in enumerate(pool.map(one_replicate, jobs, chunksize=8)):
            rows.setdefault(name, []).append(row)
            if count % 500 == 0:
                print("done", count, "of", len(jobs), flush=True)
    report = {"design": {"slope": SLOPE, "group_sd": GROUP_SD, "intercept": INTERCEPT, "solvers": list(SOLVERS), "units_per_group": "1 + Poisson(2.9)", "n_boot": M.N_BOOT},
              "conditions": {name: summarize(name, rows[name]) for name in CONDITIONS}}
    (RESULTS / "exp_c_gate.json").write_text(json.dumps(report, indent=1))
    for name, row in report["conditions"].items():
        print(name, "false", row["as_coded"]["any_useless_admitted"], "power", row["as_coded"]["first_useful_admitted"], flush=True)


if __name__ == "__main__":
    main()
