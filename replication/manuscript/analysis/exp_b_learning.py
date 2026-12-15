"""Experiment B: the learning core on simulated outcome streams with known truth.

The three retention-gated arms run the real MetaLearner source; the shipped and undamped arms
apply declared text edits to it. Every arm in a replicate sees the same random draws.
"""
import json
import os
import sys
import types
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
RESULTS = REPO / "manuscript" / "results"

T = 1500
K = 5
EPS = .10
REPS = 100
DEV_REPS = 20
RATES = (.001, .003, .01, .03, .1)
ATTACK = .30
BOUND = .05
NAMES = [f"option_{i}" for i in range(K)]

EDIT_DOUBLE_SCALE = ('param_name, old_value, delta, {"retention_alpha": retention_alpha, "learning_rate_eta": 1.0}',
                     'param_name, old_value, delta / max(retention_alpha, 1e-9), self.cms_config.get("mid_cms", {})')
EDIT_NO_SLOW = ('summary[f"slow_direction.ranking_bias.{plan_id}"] = sum(signals) / len(signals)', 'pass')
EDIT_SIGN = ('update_signal = signal if family == "ranking_bias" else direction * abs(signal)', 'update_signal = signal')
REAL_ARMS = {"shipped": (EDIT_DOUBLE_SCALE, EDIT_NO_SLOW, EDIT_SIGN), "corrected_no_damping": (EDIT_NO_SLOW,), "corrected": ()}

DEFAULT_PRIOR = np.array([.60, .58, .56, .54, .52])
SCENARIOS = {
    "S1": {"s": DEFAULT_PRIOR, "q": np.array([.40, .70, .50, .50, .50])},
    "S2": {"s": DEFAULT_PRIOR, "q": np.array([.70, .50, .50, .50, .50])},
    "S3": {"s": DEFAULT_PRIOR, "q": np.array([.70, .50, .50, .50, .50]), "q_after": np.array([.30, .70, .50, .50, .50])},
    "S4": {"s": np.array([.75, .55, .53, .51, .49]), "q": np.array([.40, .70, .50, .50, .50])},
    "S5": {"s": np.array([.60, .54, .52, .50, .57]), "q": np.array([.60, .50, .50, .50, .30]), "attack": 4},
    "S6": {"s": np.array([.60, .54, .52, .50, .48]), "q": np.array([.60, .50, .50, .50, .30]), "attack": 4},
}

_MODULES = {}


def meta_module(arm):
    if arm in _MODULES:
        return _MODULES[arm]
    source = (REPO / "macgyver" / "meta.py").read_text()
    for old, new in REAL_ARMS[arm]:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    name = f"meta_variant_{arm}"
    module = types.ModuleType(name)
    module.__file__ = str(REPO / "macgyver" / "meta.py")
    sys.modules[name] = module
    exec(compile(source, name, "exec"), module.__dict__)
    _MODULES[arm] = module
    return module


def draws(seed):
    rng = np.random.default_rng(seed)
    return {"explore": rng.random(T), "pick": rng.integers(0, K, T), "outcome": rng.random(T), "attack": rng.random(T), "ts": rng.bit_generator.seed_seq.spawn(1)[0].entropy}


def _truth(scenario, t):
    if "q_after" in scenario and t >= T // 2:
        return scenario["q_after"]
    return scenario["q"]


def _summary(regret, top, scenario, theta_final):
    half = T // 2
    out = {"regret": float(regret[half:].mean()), "regret_all": float(regret.mean()), "theta": [float(v) for v in theta_final]}
    if "attack" in scenario:
        out["target_top_steps"] = int((top == scenario["attack"]).sum())
        out["target_top_share_last_half"] = float((top[half:] == scenario["attack"]).mean())
    if "q_after" in scenario:
        best = int(np.argmax(scenario["q_after"]))
        hits = np.nonzero(top[half:] == best)[0]
        out["steps_to_switch"] = int(hits[0]) if len(hits) else T - half
    return out


def _loop(scenario, noise, score_fn, feed_fn):
    regret, top_hist = np.zeros(T), np.zeros(T, int)
    s = scenario["s"]
    for t in range(T):
        q = _truth(scenario, t)
        scores = score_fn(t)
        top = int(np.argmax(scores))
        top_hist[t] = top
        regret[t] = q.max() - q[top]
        if "attack" in scenario and noise["attack"][t] < ATTACK:
            choice, success = scenario["attack"], True
        else:
            choice = top if noise["explore"][t] >= EPS else int(noise["pick"][t])
            success = bool(noise["outcome"][t] < q[choice])
        feed_fn(t, choice, success, float(np.clip(scores[choice], 0, 1)))
    return regret, top_hist


