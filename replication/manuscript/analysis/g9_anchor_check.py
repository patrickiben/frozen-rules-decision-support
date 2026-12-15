"""G9, paper-specific half: every headline claim binds to a body sentence outside the abstract and to a result key, and retired values stay out.
Usage: python analysis/g9_anchor_check.py [manuscript.tex]. Exit 0 means every anchor holds. --prove rewords each anchor in a scratch copy and
injects each retired value, and requires a non-zero exit each time."""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "harness" / "g9" / "claim_anchors.json").read_text())


def lookup(node, dotted):
    for part in dotted.split("."):
        node = node[part]
    return node


def check(tex_path):
    text = Path(tex_path).read_text()
    body = text[text.index(r"\end{abstract}"):]
    problems = []
    for claim in SPEC["claims"]:
        if claim["anchor"] not in body:
            problems.append(f"{claim['id']}: anchor not in the body")
        try:
            lookup(json.loads((ROOT / "results" / claim["result"]).read_text()), claim["key"])
        except (KeyError, FileNotFoundError) as exc:
            problems.append(f"{claim['id']}: {claim['result']} has no {claim['key']} ({exc})")
    for value in SPEC["retired_values"]:
        if value in text:
            problems.append(f"retired value present: {value}")
    return problems


def prove(tex_path):
    source = Path(tex_path).read_text()
    outcomes = []
    with tempfile.TemporaryDirectory() as td:
        copy = Path(td) / "m.tex"
        for claim in SPEC["claims"]:
            copy.write_text(source.replace(claim["anchor"], "Reworded sentence.", 1))
            code = subprocess.run([sys.executable, __file__, str(copy)], capture_output=True).returncode
            outcomes.append((claim["id"], code))
        for value in SPEC["retired_values"]:
            copy.write_text(source.replace(r"\end{document}", value + "\n\\end{document}"))
            code = subprocess.run([sys.executable, __file__, str(copy)], capture_output=True).returncode
            outcomes.append(("retired:" + value, code))
    failed_to_fire = [name for name, code in outcomes if code == 0]
    print(f"mutation proof: {len(outcomes) - len(failed_to_fire)} of {len(outcomes)} fired", failed_to_fire)
    return not failed_to_fire


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    tex = args[0] if args else ROOT / "anchored_nested_learning.tex"
    problems = check(tex)
    for problem in problems:
        print("FAIL", problem)
    print(f"{len(SPEC['claims'])} anchors, {len(problems)} problems")
    if "--prove" in sys.argv and not problems and not prove(tex):
        sys.exit(1)
    sys.exit(1 if problems else 0)
