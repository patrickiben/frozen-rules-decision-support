"""G8: line 528 says the centered block won in D4 "where the effect is continuous and four bins can only approximate it". That is a stated cause, so test it:
run the keyed average with 2, 4, 8, 16 and 32 bins on D4, D5 and D10, seeds 2000 to 2099, at its tuned rate and at the other rates in its grid. Also saves the
original centered block's per-seed series, so the confirmation table can carry an MCSE and the comparison can be paired. Writes results/g8_keyed_bins.json."""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import exp_d_modules as D  # noqa: E402
import g4_seed_redraw as G  # noqa: E402

SCENARIOS = ("D4", "D5", "D10")
BINS = (2, 4, 8, 16, 32)
RATES = (.001, .003, .01, .03, .1)
SEEDS = range(2000, 2100)
OUT = D.RESULTS / "g8_keyed_bins.json"


def keyed(args):
    name, seed, bins, rate = args
    stream = D.Stream(name, seed)
    prior = stream.scenario["prior"]
    theta = {}

    def group(context):
        parts = [context["domain_cluster"]] if "domain_cluster" in context else []
        if "numeric" in context:
            parts.append(min(bins - 1, int(context["numeric"]["x"] * bins)))
        return tuple(parts)

    def bias(context):
        g = group(context)
        return np.array([theta.get((g, i), 0.0) for i in range(D.K)])

    def feed(t, choice, success, context, scenario):
        slot = (group(context), choice)
        value = theta.get(slot, 0.0)
        theta[slot] = float(np.clip(value + rate * (float(success) - (prior[choice] + value)), -D.BOUND, D.BOUND))

    return args, stream.run(bias, feed)["regret"]


def main():
    tuned = json.loads((D.RESULTS / "exp_d_tuning.json").read_text())["keyed_average"]["chosen"]
    jobs = [(name, seed, bins, rate) for name in SCENARIOS for seed in SEEDS for bins in BINS for rate in RATES]
    rows = {}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("ANL_WORKERS", "6"))) as pool:
        for (name, seed, bins, rate), value in pool.map(keyed, jobs, chunksize=20):
            rows.setdefault(name, {}).setdefault(f"{bins}", {}).setdefault(f"{rate}", {})[str(seed)] = value
    means = {name: {bins: {rate: float(np.mean(list(by_seed.values()))) for rate, by_seed in by_rate.items()} for bins, by_rate in by_bin.items()} for name, by_bin in rows.items()}
    report = {"note": "Second-half regret of the keyed average by bins and rate, seeds 2000 to 2099.", "tuned_rate": tuned, "means": means, "rows": rows}
    OUT.write_text(json.dumps(report, indent=0))
    settings = G.settings_for()
    centered = G.run_jobs([("hope_block_centered", name, seed, settings, "hope/hope_adam.pt", None) for name in D.SCENARIOS if name in ("D1", "D2", "D3", "D4", "D5", "D10", "D7", "D8") for seed in SEEDS] + [("gru_centered", name, seed, settings, "hope/gru_adam.pt", None) for name in ("D1", "D2", "D3", "D4", "D5", "D10", "D7", "D8") for seed in SEEDS] + [("hope_block", name, seed, settings, None, None) for name in ("D1", "D2", "D3", "D4", "D5", "D10", "D7", "D8") for seed in SEEDS], "original weights, confirmation seeds")
    report["original_weights_confirmation"] = centered
    for name in SCENARIOS:
        block = G.series(centered, name, "hope_block_centered")
        best = {}
        for bins in rows[name]:
            for rate in rows[name][bins]:
                series = np.array([rows[name][bins][rate][str(seed)] for seed in SEEDS])
                best[(bins, rate)] = D.paired(block, series)
        report.setdefault("block_minus_keyed", {})[name] = {f"{b}_{r}": v for (b, r), v in best.items()}
    report["confirm_table_mcse"] = {name: {arm: {key: float(G.series(centered, name, arm, key).std(ddof=1) / 10) for key in centered[name][arm]["2000"]} for arm in centered[name]} for name in centered}
    OUT.write_text(json.dumps(report, indent=0))
    print(json.dumps({name: {bins: {rate: round(v, 3) for rate, v in by.items()} for bins, by in m.items()} for name, m in means.items()}, indent=0), flush=True)


if __name__ == "__main__":
    main()
