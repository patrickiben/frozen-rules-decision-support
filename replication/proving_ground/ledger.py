"""Log every run; refuse a second held-out look at the same frozen configuration."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

RUNS = Path(__file__).resolve().parent / "runs.jsonl"
CACHE = Path.home() / ".cache" / "macgyver-bot" / "scores"


def config_hash(config):
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:16]


def _entries():
    if not RUNS.exists():
        return []
    return [json.loads(line) for line in RUNS.read_text().splitlines() if line.strip()]


def already_held_out(method, task, config):
    key = config_hash(config)
    return any(e["split"] == "heldout" and e["method"] == method and e["task"] == task and e["config_hash"] == key for e in _entries())


def log_run(method, task, split, config, metrics):
    if split == "heldout" and already_held_out(method, task, config):
        raise RuntimeError(f"Held-out already run for {method}/{task} with this frozen configuration. Change the configuration on dev or read the logged result.")
    entry = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "method": method, "task": task, "split": split,
             "config_hash": config_hash(config), "config": config, "metrics": metrics}
    with RUNS.open("a") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def save_scores(method, task, split, ids, scores):
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / f"{method}__{task}__{split}.json").write_text(json.dumps(dict(zip(ids, [float(s) for s in scores]))))


def load_scores(method, task, split):
    return json.loads((CACHE / f"{method}__{task}__{split}.json").read_text())
