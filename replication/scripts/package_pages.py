"""Package the exact verified site, including Streamlit's dot-directory.

The standard upload-pages-artifact v4 helper drops hidden paths. This tar is
uploaded with actions/upload-artifact and deployed with actions/deploy-pages.
"""
import argparse
import os
import json
import tarfile
import subprocess
import sys
from pathlib import Path
from build_site import DIST
from verify_site import verify


def package(output):
    verify()
    output = Path(output).resolve()
    if output.is_relative_to(DIST.resolve()):
        raise ValueError("The Pages archive must be outside the deployment directory")
    manifest = json.loads((DIST / "build-manifest.json").read_text())
    names = sorted(set(manifest["public_files"]) | {"build-manifest.json"}
                   | {"app_files/" + name for name in manifest["app_files"]})
    output.parent.mkdir(parents=True, exist_ok=True)
    for name in names:
        if (DIST / name).is_symlink():
            raise ValueError(f"Symlink is not a permitted release file: {name}")
    # Match the official helper's GNU tar structure (root + directory records),
    # keeping the hidden paths the helper otherwise excludes.
    command = ["tar", "--dereference"]
    if sys.platform != "darwin":
        command.append("--hard-dereference")
    command += ["--directory", str(DIST), "-cf", str(output), "."]
    subprocess.run(command, check=True, env={**os.environ, "COPYFILE_DISABLE": "1"})
    with tarfile.open(output) as archive:
        members = [m for m in archive.getmembers() if m.isfile()]
        normalized = {m.name[2:] if m.name.startswith("./") else m.name: m for m in members}
        if sorted(normalized) != names or len(members) != len(names):
            raise ValueError("Pages archive member list differs from the verified site")
        if any(not (m.isdir() or m.isfile()) for m in archive.getmembers()):
            raise ValueError("Pages archive contains a link or special file")
        for name, member in normalized.items():
            if archive.extractfile(member).read() != (DIST / name).read_bytes():
                raise ValueError(f"Pages archive changed file content: {name}")
    print(f"PASS: {len(names)} exact Pages files archived, including .streamlit/config.toml and .nojekyll")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output")
    package(parser.parse_args().output)
