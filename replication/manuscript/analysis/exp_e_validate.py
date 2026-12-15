"""Experiment E, criteria H1 and H10: validation loss of the meta-trained models on generator seeds no training step used."""
import json
import sys
from pathlib import Path

import numpy as np
import torch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
RESULTS = REPO / "manuscript" / "results"
CACHE = Path.home() / ".cache" / "macgyver-bot" / "hope"

from macgyver.hope_block import HopeBlock  # noqa: E402
from proving_ground.hope_train import MetaGRU, validate  # noqa: E402

SEEDS = 16


def load(tag, kind):
    saved = torch.load(CACHE / f"{tag}.pt", map_location="cpu", weights_only=True)
    model = (HopeBlock if kind == "hope" else MetaGRU)(**saved["config"])
    model.load_state_dict(saved["weights"])
    return model


def paired(a, b, seed=2026):
    diff = np.asarray(a) - np.asarray(b)
    rng = np.random.default_rng(seed)
    means = diff[rng.integers(0, len(diff), (20000, len(diff)))].mean(axis=1)
    return {"diff": float(diff.mean()), "low": float(np.percentile(means, 2.5)), "high": float(np.percentile(means, 97.5)), "seeds": len(diff)}


torch.set_num_threads(4)
rows = {}
for tag, kind in (("hope_adam", "hope"), ("hope_m3", "hope"), ("gru_adam", "gru")):
    model = load(tag, kind)
    loss, baseline, regret = validate(model, seeds=SEEDS)
    rows[tag] = {"loss": loss.tolist(), "baseline": baseline.tolist(), "regret": regret.tolist(), "parameters": sum(p.numel() for p in model.parameters())}
    print(tag, round(float(loss.mean()), 4), round(float(baseline.mean()), 4), round(float(regret.mean()), 4), flush=True)
report = {"rows": rows,
          "H1": paired(rows["hope_adam"]["loss"], rows["hope_adam"]["baseline"]), "H1_m3": paired(rows["hope_m3"]["loss"], rows["hope_m3"]["baseline"]), "gru_vs_none": paired(rows["gru_adam"]["loss"], rows["gru_adam"]["baseline"]),
          "H10": paired(rows["hope_m3"]["loss"], rows["hope_adam"]["loss"]), "block_minus_gru": paired(rows["hope_adam"]["loss"], rows["gru_adam"]["loss"]), "block_minus_gru_regret": paired(rows["hope_adam"]["regret"], rows["gru_adam"]["regret"])}
(RESULTS / "exp_e_validation.json").write_text(json.dumps(report, indent=1))
print({k: v for k, v in report.items() if k != "rows"}, flush=True)
