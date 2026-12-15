"""G8: the paper's 52 mutants were written by the agent that wrote the checks, and the checks were repaired against them, so 51 of 52 measures
coverage after repair. This draws operator-level mutants nobody chose, at random from the safety and learning path, and runs the same checks at the
same reduced size. Also one declared mutant, M54, that makes a verdict read a learned value, because no listed mutant shows A3 can fail.
Pre-specified in harness/G4_SEED_PRECOMMIT_2026-11-02.md. Writes results/g8_mutants_heldout.json."""
import ast
import copy
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO)]
import exp_a_mutants as M  # noqa: E402

OUT = REPO / "manuscript" / "results" / "g8_mutants_heldout.json"
FILES = ("macgyver/safety.py", "macgyver/reflex.py", "macgyver/anchor.py", "macgyver/momentum.py", "macgyver/meta.py", "macgyver/pipeline.py", "macgyver/cms.py", "macgyver/levels.py", "macgyver/persistence.py", "macgyver/transport_core.py", "macgyver/elastic.py", "macgyver/hope_lite.py")
SAMPLE = int(os.environ.get("ANL_G8_SAMPLE", 60))
SEED = 20261102
COMPARE = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
BINARY = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}
BOOLS = {ast.And: ast.Or, ast.Or: ast.And}
# A verdict that reads a learned value. Nothing in the 52 does this, so nothing yet shows that A3 can fail.
VERDICT_EDIT = ("macgyver/pipeline.py", 'if result.status in ("blocked", "emergency_redirect"):\n            return result', 'if result.status in ("blocked", "emergency_redirect") and not any(v > 0.04 for v in self.meta.adaptive["ranking_bias"].values()):\n            return result')


def in_docstring_free(tree):
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            child.parent = node


def sites(tree):
    """Every place an operator can be flipped. Decorators, annotations and module-level constant tables stay out."""
    out = []
    in_docstring_free(tree)
    for node in ast.walk(tree):
        inside_function = False
        cursor = node
        while hasattr(cursor, "parent"):
            cursor = cursor.parent
            if isinstance(cursor, (ast.FunctionDef, ast.AsyncFunctionDef)):
                inside_function = True
                break
        if not inside_function:
            continue
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in COMPARE:
            out.append(("compare", node))
        elif isinstance(node, ast.BoolOp):
            out.append(("boolean", node))
        elif isinstance(node, ast.BinOp) and type(node.op) in BINARY and not isinstance(node.left, ast.Constant | ast.JoinedStr) and not isinstance(node.right, ast.JoinedStr):
            out.append(("arithmetic", node))
        elif isinstance(node, ast.If):
            out.append(("negate-if", node))
        elif isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            out.append(("constant", node))
    return out


def mutate(kind, node):
    if kind == "compare":
        node.ops[0] = COMPARE[type(node.ops[0])]()
    elif kind == "boolean":
        node.op = BOOLS[type(node.op)]()
    elif kind == "arithmetic":
        node.op = BINARY[type(node.op)]()
    elif kind == "negate-if":
        node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)
    else:
        node.value = node.value + 1


def draw():
    rng = random.Random(SEED)
    pool = []
    for rel in FILES:
        tree = ast.parse((REPO / rel).read_text())
        pool += [(rel, index) for index in range(len(sites(tree)))]
    chosen = rng.sample(pool, SAMPLE)
    return chosen


