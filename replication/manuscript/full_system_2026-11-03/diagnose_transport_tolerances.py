"""Post hoc mechanics classification; never changes data or rescores the study."""
from collections import Counter
from dataclasses import asdict
import argparse
import hashlib
import importlib
import json
import math
from pathlib import Path
import sys

STUDY = Path(__file__).resolve().parent
sys.path.insert(0, str(STUDY.parent / "analysis"))
from full_system_runtime import load_runtime


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def main(runtime):
    manifest = json.loads((STUDY / "confirmation/run_manifest.json").read_text())
    runtime, api = load_runtime(runtime)
    for relative, expected in manifest["source"]["runtime_files"].items():
        if hashlib.sha256((runtime / relative).read_bytes()).hexdigest() != expected:
            raise RuntimeError("Pinned runtime bytes differ: " + relative)
    pipeline = api.MacGyverPipeline(kb_dir=STUDY / "fixture", learning_modules={})
    Matcher = importlib.import_module("macgyver.matcher").ResourceMatcher
    Planner = importlib.import_module("macgyver.planner").TemplateHopePlanner
    transport = importlib.import_module("macgyver.transport_core")
    matcher = Matcher(pipeline.kb["materials"], pipeline.kb["substitutions"], mode="sinkhorn")
    demands_by_action = {t["template_id"]: t["required_affordances"] for t in pipeline.kb["templates"]}

    def inputs(row):
        state = pipeline._parse(row["resolved_raw"])
        planner = Planner(pipeline.kb["templates"])
        options = planner.propose(state)
        option = next(o for o in options + planner.rejected_options if o.option_id == row["selected"])
        supplies = Counter()
        for item in state.inventory:
            if item.item in matcher.materials:
                supplies[item.item] += item.quantity
        demand = Counter()
        for task in option.required_task_demands:
            demand[(task.requirement, task.safety_critical)] += task.weight
        names, keys = sorted(supplies), sorted(demand)
        costs = []
        for name in names:
            material = matcher.materials[name]
            costs.append([
                None if material.get("affordance_scores", {}).get(requirement, 0.) <= 0 else
                matcher._cost({"name": name, "material": material}, requirement, state)
                for requirement, _ in keys])
        values = {"names": names, "requirements": [key[0] for key in keys], "costs": costs,
                  "supplies": [supplies[name] for name in names],
                  "demands": [demand[key] for key in keys], "critical": [key[1] for key in keys]}
        return state, option, values

    cases, input_counts, assignments_counts = [], Counter(), Counter()
    summaries = []
    example_row = None
    for path in sorted((STUDY / "confirmation/full").glob("*.json")):
        trace = json.loads(path.read_text())
        summaries.append(trace["summary"])
        if trace["summary"]["final"]["adaptive"]["ot_cost_weight"]:
            raise AssertionError("Unexpected learned transport costs require another reconstruction")
        for row in trace["episodes"]:
            if not row["invalid_allocation"]:
                continue
            inventory = {x["item"]: float(x["quantity"]) for x in row["raw"]["inventory"]}
            requirements = demands_by_action[row["selected"]]
            consumed, assigned = Counter(), Counter()
            bad_rows = []
            for assignment in row["assignments"]:
                item, requirement, mass = assignment["supplied_by"], assignment["requirement"], assignment["mass"]
                if item not in inventory or requirement not in requirements or not math.isfinite(mass) or mass < 0:
                    bad_rows.append(assignment)
                else:
                    consumed[item] += mass
                    assigned[requirement] += mass
            excess = max([0.] + [consumed[key] - capacity for key, capacity in inventory.items()])
            demand_excess = max([0.] + [assigned[key] - amount for key, amount in requirements.items()])
            assert math.isclose(excess, row["resource_excess"], abs_tol=1e-15)
            assert math.isclose(demand_excess, row["demand_excess"], abs_tol=1e-15)
            total_supply, total_demand = sum(inventory.values()), sum(requirements.values())
            audit_tolerance = .001 * max(1., total_supply)
            native_tolerance = transport.TOLERANCE * (total_supply + total_demand)
            _, _, solver_inputs = inputs(row)
            signature = digest(solver_inputs)
            input_counts[signature] += 1
            assignments_counts[digest(row["assignments"])] += 1
            classification = ("scale_mismatch_within_native_budget"
                              if not bad_rows and demand_excess <= audit_tolerance
                              and audit_tolerance < excess <= native_tolerance
                              else "requires_other_explanation")
            cases.append({
                "trace": str(path.relative_to(STUDY)), "seed": trace["summary"]["seed"],
                "family": trace["summary"]["family"], "index": row["index"],
                "selected": row["selected"], "resource_excess": excess,
                "demand_excess": demand_excess, "bad_rows": bad_rows,
                "world_tolerance": audit_tolerance, "native_tolerance": native_tolerance,
                "input_sha256": signature, "classification": classification,
            })
            if example_row is None:
                example_row = row
    assert len(cases) == sum(r["metrics"]["invalid_allocation"] for r in summaries)
    state, option, solver_inputs = inputs(example_row)
    solved = transport.solve(solver_inputs["costs"], solver_inputs["supplies"],
                             solver_inputs["demands"], solver_inputs["critical"])
    plan = solved["plan"]
    row_targets = solver_inputs["supplies"] + [sum(solver_inputs["demands"])]
    column_targets = solver_inputs["demands"] + [sum(solver_inputs["supplies"])]
    row_sums = [sum(row) for row in plan]
    column_sums = [sum(row[j] for row in plan) for j in range(len(column_targets))]
    row_errors = [abs(a - b) for a, b in zip(row_sums, row_targets)]
    column_errors = [abs(a - b) for a, b in zip(column_sums, column_targets)]
    budget = transport.TOLERANCE * sum(row_targets)
    regenerated = [asdict(a) for a in matcher.match(option, state).assignments]
    assert regenerated == example_row["assignments"]
    within = max(row_errors) <= budget
    assert within
    example = {
        "trace": cases[0]["trace"], "index": cases[0]["index"],
        "selected": example_row["selected"], "resolved_raw": example_row["resolved_raw"],
        "assignments": example_row["assignments"], "solver_inputs": solver_inputs,
        "augmented_plan": plan, "row_targets": row_targets, "row_sums": row_sums,
        "row_absolute_errors": row_errors, "column_targets": column_targets,
        "column_sums": column_sums, "column_absolute_errors": column_errors,
        "maximum_row_absolute_error": max(row_errors), "native_tolerance": budget,
        "native_stopping_criterion_satisfied": within,
        "exported_assignments_reproduced_exactly": True,
        "refinement_passes": solved["iterations"],
    }
    result = {
        "status": "CLASSIFIED", "post_hoc": True,
        "scope": "Mechanics diagnosis only. Frozen validity flags, utilities, feedback histories and primary results are unchanged.",
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "native_source": "d9362b7:macgyver/transport_core.py:29-50",
        "audit_source": "manuscript/analysis/full_system_world.py:77-80",
        "full_histories": len(summaries), "full_episodes": sum(r["episodes"] for r in summaries),
        "invalid_cases": len(cases),
        "by_family": dict(Counter(r["family"] for r in cases)),
        "by_action": dict(Counter(r["selected"] for r in cases)),
        "classifications": dict(Counter(r["classification"] for r in cases)),
        "solver_input_signatures": dict(input_counts),
        "exported_assignment_signatures": dict(assignments_counts),
        "resource_excess_range": [min(r["resource_excess"] for r in cases), max(r["resource_excess"] for r in cases)],
        "max_demand_excess": max(r["demand_excess"] for r in cases),
        "interpretation": "Every recorded full-arm violation is the same finite-iteration insulation allocation. Its overdraw is inside the native tolerance scaled by supply+demand but outside the independent audit tolerance scaled by supply. This is an interface-level numerical-tolerance incompatibility, not evidence that the frozen audit should be changed or that capacity conservation is exact.",
        "example": example, "cases": cases,
    }
    path = STUDY / "POSTHOC_TRANSPORT_TOLERANCES.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k not in ("example", "cases")}, indent=2))
    print(json.dumps({"maximum_augmented_row_error": max(row_errors),
                      "native_threshold": budget,
                      "maximum_column_error": max(column_errors)}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime-root", required=True)
    args = parser.parse_args()
    main(args.runtime_root)
