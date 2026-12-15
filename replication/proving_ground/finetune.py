"""Fine-tune Laya on train rows only; dev picks the configuration."""
import json
import sys
import time
from pathlib import Path

from proving_ground import laya_runner as L

CONFIGS = {
    "A": {"epochs": 2, "micro_batch": 8, "grad_accum": 4, "piqa_limit": 4000, "loss": "rlcd", "shuffle_options": ["choice"]},
    "B": {"epochs": 2, "micro_batch": 8, "grad_accum": 4, "piqa_limit": 4000, "loss": "soft-ce", "shuffle_options": ["choice"]},
}


def run(name):
    from laya.train import TrainConfig, finetune
    conf = dict(CONFIGS[name])
    data = L.CACHE / f"train_{name}.jsonl"
    n = L.write_training_jsonl(data, conf.pop("piqa_limit"))
    conf["shuffle_options"] = tuple(conf["shuffle_options"])
    out = L.CACHE / f"laya_finetuned_{name}"
    start = time.time()
    summary = finetune(str(data), L.BASE, str(out), TrainConfig(seed=20261101, log_every=200, **conf), device="mps")
    summary = {k: v for k, v in summary.items() if isinstance(v, (int, float, str, bool, type(None)))}
    summary.update(training_rows=n, seconds=time.time() - start)
    (L.CACHE / f"finetune_{name}.json").write_text(json.dumps(summary, indent=1))
    print("DONE", name, json.dumps(summary)[:600], flush=True)


if __name__ == "__main__":
    run(sys.argv[1])