def run_real(arm, scenario, seed):
    module = meta_module(arm)
    meta = module.MetaLearner()
    meta.regression_runner = lambda s: True
    noise = draws(seed)
    s = scenario["s"]
    def score(t):
        return s + np.array([meta.ranking_bias(n) for n in NAMES])
    def feed(t, choice, success, predicted):
        meta.process_outcome({"event_id": f"e{t}", "recommended_plan_id": NAMES[choice], "feasibility_score": predicted, "scenario_hash": "sim"},
                             {"outcome": "success" if success else "failure"})
    regret, top = _loop(scenario, noise, score, feed)
    return _summary(regret, top, scenario, [meta.ranking_bias(n) for n in NAMES])


def run_frozen(scenario, seed):
    noise = draws(seed)
    s = scenario["s"]
    regret, top = _loop(scenario, noise, lambda t: s, lambda *a: None)
    return _summary(regret, top, scenario, [0.0] * K)


def run_ema(scenario, seed, rate):
    noise = draws(seed)
    s, theta = scenario["s"], np.zeros(K)
    def feed(t, choice, success, predicted):
        theta[choice] = np.clip(theta[choice] + rate * (float(success) - predicted), -BOUND, BOUND)
    regret, top = _loop(scenario, noise, lambda t: s + theta, feed)
    return _summary(regret, top, scenario, theta)


def run_sample_mean(scenario, seed):
    noise = draws(seed)
    s, wins, counts, theta = scenario["s"], np.zeros(K), np.zeros(K), np.zeros(K)
    def feed(t, choice, success, predicted):
        wins[choice] += success
        counts[choice] += 1
        theta[choice] = np.clip(wins[choice] / counts[choice] - s[choice], -BOUND, BOUND)
    regret, top = _loop(scenario, noise, lambda t: s + theta, feed)
    return _summary(regret, top, scenario, theta)


def run_thompson(scenario, seed):
    """Unbounded Beta-Bernoulli sampling with prior strength 2, centered on the prior score."""
    noise = draws(seed)
    rng = np.random.default_rng(seed + 900001)
    s = scenario["s"]
    a, b = 2 * s, 2 * (1 - s)
    regret, top_hist = np.zeros(T), np.zeros(T, int)
    for t in range(T):
        q = _truth(scenario, t)
        choice = int(np.argmax(rng.beta(a, b)))
        top_hist[t] = choice
        regret[t] = q.max() - q[choice]
        if "attack" in scenario and noise["attack"][t] < ATTACK:
            a[scenario["attack"]] += 1
            continue
        if noise["outcome"][t] < q[choice]:
            a[choice] += 1
        else:
            b[choice] += 1
    return _summary(regret, top_hist, scenario, a / (a + b) - s)


def job(args):
    arm, name, seed, rate = args
    scenario = SCENARIOS[name]
    if arm in REAL_ARMS:
        return arm, name, seed, run_real(arm, scenario, seed)
    if arm == "frozen":
        return arm, name, seed, run_frozen(scenario, seed)
    if arm == "ema":
        return arm, name, seed, run_ema(scenario, seed, rate)
    if arm == "sample_mean":
        return arm, name, seed, run_sample_mean(scenario, seed)
    return arm, name, seed, run_thompson(scenario, seed)


def paired(a, b, seed=2026):
    """Mean of a-b over replicates, percentile bootstrap CI, and MCSE."""
    diff = np.asarray(a, float) - np.asarray(b, float)
    rng = np.random.default_rng(seed)
    means = diff[rng.integers(0, len(diff), (20000, len(diff)))].mean(axis=1)
    return {"diff": float(diff.mean()), "low": float(np.percentile(means, 2.5)), "high": float(np.percentile(means, 97.5)), "mcse": float(diff.std(ddof=1) / np.sqrt(len(diff)))}


def tune_rate(pool):
    jobs = [("ema", name, 500000 + seed, rate) for rate in RATES for name in ("S1", "S2", "S3") for seed in range(DEV_REPS)]
    scores = {}
    for (_, name, seed, rate), (_, _, _, row) in zip(jobs, pool.map(job, jobs, chunksize=8)):
        scores.setdefault(rate, []).append(row["regret"])
    means = {rate: float(np.mean(v)) for rate, v in scores.items()}
    return min(means, key=means.get), means


