"""Record what the experiments ran against: source hash, pre-commitment hash, versions and the uncommitted patch."""
import hashlib
import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy
import scipy
import sklearn

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "manuscript" / "results"
PRECOMMIT = REPO / "manuscript" / "harness" / "G0_PRECOMMIT_2026-11-02.md"
PRECOMMIT_D = REPO / "manuscript" / "harness" / "G0_PRECOMMIT_D_2026-11-02.md"
LATER_PRECOMMITS = {key: REPO / "manuscript" / "harness" / f"G0_PRECOMMIT_{key.upper()}_2026-11-02.md" for key in ("e", "f", "g", "h")}


def tree_hash(paths):
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.relative_to(REPO)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True).stdout


source = list((REPO / "macgyver").rglob("*.py")) + list((REPO / "config").glob("*")) + [REPO / "knowledge" / "safety_rules.json", REPO / "scripts" / "admission_harness.py", REPO / "proving_ground" / "metrics.py", REPO / "proving_ground" / "part3.py", REPO / "proving_ground" / "hope_train.py", REPO / "proving_ground" / "rlcp_train.py"]
source = [p for p in source if p.name != "grading_thresholds.json"]  # Held back with the dropped study. No experiment reads it.
RESULTS.mkdir(parents=True, exist_ok=True)
manifest = {"written_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "git_head": git("rev-parse", "HEAD").strip(),
            "implementation_tree_sha256": tree_hash([p for p in source if p.is_file()]), "precommit_sha256": hashlib.sha256(PRECOMMIT.read_bytes()).hexdigest(), "precommit_d_sha256": hashlib.sha256(PRECOMMIT_D.read_bytes()).hexdigest(),
            **{f"precommit_{key}_sha256": hashlib.sha256(path.read_bytes()).hexdigest() for key, path in LATER_PRECOMMITS.items()},
            "python": platform.python_version(), "numpy": numpy.__version__, "scipy": scipy.__version__, "scikit_learn": sklearn.__version__, "machine": platform.machine()}
(RESULTS / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
patch = git("diff", "--", "macgyver/meta.py", "macgyver/decision.py", "macgyver/pipeline.py", "macgyver/matcher.py", "macgyver/schemas.py", "macgyver/active_inference.py", "macgyver/solvers/engine.py", "macgyver/solver_ui.py", "macgyver/solvers/hope.py", "config/features.yaml")
new_files = "".join(f"\n--- new file: {name}\n" + (REPO / name).read_text() for name in ("macgyver/hope_lite.py", "macgyver/elastic.py", "macgyver/hope_block.py", "macgyver/efe.py", "macgyver/transport_core.py", "macgyver/levels.py", "proving_ground/hope_train.py", "proving_ground/rlcp_train.py",
                                                                                                "config/hope_lite.json", "config/elastic.json", "config/hope_block.json", "config/levels.json"))
(RESULTS / "implementation_patch.diff").write_text(patch + new_files)
print(json.dumps(manifest, indent=1))
