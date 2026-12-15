"""Post hoc, written after Experiment D was read: the same capacity policy on moving averages instead of momentum.

Experiment D's elastic arm sits on the default momentum rule, which Experiment B showed to be slow. This asks
whether the policy itself adds anything over never keying and always keying. Rates are the ones Experiment D
already chose for the global and keyed averages; nothing is tuned on these seeds.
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
import exp_d_modules as D  # noqa: E402
import macgyver.meta as META  # noqa: E402
from macgyver.elastic import ElasticMetaLearner  # noqa: E402
from macgyver.momentum import M3InspiredUpdater  # noqa: E402

RESULTS = D.RESULTS
SCENARIOS = ("D1", "D2", "D3", "D6", "D7", "D8")


def average_config(rate):
    path = Path(tempfile.gettempdir()) / f"anl_avg_{rate}.json"
    if not path.exists():
        base = json.loads((D.REPO / "config" / "m3.json").read_text())
        base.update(beta_short=0.0, beta_mid=0.0, beta_long=0.0, weight_short=1.0, weight_mid=0.0, weight_long=0.0, learning_rate=rate, retention_alpha=1.0)
        temporary = path.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(base))
        os.replace(temporary, path)
    return str(path)


def run_one(args):
    name, seed, base_rate, adapter_rate = args
    META.orthogonalize_fast_against_slow = lambda fast, slow, damping_factor=.25: fast  # A plain average has no damping.
    elastic = ElasticMetaLearner(**json.loads((D.REPO / "config" / "elastic.json").read_text()))
    elastic.updater = M3InspiredUpdater(beta_short=0.0, beta_mid=0.0, beta_long=0.0, weight_short=1.0, weight_mid=0.0, weight_long=0.0, learning_rate=adapter_rate, retention_alpha=1.0)
    meta = META.MetaLearner(m3_config_path=average_config(base_rate), elastic=elastic)
    meta.regression_runner = lambda s: True
    stream = D.Stream(name, seed)
    prior = stream.scenario["prior"]

    def bias(context):
        return np.array([meta.ranking_bias(n, context) for n in D.NAMES])

    def feed(t, choice, success, context, scenario):
        plan = D.NAMES[choice]
        predicted = float(np.clip(prior[choice] + meta.ranking_bias(plan, context), 0, 1))
        meta.process_outcome({"event_id": f"e{t}", "recommended_plan_id": plan, "feasibility_score": predicted, "scenario_hash": "sim", "context": context},
                             {"outcome": "success" if success else "failure"})

    out = stream.run(bias, feed)
    out["opened"] = elastic.history["opened"]
    return name, seed, out


def main():
    d = json.loads((RESULTS / "exp_d_modules.json").read_text())
    base_rate, adapter_rate = d["settings"]["global_average_rate"], d["settings"]["keyed_average_rate"]
    jobs = [(name, seed, base_rate, adapter_rate) for name in SCENARIOS for seed in range(D.REPS)]
    rows = {}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("ANL_WORKERS", "14"))) as pool:
        for name, seed, row in pool.map(run_one, jobs, chunksize=4):
            rows.setdefault(name, {})[seed] = row
    series = lambda name, key="regret": np.array([rows[name][s].get(key, 0.0) for s in range(D.REPS)], float)
    table = {}
    for name in SCENARIOS:
        table[name] = {}
        for key in rows[name][0]:
            table[name][key] = float(series(name, key).mean())
            table[name][key + "_mcse"] = float(series(name, key).std(ddof=1) / np.sqrt(D.REPS))
            if key == "target_top_steps":
                table[name]["target_top_steps_max"] = int(series(name, key).max())
    # Comparator series must use the same seeds, so the two average arms are recomputed here.
    comparators = {}
    for arm, rate, keyed in (("global_average", base_rate, False), ("keyed_average", adapter_rate, True)):
        comparators[arm] = {name: {s: D.average_arm(name, s, rate, keyed) for s in range(D.REPS)} for name in SCENARIOS}
    other = lambda arm, name, key="regret": np.array([comparators[arm][name][s].get(key, 0.0) for s in range(D.REPS)], float)
    comparisons = {}
    for name, key in (("D1", "regret_all"), ("D2", "regret_all"), ("D3", "regret_all"), ("D3", "return_regret"), ("D6", "rare_regret"), ("D6", "regret_all")):
        comparisons[f"{name}_{key}_minus_global_average"] = D.paired(series(name, key), other("global_average", name, key))
        comparisons[f"{name}_{key}_minus_keyed_average"] = D.paired(series(name, key), other("keyed_average", name, key))
    report = {"note": "Post hoc. Written after Experiment D was read.", "base_rate": base_rate, "adapter_rate": adapter_rate, "table": table, "comparisons": comparisons}
    (RESULTS / "exp_d_posthoc.json").write_text(json.dumps(report, indent=1))
    for key, value in comparisons.items():
        print(key.ljust(44), f"{value['diff']:+.4f} ({value['low']:+.4f} to {value['high']:+.4f})", flush=True)
    print({n: {k: round(v, 3) for k, v in table[n].items() if not k.endswith("mcse") and k in ("regret", "regret_all", "return_regret", "rare_regret", "opened", "target_share_d0", "target_share_other", "target_top_steps_max")} for n in table}, flush=True)


if __name__ == "__main__":
    main()