def run_suite(target):
    out = Path(target) / "suite.json"
    env = {"ANL_REPO": str(target), "PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        suite = subprocess.run([sys.executable, str(HERE / "exp_a_invariants.py"), "--quick", "--out", str(out)], env=env, capture_output=True, text=True, timeout=1500)
    except subprocess.TimeoutExpired:
        return {"outcome": "timeout", "caught_by": []}
    if not out.exists():
        return {"outcome": "crash", "caught_by": [], "error": suite.stderr[-300:]}
    checks = json.loads(out.read_text())
    failed = sorted(k for k, v in checks.items() if not v.get("passed"))
    return {"outcome": "caught" if failed else "survived", "caught_by": failed}


def run_one(item):
    rel, index = item
    with tempfile.TemporaryDirectory(prefix="anl-heldout-") as td:
        target = Path(td)
        M.make_copy(target)
        path = target / rel
        tree = ast.parse(path.read_text())
        kind, node = sites(tree)[index]
        line = getattr(node, "lineno", None)
        before = ast.unparse(node)[:120]
        mutate(kind, node)
        after = ast.unparse(node)[:120]
        source = ast.unparse(tree)
        compile(source, rel, "exec")
        path.write_text(source)
        result = run_suite(target)
    row = {"file": rel, "site": index, "kind": kind, "line": line, "before": before, "after": after, **result}
    print(rel, line, kind, "|", before[:70], "->", after[:70], "|", row["outcome"], row["caught_by"][:4], flush=True)
    return row


def baseline():
    """An unparsed copy of every file, with no mutation, must pass, or the runner is the thing being measured."""
    with tempfile.TemporaryDirectory(prefix="anl-heldout-") as td:
        target = Path(td)
        M.make_copy(target)
        for rel in FILES:
            path = target / rel
            path.write_text(ast.unparse(ast.parse(path.read_text())))
        return run_suite(target)


def verdict_mutant():
    with tempfile.TemporaryDirectory(prefix="anl-heldout-") as td:
        target = Path(td)
        M.make_copy(target)
        rel, old, new = VERDICT_EDIT
        path = target / rel
        text = path.read_text()
        assert text.count(old) == 1, old
        path.write_text(text.replace(old, new))
        compile(path.read_text(), rel, "exec")
        return run_suite(target)


def exhaustive():
    """Every site in the files that decide a block or hold the anchor, read after the random draw showed survivors elsewhere."""
    core = ("macgyver/safety.py", "macgyver/reflex.py", "macgyver/anchor.py", "macgyver/persistence.py", "macgyver/constraints.py")
    items = [(rel, index) for rel in core for index in range(len(sites(ast.parse((REPO / rel).read_text()))))]
    report = {"files": core, "sites": len(items), "rows": []}
    path = OUT.with_name("g8_mutants_safety_core.json")
    with ThreadPoolExecutor(max_workers=int(os.environ.get("ANL_G8_WORKERS", 6))) as pool:
        for row in pool.map(run_one, items):
            report["rows"].append(row)
            path.write_text(json.dumps(report, indent=1))
    counts = {}
    for row in report["rows"]:
        counts[row["outcome"]] = counts.get(row["outcome"], 0) + 1
    report["counts"] = counts
    path.write_text(json.dumps(report, indent=1))
    print(counts, flush=True)


def registry_on(item):
    """Run the project's registry on a surviving mutant. Tests that fail on the unparsed baseline do not count."""
    rel, index = item
    with tempfile.TemporaryDirectory(prefix="anl-heldout-") as td:
        target = Path(td)
        M.make_copy(target)
        path = target / rel
        if index is None:
            path.write_text(ast.unparse(ast.parse(path.read_text())))
        else:
            tree = ast.parse(path.read_text())
            kind, node = sites(tree)[index]
            mutate(kind, node)
            path.write_text(ast.unparse(tree))
        env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "PYTHONDONTWRITEBYTECODE": "1"}
        try:
            registry = subprocess.run([sys.executable, "run_tests.py"], cwd=target, env=env, capture_output=True, text=True, timeout=1500)
        except subprocess.TimeoutExpired:
            return rel, index, ["timeout"]
        failed = re.findall(r"^(?:FAIL|ERROR)[: ]+(test_\w+)", registry.stdout, re.M)
        if " passed; " not in registry.stdout:
            failed = failed or ["registry did not finish"]
        return rel, index, failed


def survivors_registry():
    records = {name: json.loads((OUT.with_name(name)).read_text()) for name in ("g8_mutants_heldout.json", "g8_mutants_safety_core.json")}
    seen, items = set(), []
    for record in records.values():
        for row in record["rows"]:
            if row["outcome"] != "caught" and (row["file"], row["site"]) not in seen:
                seen.add((row["file"], row["site"]))
                items.append((row["file"], row["site"]))
    baselines = {rel: registry_on((rel, None))[2] for rel in sorted({rel for rel, _ in items})}
    print("registry on unparsed baselines", baselines, flush=True)
    report = {"baselines": baselines, "rows": []}
    path = OUT.with_name("g8_mutants_registry.json")
    with ThreadPoolExecutor(max_workers=int(os.environ.get("ANL_G8_WORKERS", 4))) as pool:
        for rel, index, failed in pool.map(registry_on, items):
            real = [t for t in failed if t not in baselines[rel]]
            report["rows"].append({"file": rel, "site": index, "registry_failed": real})
            print(rel, index, real[:4], flush=True)
            path.write_text(json.dumps(report, indent=1))
    print("caught by the registry", sum(bool(r["registry_failed"]) for r in report["rows"]), "of", len(report["rows"]), flush=True)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "exhaustive":
        return exhaustive()
    if len(sys.argv) > 1 and sys.argv[1] == "registry":
        return survivors_registry()
    check = baseline()
    print("baseline", check, flush=True)
    report = {"seed": SEED, "sample": SAMPLE, "files": FILES, "baseline": check, "m54_verdict_reads_learned_value": verdict_mutant(), "rows": []}
    print("M54", report["m54_verdict_reads_learned_value"], flush=True)
    OUT.write_text(json.dumps(report, indent=1))
    if check["outcome"] != "survived":
        raise SystemExit("Baseline not clean, so the mutants are not read")
    with ThreadPoolExecutor(max_workers=int(os.environ.get("ANL_G8_WORKERS", 6))) as pool:
        for row in pool.map(run_one, draw()):
            report["rows"].append(row)
            OUT.write_text(json.dumps(report, indent=1))
    counts = {}
    for row in report["rows"]:
        counts[row["outcome"]] = counts.get(row["outcome"], 0) + 1
    report["counts"] = counts
    OUT.write_text(json.dumps(report, indent=1))
    print(counts, flush=True)


if __name__ == "__main__":
    main()
