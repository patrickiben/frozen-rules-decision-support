"""G8 run, per harness/G4_SEED_PRECOMMIT_2026-11-02.md: RLCP with the probe at layer 20 and layer 23 of Laya's 28, instead of the last layer."""
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO)]

from proving_ground import laya_runner as L  # noqa: E402
from proving_ground import rlcp_train as R  # noqa: E402

OUT = REPO / "manuscript" / "results" / "g8_rlcp_layer20.json"
SEEDS = 5
LAYERS = (20, 23)
BaseRunner = R.Runner


def runner_at(layer):
    class LayerRunner(BaseRunner):
        def __init__(self, path, device):
            super().__init__(path, device)
            self.model.encoder._forward_hooks.clear()
            blocks = next(module for name, module in self.model.encoder.named_modules() if name.endswith("layers") and len(module) == 28)
            blocks[layer - 1].register_forward_hook(self._capture_layer)

        def _capture_layer(self, module, inputs, output):
            self.hidden = output[0] if isinstance(output, tuple) else output

    return LayerRunner


def interval(diff):
    half = 2.776 * diff.std(ddof=1) / np.sqrt(len(diff))
    return {"diff": float(diff.mean()), "low": float(diff.mean() - half), "high": float(diff.mean() + half), "values": [float(v) for v in diff]}


def main():
    base = L.CACHE / "laya_finetuned_B"
    report = {"note": "G8 run on the fine-tuned checkpoint. Same RLCP code as rlcp_train.train, with the capture hook moved.", "layers": {}}
    for layer in LAYERS:
        started = time.time()
        R.Runner = runner_at(layer)
        original = R.Runner(base, "mps")
        rows = {"original": [R.measure(original, R.TARGET, R.OTHER, seed) for seed in range(SEEDS)], "rlcp": []}
        print("layer", layer, "original", {k: round(v, 3) for k, v in rows["original"][0].items()}, flush=True)
        del original
        for seed in range(SEEDS):
            student, _ = R.train("rlcp", seed, base, R.TARGET, "mps")
            rows["rlcp"].append(R.measure(student, R.TARGET, R.OTHER, seed))
            print("layer", layer, "rlcp", seed, {k: round(v, 3) for k, v in rows["rlcp"][-1].items()}, round(time.time() - started), flush=True)
            del student
            torch.mps.empty_cache()
            report["layers"][str(layer)] = rows
            OUT.write_text(json.dumps(report, indent=1))
        keys = list(rows["original"][0])
        rows["rlcp_minus_original"] = {key: interval(np.array([a[key] - b[key] for a, b in zip(rows["rlcp"], rows["original"])])) for key in keys}
        OUT.write_text(json.dumps(report, indent=1))
        print("layer", layer, json.dumps({k: {a: round(b, 3) for a, b in v.items() if a != "values"} for k, v in rows["rlcp_minus_original"].items()}), flush=True)


if __name__ == "__main__":
    main()
