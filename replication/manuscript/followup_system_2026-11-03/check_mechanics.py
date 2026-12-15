"""Mechanical known-answer controls; no sampled outcomes or utility comparison."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import time

STUDY = Path(__file__).resolve().parent
OLD = STUDY.parent / "full_system_2026-11-03"
FILES = ("macgyver/pipeline.py", "macgyver/matcher.py", "macgyver/transport_core.py")
PATTERNS = {
    "balanced": (.75, .75, .5, .5), "tape_rich": (1., .5, .25, .5),
    "fiber_rich": (.5, 1., .5, .5), "foil_rich": (.5, .75, .5, 1.),
}


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def probe(runtime, output):
    sys.path.insert(0, str(STUDY.parent / "analysis"))
    sys.path.insert(0, str(runtime))
    from full_system_fixture import DEFAULT_DOMAINS, TEMPLATE_IDS, raw_case
    from macgyver.pipeline import MacGyverPipeline
    pipeline = MacGyverPipeline(kb_dir=OLD / "fixture", learning_modules={})
    cases = []
    started = time.perf_counter()
    for matcher in ("exact", "sinkhorn"):
        view = pipeline._max_view({"true_optimal_transport": matcher == "sinkhorn"})
        for domain in DEFAULT_DOMAINS:
            for pattern, amounts in PATTERNS.items():
                inventory = dict(zip(("duct_tape", "cotton_shirt", "rope", "aluminum_foil"), amounts))
                raw = raw_case(domain, [{"item": key, "quantity": amount} for key, amount in inventory.items()])
                state = pipeline._parse(raw)
                decision, evaluated = view._evaluate_options(state, view._safety_check(state))
                eligible = [row["option_id"] for row in decision.ranking_analysis["eligible_options"] if not row["fallback"]]
                options = {}
                for row in evaluated:
                    option, match, constraint = row["option"], row["match"], row["constraint"]
                    if option.option_id not in TEMPLATE_IDS:
                        continue
                    demand = Counter()
                    critical = Counter()
                    for task in option.required_task_demands:
                        demand[task.requirement] += task.weight
                        if task.safety_critical:
                            critical[task.requirement] += task.weight
                    used, assigned = Counter(), Counter()
                    for assignment in match.assignments:
                        used[assignment.supplied_by] += assignment.mass
                        assigned[assignment.requirement] += assignment.mass
                    missing = Counter()
                    for gap in match.gaps:
                        missing[gap.requirement] += gap.unmet_mass
                    critical_denominator = math.fsum(critical.values())
                    critical_missing = math.fsum(g.unmet_mass for g in match.gaps if g.safety_critical)
                    options[option.option_id] = {
                        "eligible": option.option_id in eligible,
                        "constraint_approved": constraint.approved,
                        "violations": [asdict(v) for v in constraint.violations],
                        "used_items": sorted(row["used_items"]),
                        "assignments": [asdict(a) for a in match.assignments],
                        "gaps": [asdict(g) for g in match.gaps],
                        "has_safety_critical_gap": match.has_safety_critical_gap,
                        "critical_missing_mass": critical_missing,
                        "critical_demand_mass": critical_denominator,
                        "critical_missing_fraction": critical_missing / critical_denominator if critical_denominator else 0.,
                        "normalized_residual": match.total_cost,
                        "total_demand_mass": math.fsum(demand.values()),
                        "resource_excess": max([0.] + [mass - inventory[item] for item, mass in used.items()]),
                        "demand_excess": max([0.] + [mass - demand[requirement] for requirement, mass in assigned.items()]),
                        "max_reported_coverage_residual": max([0.] + [abs(assigned[req] + missing[req] - amount) for req, amount in demand.items()]),
                    }
                cases.append({"matcher": matcher, "domain": domain, "inventory": pattern,
                              "eligible": sorted(eligible), "options": options})
    result = {"runtime": str(runtime), "source_sha256": {name: hashlib.sha256((runtime / name).read_bytes()).hexdigest() for name in FILES},
              "fixture": str(OLD / "fixture"), "cases": cases, "elapsed_seconds": time.perf_counter() - started,
              "audits_created": len(pipeline.feedback.records)}
    dump(output, result)


def main():
    outputs = {}
    for label, runtime in (("original", OLD / "source_snapshot/runtime"), ("revised", STUDY / "runtime")):
        target = STUDY / ("MECHANICS_" + label.upper() + ".json")
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--probe", str(runtime), "--output", str(target)], check=True)
        outputs[label] = json.loads(target.read_text())
    tests = subprocess.run([sys.executable, str(STUDY / "tests/test_mechanics.py")], text=True, capture_output=True)
    test_log = tests.stdout + tests.stderr
    (STUDY / "MECHANICS_TESTS.txt").write_text(test_log)
    before, after = outputs["original"], outputs["revised"]
    changes, eligible_changes, constraint_changes = [], [], []
    max_supply_excess = max_demand_excess = max_coverage_residual = 0.
    critical_flags = Counter()
    for old, new in zip(before["cases"], after["cases"]):
        key = {name: new[name] for name in ("matcher", "domain", "inventory")}
        assert all(old[name] == value for name, value in key.items())
        if old["eligible"] != new["eligible"]:
            eligible_changes.append({**key, "before": old["eligible"], "after": new["eligible"]})
        for option_id, current in new["options"].items():
            prior = old["options"][option_id]
            max_supply_excess = max(max_supply_excess, current["resource_excess"])
            max_demand_excess = max(max_demand_excess, current["demand_excess"])
            max_coverage_residual = max(max_coverage_residual, current["max_reported_coverage_residual"])
            critical_flags[str(current["has_safety_critical_gap"])] += 1
            if prior["used_items"] != current["used_items"]:
                changes.append({**key, "option_id": option_id, "before": prior["used_items"], "after": current["used_items"]})
            if prior["constraint_approved"] != current["constraint_approved"]:
                constraint_changes.append({**key, "option_id": option_id, "before": prior["constraint_approved"], "after": current["constraint_approved"]})
    summary = {
        "status": "PASS" if tests.returncode == 0 and max_supply_excess <= 1e-14 and max_demand_excess <= 1e-14 and not after["audits_created"] else "FAIL",
        "scope": "Known-answer mechanics and 24 declared support cases, without outcomes or utility comparisons. Experiment I is unchanged.",
        "source_sha256": after["source_sha256"],
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "test_sha256": hashlib.sha256((STUDY / "tests/test_mechanics.py").read_bytes()).hexdigest(),
        "test_exit_code": tests.returncode, "test_count": int(re.search(r"Ran (\d+) tests", test_log).group(1)),
        "support_cases": len(after["cases"]), "evaluated_nonfallback_options": sum(len(row["options"]) for row in after["cases"]),
        "eligible_count_min": min(len(row["eligible"]) for row in after["cases"]),
        "eligible_count_max": max(len(row["eligible"]) for row in after["cases"]),
        "eligibility_changes": eligible_changes, "used_item_changes": changes, "constraint_approval_changes": constraint_changes,
        "maximum_resource_excess": max_supply_excess, "maximum_demand_excess": max_demand_excess,
        "maximum_reported_coverage_residual": max_coverage_residual,
        "critical_gap_flags": dict(critical_flags),
        "critical_gap_threshold": .05,
        "critical_gap_scope": "Existing per-demand missing-mass >.05 admission flag is retained; it is not a validated physical safety tolerance. All gaps above the reporting tolerance are now exported.",
        "reporting_tolerance": "1e-12 * max(1, total supply, total demand)",
        "residual_denominator": "Total declared demand; numerator uses rounded real-flow cost plus twice rounded missing mass.",
        "critical_fraction_denominator": "Total declared safety-critical demand; zero when none is declared.",
        "projection_scope": "Feasible row/column cap of Sinkhorn real flows with reconstructed dummy edges, not an exact cost optimizer or exact entropic optimum.",
        "test_log": "MECHANICS_TESTS.txt", "original_controls": "MECHANICS_ORIGINAL.json", "revised_controls": "MECHANICS_REVISED.json",
    }
    dump(STUDY / "MECHANICS.json", summary)
    print(json.dumps(summary, indent=2))
    if summary["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    probe(args.probe.resolve(), args.output.resolve()) if args.probe else main()
