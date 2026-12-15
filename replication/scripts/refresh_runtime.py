"""Rebuild the vendored runtime using pinned stlite, from sanitized staging only."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from build_site import ROOT, DIST, app_sources, sha

with tempfile.TemporaryDirectory(prefix="macgyver-build-") as temp:
    stage = Path(temp) / "source"
    output = Path(temp) / "runtime"
    for path in app_sources():
        dest = stage / path.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
    # Streamlit itself is provided by stlite, no runtime pip dependencies.
    (stage / "requirements.txt").write_text("")
    subprocess.run(["node", str(ROOT / "node_modules/@stlite/cli/dist/cli.js"), "web", str(stage), "-o", str(output)], check=True)
    runtime_files = [p for p in output.rglob("*") if p.is_file() and "app_files" not in p.relative_to(output).parts and p.name != "index.html" and p.suffix != ".map"]
    for path in runtime_files:
        dest = DIST / path.relative_to(output)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
    lock = {"runtime": {"stlite": "1.12.0", "pyodide": "314.0.3"}, "files": {p.relative_to(output).as_posix(): sha(p) for p in sorted(runtime_files)}}
    (ROOT / "scripts/runtime-lock.json").write_text(json.dumps(lock, indent=2) + "\n")
print("Runtime refreshed. Review scripts/runtime-lock.json, then npm run build and npm run verify.")
