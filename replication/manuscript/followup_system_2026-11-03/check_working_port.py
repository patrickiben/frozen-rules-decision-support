"""Scoped functional parity of the port, not whole-runtime identity."""
import ast
import hashlib
import json
from pathlib import Path
import re
import zipfile

STUDY = Path(__file__).resolve().parent
ROOT = STUDY.parents[1]
FROZEN = STUDY / "source_snapshot/runtime"
MODULES = ("pipeline", "matcher", "transport_core", "meta", "decision", "feedback", "hope_lite")
ERROR_SUFFIXES = (
    "dimensions must be integers", "retention and rate are out of range", "state must be an object",
    "parameters must be lists", "parameter sizes do not match", "row sizes do not match",
    "parameter is nonfinite or out of range", "update count is invalid",
)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class FunctionalTree(ast.NodeTransformer):
    def __init__(self):
        self.stripped_docstrings = 0
        self.normalized_error_prose = []

    def generic_visit(self, node):
        node = super().generic_visit(node)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
                self.stripped_docstrings += 1
                node.body = node.body[1:]
        return node

    def visit_Raise(self, node):
        node = self.generic_visit(node)
        exception = node.exc
        if isinstance(exception, ast.Call) and isinstance(exception.func, ast.Name) and exception.func.id == "ValueError" and exception.args:
            message = exception.args[0]
            if isinstance(message, ast.Constant) and isinstance(message.value, str):
                for suffix in ERROR_SUFFIXES:
                    if message.value == "Residual memory " + suffix:
                        self.normalized_error_prose.append({"line": node.lineno, "before": message.value, "canonical": "HOPE-lite " + suffix})
                        message.value = "HOPE-lite " + suffix
                        break
        return node


def functional(path):
    transformer = FunctionalTree()
    tree = transformer.visit(ast.parse(path.read_text()))
    representation = ast.dump(tree, annotate_fields=True, include_attributes=False)
    return representation, {"sha256": sha(path), "functional_ast_sha256": hashlib.sha256(representation.encode()).hexdigest(),
                            "stripped_docstrings": transformer.stripped_docstrings, "normalized_error_prose": transformer.normalized_error_prose}


def flags(path):
    text = path.read_text().split("features:\n", 1)[1].split("\ntier_defaults:", 1)[0]
    return {name: value == "true" for name, value in re.findall(r"^  ([a-z0-9_]+): (true|false)$", text, flags=re.M)}


def main():
    modules = {}
    for name in MODULES:
        current, current_receipt = functional(ROOT / "macgyver" / (name + ".py"))
        frozen, frozen_receipt = functional(FROZEN / "macgyver" / (name + ".py"))
        equal = current == frozen
        if not equal:
            raise AssertionError("Unexplained functional AST difference: " + name)
        modules[name] = {"functional_ast_equal": equal, "working": current_receipt, "frozen_J": frozen_receipt}
    normalized = sum(len(item["working"]["normalized_error_prose"]) for item in modules.values())
    assert normalized == 8
    assert all(not row["working"]["normalized_error_prose"] for name, row in modules.items() if name != "hope_lite")
    current_config = json.loads((ROOT / "config/hope_lite.json").read_text())
    frozen_config = json.loads((FROZEN / "config/hope_lite.json").read_text())
    selection = json.loads((STUDY / "SELECTION_FREEZE.json").read_text())
    selected_override = selection["arms"]["full"]["memory_settings"]
    assert current_config == {**frozen_config, **selected_override}
    current_flags, frozen_flags = flags(ROOT / "config/features.yaml"), flags(FROZEN / "config/features.yaml")
    assert current_flags and current_flags == frozen_flags and not any(current_flags.values())
    forbidden_parts = {"manuscript", "source_snapshot", "reproduction", "full_system_2026-11-03", "followup_system_2026-11-03"}
    forbidden_names = {"SELECTION_FREEZE.json", "PROTOCOL.md", "RESULTS.json", "MECHANICS.json", "WORKING_TREE_BEFORE.json"}
    disallowed = lambda name: bool(set(Path(name).parts) & forbidden_parts) or Path(name).name in forbidden_names
    dist_paths = [path.relative_to(ROOT / "dist").as_posix() for path in (ROOT / "dist").rglob("*") if path.is_file()]
    assert not any(disallowed(name) for name in dist_paths)
    with zipfile.ZipFile(ROOT / "dist/macgyver-source.zip") as archive:
        zip_names = archive.namelist()
        assert not any(disallowed(name) for name in zip_names)
        for name in MODULES:
            relative = "macgyver/" + name + ".py"
            assert archive.read("macgyver-bot/" + relative) == (ROOT / relative).read_bytes()
        assert archive.read("macgyver-bot/config/hope_lite.json") == (ROOT / "config/hope_lite.json").read_bytes()
    receipt = {
        "status": "PASS", "scope": "Seven edited Python modules plus one selected factory configuration; not whole-repository or whole-runtime equivalence.",
        "method": "AST comparison ignores comments/docstrings only; eight explicitly enumerated ValueError messages normalize the residual-memory name. No algorithm, identifier, data key, threshold or other constant is normalized.",
        "modules": modules, "normalized_error_messages": normalized,
        "selected_configuration": {"selected_full": selection["selected_full"], "working": current_config,
                                   "frozen_default": frozen_config, "explicit_runner_override": selected_override,
                                   "working_equals_effective_selected_frozen_configuration": True},
        "optional_default_flags": current_flags, "all_optional_flags_off": True,
        "anchor_outside_parity_scope": {"explanation": "The working anchor differs from historical J inputs as it did before these ports. This check does not assert whole-runtime identity or transfer the J result to every current path.",
                                         "files": {relative: {"working_sha256": sha(ROOT / relative), "frozen_J_sha256": sha(FROZEN / relative),
                                                               "bytes_equal": (ROOT / relative).read_bytes() == (FROZEN / relative).read_bytes()}
                                                   for relative in ("config/anchor.json", "macgyver/anchor.py")}},
        "private_package": {"dist_files_inspected": len(dist_paths), "source_archive_members_inspected": len(zip_names),
                            "manuscript_or_study_artifact_members": [], "edited_sources_match_archive": True,
                            "archive_sha256": sha(ROOT / "dist/macgyver-source.zip"), "published": False},
        "script_sha256": sha(__file__),
    }
    (STUDY / "WORKING_PORT_PARITY.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "scope", "normalized_error_messages", "all_optional_flags_off", "private_package")}, indent=2))


if __name__ == "__main__":
    main()
