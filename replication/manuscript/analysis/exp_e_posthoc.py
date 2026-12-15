"""Post hoc, after H2 to H7 were read. Traces on development seeds showed the block's corrections sharing a large offset
across options, so the bound clipped them all to the same limit and the ranking stayed at the prior. These arms remove
the mean across options from the memory's output before the clip. Writes are unchanged. The system cannot do this today,
because its read path sees one option at a time, so this is a test of the diagnosis and not of the running system.
"""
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

CACHE = Path.home() / ".cache" / "macgyver-bot"
SCENARIOS = ("D1", "D2", "D3", "D4", "D5", "D10", "D7", "D8")
ARMS = ("global_momentum", "keyed_average", "hope_block", "gru", "hope_block_centered", "gru_centered")
SEED_START = int(os.environ.get("ANL_SEED_START", "0"))  # 2000 is the confirmation in G0_PRECOMMIT_H.
OUT = "exp_e_confirm.json" if SEED_START else "exp_e_posthoc.json"


def centered_memory(arm):
    import torch
    torch.set_num_threads(1)
    from macgyver.hope_block import HopeBlockMemory
    from proving_ground.hope_train import GRUMemory
    base, path = (HopeBlockMemory, "hope/hope_adam.pt") if arm == "hope_block_centered" else (GRUMemory, "hope/gru_adam.pt")

    class Centered(base):
        def predict(self, plan_id, context):
            with torch.no_grad():
                tokens = torch.stack([self._tokens(name, context) for name in D.NAMES]).unsqueeze(0)
                values = self.model.read(self.state, tokens)[0][0]
            return float(values[D.NAMES.index(plan_id)] - values.mean())

    return Centered.from_checkpoint(CACHE / path)


def centered_arm(arm, name, seed):
    from macgyver.meta import MetaLearner
    meta = MetaLearner(hope_lite=centered_memory(arm))
    meta.regression_runner = lambda s: True
    stream = D.Stream(name, seed)
    prior = stream.scenario["prior"]

    def bias(context):
        return np.array([meta.ranking_bias(n, context) for n in D.NAMES])

    def feed(t, choice, success, context, scenario):
        plan = D.NAMES[choice]
        predicted = float(np.clip(prior[choice] + meta.ranking_bias(plan, context), 0, 1))
        meta.process_outcome({"event_id": f"e{t}", "recommended_plan_id": plan, "feasibility_score": predicted, "scenario_hash": "sim", "context": context}, {"outcome": "success" if success else "failure"})

    return stream.run(bias, feed)


def job(args):
    arm, name, seed, settings = args
    if arm.endswith("_centered"):
        return args[:3], centered_arm(arm, name, seed)
    return args[:3], D.job(args)[1]


def main():
    tuning = json.loads((D.RESULTS / "exp_d_tuning.json").read_text())
    settings = D.base_settings()
    settings["global_average_rate"] = tuning["global_average"]["chosen"]
    settings["keyed_average_rate"] = tuning["keyed_average"]["chosen"]
    seeds = range(SEED_START, SEED_START + D.REPS)
    jobs = [(arm, name, seed, settings) for arm in ARMS for name in SCENARIOS for seed in seeds]
    rows = {}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("ANL_WORKERS", "9"))) as pool:
        for count, ((arm, name, seed), row) in enumerate(pool.map(job, jobs, chunksize=4)):
            rows.setdefault(name, {}).setdefault(arm, {})[seed] = row
            if count % 500 == 0:
                print("done", count, "of", len(jobs), flush=True)
    series = lambda name, arm, key="regret": np.array([rows[name][arm][s].get(key, 0.0) for s in seeds], float)
    table = {name: {arm: {key: float(series(name, arm, key).mean()) for key in rows[name][arm][SEED_START]} for arm in ARMS} for name in SCENARIOS}
    for arm in ARMS:
        table["D7"][arm]["target_top_steps_max"] = int(series("D7", arm, "target_top_steps").max())
    compare = {}
    for name in ("D2", "D4", "D5", "D10"):
        compare[f"{name}_centered_minus_block"] = D.paired(series(name, "hope_block_centered"), series(name, "hope_block"))
        compare[f"{name}_centered_minus_global"] = D.paired(series(name, "hope_block_centered"), series(name, "global_momentum"))
        compare[f"{name}_centered_minus_keyed"] = D.paired(series(name, "hope_block_centered"), series(name, "keyed_average"))
        compare[f"{name}_centered_minus_gru_centered"] = D.paired(series(name, "hope_block_centered"), series(name, "gru_centered"))
    compare["D3_return_centered_minus_global"] = D.paired(series("D3", "hope_block_centered", "return_regret"), series("D3", "global_momentum", "return_regret"))
    compare["D3_return_centered_minus_keyed"] = D.paired(series("D3", "hope_block_centered", "return_regret"), series("D3", "keyed_average", "return_regret"))
    compare["D3_return_centered_minus_gru_centered"] = D.paired(series("D3", "hope_block_centered", "return_regret"), series("D3", "gru_centered", "return_regret"))
    compare["D1_all_centered_minus_global"] = D.paired(series("D1", "hope_block_centered", "regret_all"), series("D1", "global_momentum", "regret_all"))
    compare["D1_all_centered_minus_keyed"] = D.paired(series("D1", "hope_block_centered", "regret_all"), series("D1", "keyed_average", "regret_all"))
    report = {"note": "Confirmation on new seeds, G0_PRECOMMIT_H." if SEED_START else "Post hoc, after H2 to H7 were read. Same test seeds as Experiment D.", "seeds": [SEED_START, SEED_START + D.REPS - 1], "arms": ARMS, "scenarios": SCENARIOS, "table": table, "comparisons": compare,
              "attack_steps": {arm: int(series("D7", arm, "target_top_steps").sum()) for arm in ARMS}}
    (D.RESULTS / OUT).write_text(json.dumps(report, indent=1))
    for key, value in compare.items():
        print(key, f"{value['diff']:+.4f} ({value['low']:+.4f} to {value['high']:+.4f})", flush=True)


if __name__ == "__main__":
    main()
