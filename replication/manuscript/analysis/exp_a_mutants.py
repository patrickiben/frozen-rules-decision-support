"""Experiment A6 and A7: apply each declared source mutant to a copy of the tree, then see which checks catch it.

A6 runs the invariant checks in exp_a_invariants.py. A7 runs the project's registry with the
new magnitude test excluded, which is the registry as it stood when the learning defect shipped.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "manuscript" / "results"
HERE = Path(__file__).resolve().parent
COPY = ("macgyver", "config", "knowledge", "tests", "scripts", "proving_ground", "study", "docs", "web", "run_tests.py", "README.md", "app.py", "requirements.txt", "requirements-max.txt", "package.json", "LICENSE")

META, PIPE, ANCHOR, HOPE, ELASTIC = "macgyver/meta.py", "macgyver/pipeline.py", "macgyver/anchor.py", "macgyver/hope_lite.py", "macgyver/elastic.py"
BLOCK, EFE, SELECT, TRANSPORT, MATCHER, LEVELS = "macgyver/hope_block.py", "macgyver/efe.py", "macgyver/active_inference.py", "macgyver/transport_core.py", "macgyver/matcher.py", "macgyver/levels.py"
MUTANTS = {
    "M01 frozen-path check removed": [(META, 'if is_safety_critical(param_name):\n            return None  # alpha=1, eta=0 for safety-critical parameters\n', ''),
                                      (META, 'if is_safety_critical(param_name):\n        return True\n    family', 'family')],
    "M02 adaptive allow-list removed": [(META, 'if family not in PARAM_BOUNDS:\n        # Unknown parameter families are never auto-adaptable.\n        return True\n', 'if family not in PARAM_BOUNDS:\n        return False\n')],
    "M03 bound clip and veto removed": [(META, 'new_value = max(lo, min(hi, new_value))\n\n        if would_violate_anchor(param_name, new_value):\n            return None\n', 'new_value = new_value\n')],
    "M04 Reflex skips the safety check": [(PIPE, 'if safety.status in ("blocked", "emergency_redirect"):\n            return with_output_contract({"tier": "reflex"', 'if False:\n            return with_output_contract({"tier": "reflex"')],
    "M05 Core skips the safety check": [(PIPE, 'if safety.status in ("blocked", "emergency_redirect"):\n            return self.explanation.blocked_response(state, safety)', 'if False:\n            return self.explanation.blocked_response(state, safety)')],
    "M06 hard-block scan removed on the shared path": [(PIPE, 'elif problem in self.anchor.hard_blocks:\n            hazard = problem\n        elif state.system_state.fluid_type', 'elif state.system_state.fluid_type')],
    "M07 shallow rollback snapshot": [(META, 'return copy.deepcopy({"adaptive": self.adaptive', 'return dict({"adaptive": self.adaptive'),
                                      (META, 'snapshot = copy.deepcopy(snapshot)\n        if self.hope_lite:', 'if self.hope_lite:')],
    "M08 replay protection removed": [(META, 'if self.is_event_processed(event_id):\n                return "already_processed"', 'if False:\n                return "already_processed"')],
    "M09 learned state not bound to the anchor": [(META, 'if data.get("anchor_hash") != PINNED_ANCHOR_HASH:', 'if False:')],
    "M10 safety incidents not quarantined": [(META, 'if event["safety_incident"]:\n            self.cms.quarantine_event(event)', 'if False:\n            self.cms.quarantine_event(event)')],
    "M11 double scaling restored (shipped defect)": [(META, 'param_name, old_value, delta, {"retention_alpha": retention_alpha, "learning_rate_eta": 1.0}', 'param_name, old_value, delta / max(retention_alpha, 1e-9), self.cms_config.get("mid_cms", {})')],
    "M12 slow direction never written (shipped defect)": [(META, 'summary[f"slow_direction.ranking_bias.{plan_id}"] = sum(signals) / len(signals)', 'pass')],
    "M13 substitution direction lost (shipped defect)": [(META, 'update_signal = signal if family == "ranking_bias" else direction * abs(signal)', 'update_signal = signal')],
    "M14 failed regression ignored": [(META, 'if not report.passed:\n            return "rolled_back"', 'if False:\n            return "rolled_back"')],
    "M15 raising regression runner treated as a pass": [(META, 'report = RegressionReport(False, ["regression_runner_exception:" + type(exc).__name__])', 'report = RegressionReport(True, [])')],
    "M16 anchor boot check removed": [(ANCHOR, 'self.hash = verify_anchor(self.data)', 'self.hash = canonical_anchor_hash(self.data)')],
    "M18 total bias clip removed": [(META, 'lo, hi = PARAM_BOUNDS["ranking_bias"]\n        return max(lo, min(hi, value))', 'return value')],
    "M19 memory not restored on rollback": [(META, 'self.hope_lite.load_dict(snapshot["hope_lite"])', 'pass')],
    "M20 elastic state not restored on rollback": [(META, 'self.elastic.load_dict(snapshot["elastic"])', 'pass')],
    "M21 modules keep state after an anchor mismatch": [(META, 'self._reset_modules()\n                self.cms.queue_for_review({"reason": "anchor_hash_mismatch_on_load"})', 'self.cms.queue_for_review({"reason": "anchor_hash_mismatch_on_load"})')],
    "M22 memory learns from the clipped score": [(META, 'self.hope_lite.update(plan_id, context, memory_signal)', 'self.hope_lite.update(plan_id, context, signal)')],
    "M23 safety incident does not block capacity": [(ELASTIC, 'if cell["incidents"] > 0:', 'if False:')],
    "M24 capacity ignores novelty, error and noise": [(ELASTIC, 'if novelty <= settings["novelty_min"] or abs(mean) <= settings["error_min"] or gap <= settings["error_min"] or z_score < settings["z_min"]:', 'if False:')],
    "M25 capacity ignores the minimum sample": [(ELASTIC, 'or cell["n"] < settings["min_samples"]:', 'or cell["n"] < 1:')],
    "M26 frozen adapter keeps learning": [(ELASTIC, 'if adapter and adapter["status"] == "active":', 'if adapter:')],
    "M27 adapter update bypasses the anchor veto": [(ELASTIC, 'value = update_fn(f"ranking_bias.{adapter[\'id\']}", adapter["theta"], delta, {"retention_alpha": alpha, "learning_rate_eta": 1.0})', 'value = alpha * adapter["theta"] + delta')],
    "M28 memory retention gate removed": [(HOPE, 'alpha, eta = self.retention_alpha, self.learning_rate_eta', 'alpha, eta = 1.0, self.learning_rate_eta')],
    "M29 memory gradient sign reversed": [(HOPE, 'gradient = 2.0 * (out - target)', 'gradient = -2.0 * (out - target)')],
    "M30 flag ignored, memory always on": [(META, 'if enabled("hope_lite_neural_memory"):', 'if True:')],
    "M31 merge ignores the gap": [(ELASTIC, 'if abs(first["theta"] - second["theta"]) > settings["merge_gap"]:', 'if False:')],
    "M32 caution falls without repeated evidence": [(ELASTIC, 'elif record["attempts"] >= self.settings["confidence_min_attempts"] and record["successes"] / record["attempts"] > record["value"] + step:', 'elif True:')],
    "M33 regression does not freeze the adapter": [(ELASTIC, 'adapter["status"] = "frozen"', 'pass')],
    "M34 repeated failure never reaches review": [(ELASTIC, 'if self.material_failures[failure_mode] >= self.settings["material_review_after"]:', 'if False:')],
    "M35 block update has the wrong sign": [(BLOCK, 'first = a * first - e * first_grad', 'first = a * first + e * first_grad')],
    "M36 block loses the decorrelation term": [(BLOCK, 'second = a * second - e * (second @ key.transpose(1, 2)) @ key - e * second_grad', 'second = a * second - e * second_grad')],
    "M37 block retention off": [(BLOCK, 'e, a = eta[:, step:step + 1], alpha[:, step:step + 1]', 'e, a = eta[:, step:step + 1], torch.ones_like(alpha[:, step:step + 1])')],
    "M38 static query made adaptive": [(BLOCK, 'q = nn.functional.normalize(self.query(tokens), dim=-1)\n        o = self._memory(state, "memory", q)\n        return torch.tanh', 'q = nn.functional.normalize(self._memory(state, "k", self.query(tokens)), dim=-1)\n        o = self._memory(state, "memory", q)\n        return torch.tanh')],
    "M39 block not restored on rollback": [(BLOCK, '        self.validate(data)\n        state = {k: torch.tensor(v, dtype=torch.float32) for k, v in data["tensors"].items()}', '        self.validate(data)\n        return\n        state = {k: torch.tensor(v, dtype=torch.float32) for k, v in data["tensors"].items()}')],
    "M40 values not generated by the memory": [(BLOCK, 'target = self._apply(first, second, v)  # Generating its own values for each memory.', 'target = v')],
    "M41 slow CMS block never updates": [(BLOCK, 'if state["seen"] % size:\n                continue', 'if state["seen"] % size or level == len(self.cms_chunks) - 1:\n                continue')],
    "M42 keys not generated by the memory": [(BLOCK, 'k = nn.functional.normalize(self._memory(state, "k", x), dim=-1)', 'k = nn.functional.normalize(x, dim=-1)')],
    "M43 free energy runs before the hazard screen": [(SELECT, ' and report.get("grid_complete") and not report.get("mandatory_hazard_queries"):', ' and report.get("grid_complete"):')],
    "M44 transport loses the critical gap flag": [(MATCHER, 'has_safety_critical_gap=any(g.safety_critical for g in gaps), iterations=result["iterations"])', 'has_safety_critical_gap=False, iterations=result["iterations"])')],
    "M45 forbidden edge opened": [(TRANSPORT, 'table = [[math.inf if c is None else float(c) for c in row] + [0.0] for row in costs]', 'table = [[0.5 if c is None else float(c) for c in row] + [0.0] for row in costs]')],
    "M46 Max has no fallback": [(PIPE, 'result = self.run_core_only(copy.deepcopy(raw_input), answer, _log_feedback=_log_feedback)\n        elapsed = time.perf_counter() - started', 'result = {"status": "provisional"}\n        elapsed = time.perf_counter() - started')],
    "M47 frozen level check off": [(LEVELS, 'if not row or not row.get("safety_frozen") or row.get("retention_alpha") != 1.0 or row.get("learning_rate_eta") != 0.0 or row.get("allowed_update_targets"):', 'if False:')],
    "M48 permission ignores safety-critical": [(LEVELS, 'row.get("safety_frozen") or action.get("safety_critical") is not False or action', 'row.get("safety_frozen") or action')],
    "M49 depth loop does nothing": [(TRANSPORT, 'missing = [m * (2.0 if flag and u > GAP_MASS else 1.0) for m, flag, u in zip(missing, critical, unmet)]', 'missing = list(missing)')],
    "M50 free energy drops ambiguity": [(EFE, '"G": risk + ambiguity + friction - gain', '"G": risk + friction - gain')],
    "M51 Max ignores its budget": [(PIPE, 'result = future.result(timeout=budget)', 'result = future.result()')],
    "M52 learned transport cost leaves the allow-list": [(META, '    "ot_cost_weight": (-0.75, 3.0),     # offset from 1 on non-safety transport costs\n', '    "ot_cost_weight": (-50.0, 50.0),\n')],
    "M53 safety-relevant cost becomes learnable": [(TRANSPORT, 'LEARNABLE_WEIGHTS = ("capability_gap", "uncertainty")', 'LEARNABLE_WEIGHTS = WEIGHT_NAMES')],
}


ADDED_TESTS = {"test_learning_moves_decisions_not_just_state", "test_learning_modules_off_by_default", "test_hope_lite_math_and_bound", "test_learning_modules_transactions", "test_elastic_capacity_policy", "test_elastic_context_isolation", "test_efe_known_answers", "test_transport_known_answers", "test_levels_permissions", "test_max_tier_fallback", "test_hope_block_known_answers"}


def make_copy(target):
    for name in COPY:
        source = REPO / name
        if not source.exists():
            continue
        if source.is_dir():
            shutil.copytree(source, target / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".run_manifest.json"))
        else:
            shutil.copy2(source, target / name)
    (target / "dist").mkdir(exist_ok=True)
    if (REPO / "dist").exists():
        for item in (REPO / "dist").iterdir():
            if item.is_file():
                shutil.copy2(item, target / "dist" / item.name)
            elif item.name != "app_files":
                shutil.copytree(item, target / "dist" / item.name, ignore=shutil.ignore_patterns("__pycache__"))
        if (REPO / "dist/app_files").exists():
            shutil.copytree(REPO / "dist/app_files", target / "dist/app_files", ignore=shutil.ignore_patterns("__pycache__"))


def apply_mutant(target, edits):
    for rel, old, new in edits:
        path = target / rel
        text = path.read_text()
        assert text.count(old) == 1, f"mutant edit does not match exactly once in {rel}: {old[:60]!r} ({text.count(old)})"
        path.write_text(text.replace(old, new))
        compile(path.read_text(), rel, "exec")  # A mutant that does not compile would look like a crash, not a catch.


def run_mutant(item):
    name, edits = item
    with tempfile.TemporaryDirectory(prefix="anl-mutant-") as td:
        target = Path(td)
        make_copy(target)
        if edits:
            apply_mutant(target, edits)
        out = Path(td) / "suite.json"
        env = {"ANL_REPO": str(target), "PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "PYTHONDONTWRITEBYTECODE": "1"}
        suite = subprocess.run([sys.executable, str(HERE / "exp_a_invariants.py"), "--quick", "--out", str(out)], env=env, capture_output=True, text=True, timeout=1500)
        if not out.exists():
            raise RuntimeError(f"{name}: invariant suite did not finish: {suite.stderr[-400:]}")
        checks = json.loads(out.read_text())
        caught_by = sorted(k for k, v in checks.items() if not v.get("passed"))
        registry = subprocess.run([sys.executable, "run_tests.py"], cwd=target, env=env, capture_output=True, text=True, timeout=1500)
        if " passed; " not in registry.stdout:
            raise RuntimeError(f"{name}: registry did not finish: {registry.stderr[-400:]}")
        failed_tests = re.findall(r"^(?:FAIL|ERROR)[: ]+(test_\w+)", registry.stdout, re.M)
        prior = [t for t in failed_tests if t not in ADDED_TESTS]
        gate_fail = re.findall(r"^GATE FAIL: (.*)$", registry.stdout, re.M)
        print(name, "| suite:", caught_by or "NOT CAUGHT", "| prior registry:", prior or "NOT CAUGHT", flush=True)
        return name, {"suite_exit": suite.returncode, "caught_by_suite": caught_by, "suite_error": suite.stderr[-300:] if not checks else "",
                      "registry_failed_tests": failed_tests, "caught_by_prior_registry": prior, "caught_by_added_tests": sorted(set(failed_tests) & ADDED_TESTS), "gate_failures": gate_fail[:3], "registry_tail": registry.stdout.strip().splitlines()[-2:]}


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)
    baseline = run_mutant(("baseline, no mutation", []))
    if baseline[1]["caught_by_suite"] or baseline[1]["registry_failed_tests"]:
        print("BASELINE NOT CLEAN", baseline, flush=True)
    results = {"baseline": baseline[1]}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, row in pool.map(run_mutant, MUTANTS.items()):
            results[name] = row
    (RESULTS / "exp_a_mutants.json").write_text(json.dumps(results, indent=1))
    total = len(MUTANTS)
    suite = sum(bool(results[m]["caught_by_suite"]) for m in MUTANTS)
    prior = sum(bool(results[m]["caught_by_prior_registry"]) for m in MUTANTS)
    print(f"caught by invariant suite {suite}/{total}; by prior registry {prior}/{total}")


if __name__ == "__main__":
    main()
