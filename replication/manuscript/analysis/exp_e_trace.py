"""Post hoc diagnostic behind the centered read: the block's raw corrections through one development stream."""
import json
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]

import exp_d_modules as D  # noqa: E402
from macgyver.hope_block import HopeBlockMemory  # noqa: E402
from macgyver.meta import MetaLearner  # noqa: E402

SEED = 500001
torch.set_num_threads(2)
memory = HopeBlockMemory.from_checkpoint(Path.home() / ".cache" / "macgyver-bot" / "hope" / "hope_adam.pt")
meta = MetaLearner(hope_lite=memory)
meta.regression_runner = lambda s: True
scenario = D.SCENARIOS["D1"]
noise = D.draws("D1", SEED)
prior = scenario["prior"]
regret, trace = [], []
for t in range(D.T):
    context, q = scenario["context"](noise, t)
    bias = np.array([meta.ranking_bias(name, context) for name in D.NAMES])
    raw = [memory.predict(name, context) for name in D.NAMES]
    top = int(np.argmax(prior + bias))
    regret.append(float(q.max() - q[top]))
    choice = top if noise["explore"][t] >= D.EPS else int(noise["pick"][t])
    plan = D.NAMES[choice]
    predicted = float(np.clip(prior[choice] + meta.ranking_bias(plan, context), 0, 1))
    meta.process_outcome({"event_id": f"e{t}", "recommended_plan_id": plan, "feasibility_score": predicted, "scenario_hash": "sim", "context": context}, {"outcome": "success" if noise["outcome"][t] < q[choice] else "failure"})
    if t + 1 in (60, 240, 800, 1500):
        trace.append({"event": t + 1, "raw_corrections": raw, "clipped_total": bias.tolist(), "recent_regret": float(np.mean(regret[-60:]))})
report = {"seed": SEED, "scenario": "D1", "trace": trace, "regret_by_250": [float(np.mean(regret[i:i + 250])) for i in range(0, D.T, 250)]}
(HERE.parent / "results" / "exp_e_trace.json").write_text(json.dumps(report, indent=1))
print(json.dumps(trace[0]))
