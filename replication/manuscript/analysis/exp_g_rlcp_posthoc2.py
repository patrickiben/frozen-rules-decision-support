"""Post hoc: does the false-context arm follow a false context on cities it never trained on?"""
import json
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO)]

from exp_g_rlcp_posthoc import false_context_arm  # noqa: E402
from proving_ground import laya_runner as L  # noqa: E402
from proving_ground.rlcp_train import OTHER, TARGET, TEST_TEMPLATES, Runner, fact_rows  # noqa: E402

SEEDS = 5
base = L.CACHE / "laya_finetuned_B"
rows = fact_rows(OTHER, TEST_TEMPLATES, "false")
original = Runner(base, "mps").accuracy(rows)
trained = []
for seed in range(SEEDS):
    student = false_context_arm(seed, base, TARGET, "mps")
    trained.append(student.accuracy(rows))
    print(seed, round(trained[-1], 3), flush=True)
    del student
    torch.mps.empty_cache()
diff = np.array(trained) - original
half = 2.776 * diff.std(ddof=1) / np.sqrt(len(diff))
report = {"original": original, "trained": trained, "diff": float(diff.mean()), "low": float(diff.mean() - half), "high": float(diff.mean() + half)}
(REPO / "manuscript" / "results" / "exp_g_rlcp_posthoc2.json").write_text(json.dumps(report, indent=1))
print(report, flush=True)
