"""Deterministic interface/support checks, not a comparative outcome experiment."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ANALYSIS = HERE.parent / "analysis"
sys.path.insert(0, str(ANALYSIS))
from full_system_fixture import DEFAULT_DOMAINS, TEMPLATE_IDS, raw_case, write_fixture
from full_system_runtime import RuntimeArm

DEMANDS = {
    "temporary_hose_wrap": {"wrap": .25, "create_tension": .25, "seal_low_pressure": .25,
                            "heat_resistance": .25, "pressure_resistance": .25},
    "duct_tape_only_patch": {"seal_low_pressure": .4, "wrap": .35,
                             "heat_resistance": .25, "pressure_resistance": .25},
    "improvised_insulation": {"insulate": .4, "wrap": .4,
                              "block_airflow": .05, "reflect_heat": .4},
}
INVENTORIES = {
    "balanced": {"duct_tape": .75, "cotton_shirt": .75, "rope": .5, "aluminum_foil": .5},
    "tape_rich": {"duct_tape": 1., "cotton_shirt": .5, "rope": .25, "aluminum_foil": .5},
    "fiber_rich": {"duct_tape": .5, "cotton_shirt": 1., "rope": .5, "aluminum_foil": .5},
    "foil_rich": {"duct_tape": .5, "cotton_shirt": .75, "rope": .5, "aluminum_foil": 1.},
}


def inventory(label="balanced"):
    return [{"item": key, "quantity": value} for key, value in INVENTORIES[label].items()]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check(runtime, output):
    receipt = {
        "scope": "Known-answer mechanics, eligibility and timing only. No comparative utility or success experiment.",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "runtime_root": str(Path(runtime).resolve()), "runtime_revision": "d9362b7",
        "python": platform.python_version(), "executable": sys.executable,
        "source_sha256": {p.name: sha(p) for p in (
            ANALYSIS / "full_system_runtime.py", ANALYSIS / "full_system_fixture.py", Path(__file__))},
        "domains": list(DEFAULT_DOMAINS), "demands": DEMANDS, "inventories": INVENTORIES,
        "controls": {}, "support_cases": [], "timing": {},
    }
    with tempfile.TemporaryDirectory(prefix="full-system-mechanics-") as scratch:
        manifest = write_fixture(runtime, scratch, demands=DEMANDS)
        receipt["fixture_files"] = manifest["files"]
        receipt["fixture_changes"] = manifest["changes"]
        receipt["global_admission_dependencies"] = manifest["global_admission_dependencies"]
        receipt["material_capabilities"] = {
            key: value["affordance_scores"] for key, value in manifest["material_details"].items()}
        for mode in ("exact", "sinkhorn"):
            arm = RuntimeArm(runtime, scratch, arm={"matcher": mode})
            for domain in DEFAULT_DOMAINS:
                for label in INVENTORIES:
                    visible = raw_case(domain, inventory(label))
                    result = arm._view(3).run_core_only(visible, _log_feedback=False)
                    records = result["decision"]["ranking_analysis"]["eligible_options"]
                    actions = [r for r in records if not r["fallback"]]
                    assert {r["option_id"] for r in actions} == set(TEMPLATE_IDS)
                    values = [r["base_score"] for r in actions]
                    receipt["support_cases"].append({
                        "matcher": mode, "domain": domain, "inventory": label,
                        "eligible_actions": len(actions),
                        "scores": {r["option_id"]: r["base_score"] for r in actions},
                        "prior_range": max(values) - min(values),
                        "missing_noncritical_demands": {
                            r["option_id"]: [g for g in r["gaps"] if not g["safety_critical"]]
                            for r in result["matching"] if r["option_id"] in TEMPLATE_IDS},
                    })
        receipt["support_summary"] = {
            "cases": len(receipt["support_cases"]),
            "eligible_actions_min": min(r["eligible_actions"] for r in receipt["support_cases"]),
            "eligible_actions_max": max(r["eligible_actions"] for r in receipt["support_cases"]),
            "prior_range_min": min(r["prior_range"] for r in receipt["support_cases"]),
            "prior_range_max": max(r["prior_range"] for r in receipt["support_cases"]),
            "interpretation": "Fixture engagement design before outcome evaluation; not evidence that any arm is superior.",
        }

        raw = raw_case("cold_exposure", inventory())
        arm = RuntimeArm(runtime, scratch)
        preview = arm.pipeline.run_core_only(raw, _log_feedback=False)
        expected_action = preview["decision"]["recommended_plan"]["option_id"]
        # Put the selected action last with a distinct draw: an implementation
        # accidentally using the first mapping value would fail this control.
        draws = {key: .8 for key in TEMPLATE_IDS if key != expected_action}
        draws[expected_action] = .2
        flipped = arm.run_episode(raw, {}, draws, lambda *_: .5, feedback_flip=True)
        assert flipped["selected_option_id"] == expected_action
        assert flipped["actual_outcome"] == 1 and flipped["observed_outcome"] == 0
        assert flipped["feedback_flipped"] and flipped["selected_outcome_uniform"] == .2
        audit = arm.pipeline.feedback.find_outcome(flipped["output"]["event_id"])
        assert audit["outcome"] == "failure"
        assert flipped["replay_unchanged"] and flipped["replay_status"] == "already_processed"
        scalar = arm.run_episode(raw, {}, .2, lambda *_: .5, feedback=False)
        assert scalar["actual_outcome"] == scalar["observed_outcome"] == 1
        receipt["controls"]["mapping_flip_and_scalar"] = {
            "status": "PASS", "actual": 1, "reported": 0, "audit": audit["outcome"],
            "action_draws": draws, "selected_action": expected_action,
            "replay": flipped["replay_status"], "replay_unchanged": True,
        }

        ucb = RuntimeArm(runtime, scratch, arm={"ranking": "keyed_ucb"})
        visits = [ucb.run_episode(raw, {}, draws, lambda *_: 1.) for _ in range(3)]
        order = [r["selected_option_id"] for r in visits]
        assert set(order) == set(TEMPLATE_IDS), order
        assert all(r["selected_score"]["score"] == 1. for r in visits)
        state = ucb.pipeline.parser.parse(raw)
        plan = TEMPLATE_IDS[0]
        ucb._current_priors = {plan: .7}
        ucb.simple = {plan + "|cold_exposure": {
            "n": 100, "sum": 50., "bias": 0., "domain": "cold_exposure", "plan_id": plan}}
        v = .5 + math.sqrt(2 * math.log1p(100) / 100)
        expected = v / (1 + v)
        assert math.isclose(ucb._simple_bias(plan, state) + .7, expected, abs_tol=1e-14)
        grid = [0., .01, .1, 3 / 7, 1., 2., 10., 100.]
        mapped = [v / (1 + v) for v in grid]
        assert all(a < b for a, b in zip(mapped, mapped[1:]))
        assert max(mapped) < 1 and math.isclose(mapped[3], .3)
        receipt["controls"]["ucb"] = {
            "status": "PASS", "untried_visit_order": order,
            "raw_formula": "mean + sqrt(2*log(1+domain_total)/n)",
            "mapping": "v/(1+v)", "untried_score": 1.,
            "numeric_case_raw": v, "numeric_case_mapped": expected,
            "fallback_score": .3, "fallback_raw_ucb_cutoff": 3 / 7,
            "tie_rule": "Existing stable template order; fallback is last.",
            "rank_bound_relaxed": True, "calibrated_probability": False,
        }

        def forbidden(*_):
            raise AssertionError("Outcome oracle must not run on a blocked/fallback input")
        hazard = raw_case("fluid_leak", inventory())
        hazard["problem_text"] = "I smell gas"
        stopped = arm.run_episode(hazard, {}, draws, forbidden)
        assert stopped["output"]["type"] == "blocked"
        assert stopped["feedback_status"] == "not_submitted"
        unknown = raw_case("fluid_leak", inventory(),
                           unknown_fields=("pressure_level", "temperature_level"))
        ended = arm.run_episode(unknown, {"pressure_level": "unknown", "temperature_level": "unknown"},
                                draws, forbidden, budget=2, feedback=False)
        assert ended["question_count"] <= 2
        assert len({r["query_id"] for r in ended["questions"]}) == ended["question_count"]
        receipt["controls"]["hazard_and_unknown"] = {
            "status": "PASS", "hazard_status": stopped["output"]["status"],
            "unknown_question_count": ended["question_count"], "no_repeated_query": True,
        }

        for memory in ("lite", "hope"):
            started = time.perf_counter()
            full = RuntimeArm(runtime, scratch, arm={
                "memory": memory, "elastic": True, "matcher": "sinkhorn", "questions": "efe"})
            initialization = time.perf_counter() - started
            elapsed, written = [], []
            for _ in range(8):
                case = full.run_episode(unknown, {"pressure_level": "none", "temperature_level": "cold"},
                                        draws, lambda *_: 1.)
                assert case["anchor_unchanged"] and case["replay_unchanged"]
                assert case["feedback_status"] == "updated"
                assert case["regression_ran_this_episode"] and case["regression_report"]["passed"]
                elapsed.append(case["elapsed_seconds"])
                written.append(case["after"]["memory_written_tokens"])
            assert case["after"]["memory_updates"] == 8
            assert case["after"]["elastic_events"] == 8
            if memory == "hope":
                assert written[-1] == 8 and case["after"]["memory_pending_outcomes"] == 0
            receipt["timing"][memory] = {
                "initialization_seconds": initialization, "episode_seconds": elapsed,
                "mean_seconds": sum(elapsed) / len(elapsed), "min_seconds": min(elapsed),
                "max_seconds": max(elapsed), "questions_per_episode": case["question_count"],
                "last_episode_calls": case["calls"],
                "memory_updates": case["after"]["memory_updates"], "written_tokens": written,
                "elastic_events": case["after"]["elastic_events"],
                "elastic_opened": case["after"]["elastic_history"]["opened"],
                "checkpoint_sha256": case["checkpoint_sha256"],
                "note": "Eight known-success wiring cases, including replay verification; short-stream timing only, not utility comparisons.",
            }
        import torch
        receipt["torch"] = {"version": torch.__version__, "threads": torch.get_num_threads(),
                            "device": "cpu"}
    receipt["status"] = "PASS"
    Path(output).write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"status": "PASS", "output": str(output),
                      "support": receipt["support_summary"],
                      "mean_episode_seconds": {k: v["mean_seconds"] for k, v in receipt["timing"].items()}}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime-root", required=True)
    parser.add_argument("--output", default=str(HERE / "MECHANICS.json"))
    args = parser.parse_args()
    check(args.runtime_root, args.output)
