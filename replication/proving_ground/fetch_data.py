"""Fetch the datasets and Laya weights outside the repository, at pinned revisions."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen

CACHE = Path.home() / ".cache" / "macgyver-bot"
MACGYVER_URL = "https://github.com/allenai/macgyver.git"
PIQA_BASE = "https://yonatanbisk.com/piqa/data/"
PIQA_FILES = ("train.jsonl", "train-labels.lst", "valid.jsonl", "valid-labels.lst", "tests.jsonl")
LAYA_REPO = "convaiinnovations/laya"
LAYA_REVISION = "55cf4c4ebb4ebe31b2550e8bdf3bd21b99753851"


def fetch():
    data = CACHE / "data"
    data.mkdir(parents=True, exist_ok=True)
    repo = data / "macgyver"
    if not repo.exists():
        subprocess.run(["git", "clone", "--depth", "1", MACGYVER_URL, str(repo)], check=True)
    commit = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    piqa = data / "piqa"
    piqa.mkdir(exist_ok=True)
    hashes = {}
    for name in PIQA_FILES:
        path = piqa / name
        if not path.exists():
            with urlopen(PIQA_BASE + name, timeout=120) as response:
                path.write_bytes(response.read())
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    from huggingface_hub import snapshot_download
    weights = snapshot_download(LAYA_REPO, revision=LAYA_REVISION, cache_dir=str(CACHE / "hf" / "hub"),
                                ignore_patterns=["multilingual/*", "typed-decisions/*"])
    manifest = {"macgyver_commit": commit, "piqa_sha256": hashes, "laya_revision": LAYA_REVISION, "laya_path": weights}
    (CACHE / "data_manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    json.dump(fetch(), sys.stdout, indent=2)