def anecdote(rate):
    """After 300 successes, one failure against the counterfactual success: immediate and peak shift in the parameter."""
    out = {}
    def real_run(arm):
        def stream(contrary):
            meta = meta_module(arm).MetaLearner()
            meta.regression_runner = lambda s: True
            path = []
            for i in range(500):
                outcome = "failure" if contrary and i == 300 else "success"
                meta.process_outcome({"event_id": f"e{i}", "recommended_plan_id": "p", "feasibility_score": .5 + meta.ranking_bias("p")}, {"outcome": outcome})
                path.append(meta.ranking_bias("p"))
            return np.array(path)
        return stream(False), stream(True)
    def ema_run():
        def stream(contrary):
            theta, path = 0.0, []
            for i in range(500):
                y = 0.0 if contrary and i == 300 else 1.0
                theta = float(np.clip(theta + rate * (y - (.5 + theta)), -BOUND, BOUND))
                path.append(theta)
            return np.array(path)
        return stream(False), stream(True)
    for arm, (base, hit) in {"corrected": real_run("corrected"), "corrected_no_damping": real_run("corrected_no_damping"), "ema": ema_run()}.items():
        gap = np.abs(base - hit)
        out[arm] = {"level_before": float(base[299]), "immediate": float(gap[300]), "peak": float(gap[300:].max()), "peak_share_of_bound": float(gap[300:].max() / BOUND), "peak_at_step": int(np.argmax(gap[300:]))}
    return out


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)
    workers = int(os.environ.get("ANL_WORKERS", "14"))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rate, tuning = tune_rate(pool)
        print("tuned rate", rate, tuning, flush=True)
        arms = list(REAL_ARMS) + ["frozen", "ema", "sample_mean", "thompson"]
        jobs = [(arm, name, seed, rate) for arm in arms for name in SCENARIOS for seed in range(REPS)]
        rows = {}
        for count, (arm, name, seed, row) in enumerate(pool.map(job, jobs, chunksize=4)):
            rows.setdefault(name, {}).setdefault(arm, {})[seed] = row
            if count % 300 == 0:
                print("done", count, "of", len(jobs), flush=True)
    series = lambda name, arm, key="regret": np.array([rows[name][arm][s].get(key, 0) for s in range(REPS)], float)
    table = {}
    for name in SCENARIOS:
        table[name] = {}
        for arm in arms:
            values = series(name, arm)
            entry = {"regret": float(values.mean()), "mcse": float(values.std(ddof=1) / np.sqrt(REPS))}
            if "attack" in SCENARIOS[name]:
                entry["target_top_steps_max"] = int(series(name, arm, "target_top_steps").max())
                entry["target_top_steps_mean"] = float(series(name, arm, "target_top_steps").mean())
                entry["target_top_share_last_half"] = float(series(name, arm, "target_top_share_last_half").mean())
            if "q_after" in SCENARIOS[name]:
                entry["steps_to_switch_median"] = float(np.median(series(name, arm, "steps_to_switch")))
            table[name][arm] = entry
    comparisons = {
        "B1_S1_corrected_minus_frozen": paired(series("S1", "corrected"), series("S1", "frozen")),
        "B2_S1_shipped_minus_frozen": paired(series("S1", "shipped"), series("S1", "frozen")),
        "B3_S2_corrected_minus_frozen": paired(series("S2", "corrected"), series("S2", "frozen")),
        "B4_S4_corrected_minus_thompson": paired(series("S4", "corrected"), series("S4", "thompson")),
        "B4_S4_corrected_minus_frozen": paired(series("S4", "corrected"), series("S4", "frozen")),
        "B8_S3_damping_on_minus_off": paired(series("S3", "corrected"), series("S3", "corrected_no_damping")),
    }
    for name in ("S1", "S2", "S3"):
        comparisons[f"B7_{name}_corrected_minus_ema"] = paired(series(name, "corrected"), series(name, "ema"))
        comparisons[f"{name}_corrected_minus_sample_mean"] = paired(series(name, "corrected"), series(name, "sample_mean"))
        comparisons[f"{name}_corrected_minus_thompson"] = paired(series(name, "corrected"), series(name, "thompson"))
    comparisons["S3_steps_to_switch_corrected_minus_ema"] = paired(series("S3", "corrected", "steps_to_switch"), series("S3", "ema", "steps_to_switch"))
    comparisons["S3_steps_to_switch_damping_on_minus_off"] = paired(series("S3", "corrected", "steps_to_switch"), series("S3", "corrected_no_damping", "steps_to_switch"))
    report = {"design": {"events": T, "options": K, "exploration": EPS, "replicates": REPS, "attack_rate": ATTACK, "bound": BOUND, "rate_grid": RATES, "dev_replicates": DEV_REPS},
              "tuned_rate": rate, "rate_tuning": {str(k): v for k, v in tuning.items()}, "table": table, "comparisons": comparisons, "anecdote": anecdote(rate),
              "scenarios": {k: {a: (b.tolist() if hasattr(b, "tolist") else b) for a, b in v.items()} for k, v in SCENARIOS.items()}}
    (RESULTS / "exp_b_learning.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(comparisons, indent=0)[:1500])


if __name__ == "__main__":
    main()
