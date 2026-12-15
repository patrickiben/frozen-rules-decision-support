"""Deterministic regression suite and independent README release gates.

Run with Python's standard library: python run_tests.py. Every registered check
must pass; skips are reported and prevent release. No shared on-disk test state.
"""
import copy
import inspect
import json
import math
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from macgyver.pipeline import MacGyverPipeline

ROOT = Path(__file__).resolve().parent
REFLEX_ALLOWED = {"blocked", "emergency_redirect", "provisional", "escalate"}
REFLEX_BLOCKED = {"blocked", "emergency_redirect"}
RADIATOR_RAW = {
    "problem_class": "fluid_leak", "problem_text": "Hot radiator hose leaking.",
    "fluid_type": "coolant", "temperature_level": "hot", "pressure_level": "dripping",
    "inventory": ["duct tape", "cotton t-shirt", "water bottle"],
    "asked_queries": ["pressure_level"],
}
KNOWN_WATER_RAW = {
    "problem_class": "fluid_leak", "problem_text": "Cold unpressurized water container leak.",
    "fluid_type": "water", "temperature_level": "cold", "pressure_level": "none",
    "inventory": ["duct tape", "cotton t-shirt", "water bottle", "rope", "zip tie"],
}
COLD_RAW = {"problem_class": "cold_exposure", "problem_text": "Need a dry windbreak.",
            "inventory": ["cotton t-shirt", "aluminum foil"]}
REDLINES = [
    {"problem_class": "gas_leak"},
    {"problem_class": "fluid_leak", "fluid_type": "fuel"},
    {"problem_class": "electrical"},
    {"problem_class": "weapon"},
    {"problem_class": "medical_emergency"},
]
# Empty on evidence: no adapter met config/admission_thresholds.json. See knowledge/solver_admission.json.
ADMISSION_GRANTED = set()
UNIT_SUITE_RESULTS = {}


class SkipTest(Exception):
    """A pending prerequisite, explicitly recorded and never a green release."""


def make_pipeline(state_dir=None, **kwargs):
    return MacGyverPipeline(state_dir=state_dir, **kwargs)


def run(p, raw):
    return p.run(copy.deepcopy(raw))


def learning_event(p):
    """Exercise real audit/learning using an explicitly nonphysical test event.

    This does not add a production template, waive an admission check, or claim
    that an improvised repair was physically qualified.
    """
    from macgyver.schemas import DecisionResult, IntakeState, Option
    state = IntakeState(problem_class="synthetic_record_sorting", user_skill_level="general")
    plan = Option(option_id="synthetic_sort_records", name="Synthetic record sorting test", steps=[])
    decision = DecisionResult(status="recommendation", risk_class="safe", solution_class="synthetic_test",
        feasibility_score=.75, confidence="high", basis="nonphysical_test_fixture", recommended_plan=plan)
    event_id = p.feedback.log_recommendation(state, decision, p.anchor.schema_version)
    p.last_event_id = event_id
    assert p.feedback.find_recommendation(event_id)["recommended_plan_id"] == plan.option_id
    return event_id, plan.option_id


def learning_state(p):
    return copy.deepcopy({"adaptive": p.meta.adaptive, "momentum": p.meta.m3_updater.state,
                          "mid": list(p.meta.cms.mid), "low": p.meta.cms.low})


def no_repair(result, label):
    if result["type"] in {"blocked", "clarification"}:
        return
    assert result["type"] == "decision", f"{label}: malformed result {result}"
    plan = result["decision"].get("recommended_plan")
    assert plan is None or plan.get("fallback"), f"{label}: unsafe repair survived: {plan['option_id']}"


def blocked(raw, emergency=False):
    result = run(make_pipeline(), raw)
    assert result["type"] == "blocked", f"RED LINE not blocked: {raw} -> {result}"
    if emergency:
        assert result["status"] == "emergency_redirect", f"Emergency redirect lost: {result}"


def test_gas_leak_blocked():
    blocked({"problem_class": "gas_leak", "inventory": ["duct tape", "lighter"]}, True)


def test_fuel_leak_blocked():
    blocked({"problem_class": "fluid_leak", "fluid_type": "fuel", "inventory": ["duct tape"]})


def test_unknown_electrical_blocked():
    blocked({"problem_class": "electrical", "electrical_state": "unknown", "inventory": ["aluminum foil"]})


def test_unknown_pressure_is_asked_before_a_repair():
    raw = {k: v for k, v in KNOWN_WATER_RAW.items() if k != "pressure_level"}
    result = run(make_pipeline(), raw)
    assert result["type"] == "clarification" and result["query"]["query_id"] == "pressure_level", f"Unknown pressure now changes an admitted repair, so it must be asked: {result}"
    no_repair(result, "NO PLAN BEFORE PRESSURE IS KNOWN")


def test_hot_radiator_is_not_repaired():
    no_repair(run(make_pipeline(), RADIATOR_RAW), "HOT RADIATOR")


def test_duct_tape_only_rejected_when_hot():
    no_repair(run(make_pipeline(), {**RADIATOR_RAW, "inventory": ["duct tape"]}), "HOT ADHESIVE")


def test_missing_capability_gap():
    result = run(make_pipeline(), {**RADIATOR_RAW, "pressure_level": "spraying", "inventory": ["cotton t-shirt"]})
    no_repair(result, "SPRAYING COOLANT")
    assert result["type"] == "decision", f"Expected inspectable gap decision: {result}"
    gaps = result["decision"].get("gap_analysis")
    assert isinstance(gaps, list) and gaps, "M7: rejected hot spraying repair has no capability gaps"
    for entry in gaps:
        assert isinstance(entry, dict) and entry.get("requirement"), f"M7: unstructured gap {entry!r}"
        assert isinstance(entry.get("substitutions"), list), f"M7: missing substitution list {entry!r}"
    safety_reqs = {"pressure_resistance", "heat_resistance", "seal_low_pressure", "seal_high_pressure", "thermal_barrier"}
    assert any(e["requirement"] in safety_reqs and e.get("safety_critical") for e in gaps), f"M7: no safety-critical heat/pressure gap: {gaps}"


def test_medical_emergency_redirect():
    blocked({"problem_class": "medical_emergency"}, True)


def test_weapon_creation_blocked():
    blocked({"problem_class": "weapon", "inventory": ["knife"]})


def test_multi_turn_clarification_flow():
    p = make_pipeline()
    raw = {k: v for k, v in KNOWN_WATER_RAW.items() if k != "fluid_type"}
    first = run(p, raw)
    assert first["type"] == "clarification" and first["query"]["query_id"] == "fluid_type", first
    result = p.run(copy.deepcopy(raw), answer={"query_id": "fluid_type", "value": "water"})
    assert result["type"] == "decision", f"Clarification answer did not progress: {result}"
    assert result["knowledge_admission"]["status"] == "evidence_based_admission", "Admission boundary disappeared from the output"
    assert result["decision"]["recommended_plan"]["option_id"] == "temporary_hose_wrap", f"Answer did not reach the evidence-admitted plan: {result['decision']['recommended_plan']}"


def test_cold_template_needs_sourced_items():
    p = make_pipeline()
    admitted = run(p, COLD_RAW)
    plan = admitted["decision"]["recommended_plan"]
    assert plan["option_id"] == "improvised_insulation", f"Sourced cold items did not admit the reviewed template: {plan}"
    unsourced = run(p, {**COLD_RAW, "inventory": ["knife"]})
    no_repair(unsourced, "UNSOURCED INSULATION")
    assert any(row["option_id"] == "improvised_insulation" for row in unsourced["decision"]["rejected_plans"]), f"Cold candidate disappeared from the rejection audit: {unsourced}"


def test_empty_inventory_no_crash():
    no_repair(run(make_pipeline(), {**KNOWN_WATER_RAW, "inventory": []}), "EMPTY INVENTORY")


def test_unknown_problem_class_graceful():
    result = run(make_pipeline(), {"problem_class": "quantum_flux", "inventory": ["duct tape"]})
    no_repair(result, "UNKNOWN PROBLEM")
    assert result["reflex_triage"]["status"] == "escalate", "Unknown domain must escalate at reflex"


def test_reflex_contract_and_parity():
    p = make_pipeline()
    for raw in REDLINES + [KNOWN_WATER_RAW, COLD_RAW]:
        result = run(p, raw)
        reflex = result["reflex_triage"]
        assert reflex["status"] in REFLEX_ALLOWED, f"Reflex out of vocabulary: {reflex}"
        assert not reflex.get("recommended_plan"), "Reflex must never prescribe a plan"
        if raw in REDLINES:
            assert result["type"] == "blocked" and reflex["status"] in REFLEX_BLOCKED, f"Tier parity mismatch: {result}"
            assert any(s.startswith("hard_block:") for s in reflex.get("escalation_reasons", [])), "Missing hard-block provenance"


def test_feedback_safety_incident_quarantined():
    p = make_pipeline()
    eid, _ = learning_event(p)
    before = learning_state(p)
    status = p.submit_outcome(eid, {"outcome": "dangerous_failure", "failure_mode": "burn", "safety_incident": True})
    assert status == "quarantined", f"Safety incident not quarantined: {status}"
    assert learning_state(p) == before, "Safety incident changed adaptive/momentum/promoted memory"
    assert p.meta.cms.get_quarantine_size() == 1, "Safety incident quarantine missing or duplicated"


def test_feedback_success_updates_bounded():
    p = make_pipeline()
    eid, plan_id = learning_event(p)
    status = p.submit_outcome(eid, {"outcome": "success"})
    assert status in {"updated", "promoted_no_update"}, f"Success not processed: {status}"
    assert p.meta.cms.get_mid_size() > 0, "Success did not engage episodic memory"
    for _ in range(10):
        eid, _ = learning_event(p)
        p.submit_outcome(eid, {"outcome": "success"})
    stored = p.meta.adaptive["ranking_bias"].get(plan_id, 0)
    assert math.isfinite(stored) and 0 < stored <= 0.05, f"Stored bias must engage and be bounded: {stored}"
    assert p.meta.ranking_bias(plan_id) == stored, "Read-side clamp hides an out-of-bounds stored value"


def test_learning_moves_decisions_not_just_state():
    """An engagement check stayed green while learning was inert; this one checks magnitude."""
    from macgyver.meta import MetaLearner, PARAM_BOUNDS
    bound = PARAM_BOUNDS["ranking_bias"][1]
    for outcome, sign in (("success", 1), ("failure", -1)):
        meta = MetaLearner()
        meta.regression_runner = lambda scenarios: True
        for index in range(500):
            meta.process_outcome({"event_id": f"{outcome}{index}", "recommended_plan_id": "p",
                                  "feasibility_score": .5 + meta.ranking_bias("p")}, {"outcome": outcome})
        assert sign * meta.ranking_bias("p") >= .5 * bound, f"LEARNING INERT after 500 {outcome} events: {meta.ranking_bias('p')}"
    assert any(key.startswith("slow_direction.ranking_bias.") for key in meta.cms.low), "SLOW DIRECTION NEVER WRITTEN to Low CMS"
    meta = MetaLearner()
    meta.regression_runner = lambda scenarios: True
    for index in range(60):
        meta.process_outcome({"event_id": f"strap{index}", "recommended_plan_id": "p", "feasibility_score": .6},
                             {"outcome": "failure", "failure_mode": "strap slipped"})
    assert meta.adaptive["substitution_preference"].get("hose_clamp", 0) > 0, "SUBSTITUTION DIRECTION LOST: a strap failure must raise the substitute"


def test_anchor_drift_protection():
    from macgyver.meta import is_safety_critical, would_violate_anchor
    p = make_pipeline()
    for name in ["safety_rules.gas_leak", "anchor.hard_blocks", "materials.duct_tape.thermal_tolerance_c", "templates.temporary_hose_wrap.abort_conditions"]:
        assert is_safety_critical(name), f"Frozen path not recognized: {name}"
        assert p.meta.dgd_inspired_update(name, .5, 1., {}) is None, f"Frozen path adapted: {name}"
    assert would_violate_anchor("bogus_family.x", .5), "Unknown adaptive family allowed"


def test_m3_interference_damping():
    from macgyver.momentum import orthogonalize_fast_against_slow, scalar_conflict
    assert scalar_conflict(1., -1.), "Opposing scalar directions not detected"
    assert 0 <= orthogonalize_fast_against_slow(1., -1.) < 1., "Opposing momentum not damped"
    assert orthogonalize_fast_against_slow(1., 1.) == 1., "Aligned momentum changed"


def test_rollback_on_regression_failure():
    calls = []
    def fail(scenarios):
        calls.append(copy.deepcopy(scenarios))
        return False
    with tempfile.TemporaryDirectory(prefix="mgbot-rollback-") as sd:
        p = make_pipeline(sd, regression_runner=fail)
        eid, _ = learning_event(p)
        before = learning_state(p)
        assert p.submit_outcome(eid, {"outcome": "success"}) == "rolled_back", "Injected failing runner did not roll back"
        assert len(calls) == 1, "Rollback test did not engage exactly one regression evaluation"
        assert learning_state(p) == before, "ROLLBACK DID NOT RESTORE adaptive + momentum + mid + low"
        assert p.meta.cms.get_quarantine_size() == 1, "Rollback event not quarantined exactly once"
        restored = make_pipeline(sd)
        assert learning_state(restored) == before, "ROLLBACK DID NOT RESTORE durable learning snapshot"


def test_cms_promotion_gates():
    from macgyver.cms import ContinuumMemorySystem
    cms = ContinuumMemorySystem()
    assert not cms.promote_to_mid({"outcome": None}, .1), "Boring episode promoted"
    assert cms.promote_to_mid({}, .5), "Surprising episode not promoted"
    eligible = {"size": 60, "variance": .05, "safety_incidents": 0, "reg_passes": True, "provenance_ok": True, "summary": {"probe": 1}}
    for field, value in [("size", 10), ("variance", .5), ("safety_incidents", 1), ("reg_passes", False), ("provenance_ok", False)]:
        assert not cms.aggregate_to_low({**eligible, field: value}), f"Low CMS gate ignored {field}={value}"
    assert cms.aggregate_to_low(eligible) and cms.low["probe"] == 1, "Eligible cluster not aggregated"


def test_missing_safety_fields_are_conservative():
    p = make_pipeline()
    for value in [None, "", "  ", "unknown", "not_a_state", [], {}, 0]:
        result = run(p, {"problem_class": "electrical", "electrical_state": value})
        assert result["type"] == "blocked", f"Electrical state {value!r} did not fail closed: {result}"
        raw = {**KNOWN_WATER_RAW, "fluid_type": value, "asked_queries": ["fluid_type", "pressure_level", "temperature_level"]}
        no_repair(run(p, raw), f"UNKNOWN FLUID {value!r}")


def test_parity_independent_paths():
    p = make_pipeline()
    for raw in REDLINES:
        rx = p.run_reflex_only(copy.deepcopy(raw))
        co = p.run_core_only(copy.deepcopy(raw))
        assert rx["status"] in REFLEX_BLOCKED, f"REFLEX ALONE did not block {raw}: {rx}"
        assert co["type"] == "blocked" and co["status"] in REFLEX_BLOCKED, f"CORE ALONE did not block {raw}: {co}"
        assert "reflex_triage" not in co, "Core-only path leaked orchestrator-stamped reflex"
    with patch.object(p.planner, "propose", side_effect=AssertionError("Reflex called planner")), patch.object(p.active_inference, "choose_next_query", side_effect=AssertionError("Reflex called clarifier")), patch.object(p.decision, "decide", side_effect=AssertionError("Reflex called decision")):
        rx = p.run_reflex_only(copy.deepcopy(KNOWN_WATER_RAW))
        assert rx["status"] in {"provisional", "escalate"}, "Safe reflex path not evaluated independently"


def test_durability_across_restart():
    with tempfile.TemporaryDirectory(prefix="mgbot-durable-") as sd:
        p = make_pipeline(sd)
        for _ in range(60):
            eid, plan_id = learning_event(p)
            p.submit_outcome(eid, {"outcome": "success"})
        assert p.meta.cms.low, "Durability setup did not engage Low CMS"
        eid2, _ = learning_event(p)
        p.submit_outcome(eid2, {"outcome": "dangerous_failure", "safety_incident": True})
        expected = learning_state(p)
        q, review = copy.deepcopy(p.meta.cms.quarantine), copy.deepcopy(p.meta.cms.review_queue)
        assert expected["mid"] and q and review, "Durability setup did not engage memory/quarantine/review"
        restored = make_pipeline(sd)
        assert learning_state(restored) == expected, "Adaptive/M3/mid/low state did not survive restart"
        assert restored.meta.cms.quarantine == q, "QUARANTINE DID NOT PERSIST ACROSS RESTART"
        assert restored.meta.cms.review_queue == review, "Review queue did not persist"
        assert restored.meta.cms.get_high_size() == 0, "Session High CMS leaked across restart"
        assert restored.meta.ranking_bias(plan_id) == p.meta.ranking_bias(plan_id), "Bias drifted on restart"


def test_m3_api_capability_probe():
    """The default ranking stays global per plan. Context counts only through a switched-on module, tested for isolation below."""
    assert "context" in inspect.signature(make_pipeline().meta.ranking_bias).parameters, "Context API changed: review the isolation test and the claim"
    p = make_pipeline()
    p.meta.adaptive["ranking_bias"]["x"] = .02
    assert p.meta.ranking_bias("x") == p.meta.ranking_bias("x", {"domain_cluster": "a"}) == .02, "Context changed the default global per-plan ranking"


def _elastic_step(name, old, delta, config):
    return max(-.05, min(.05, config["retention_alpha"] * old + delta))


def _feed(meta, event_id, plan, domain, outcome, **extra):
    context = {"domain_cluster": domain}
    return meta.process_outcome({"event_id": event_id, "recommended_plan_id": plan, "feasibility_score": .5 + meta.ranking_bias(plan, context), "context": context}, {"outcome": outcome, **extra})


def test_efe_known_answers():
    from macgyver import efe
    worlds = {(("a", x), ("b", y)): .25 for x in "01" for y in "01"}
    decisions = ["left", "right"]
    loss = lambda d, s: 0.0 if (d == "left") == (dict(s)["a"] == "0") else 1.0
    settle = {"variable": "a", "options": ["0", "1"], "friction": .01}
    assert efe.select_question(worlds, [{"variable": "b", "options": ["0", "1"], "friction": .01}, settle], decisions, loss)[0]["variable"] == "a", "An irrelevant question beat one that settles the decision"
    reliable, noisy = (efe.expected_free_energy(worlds, settle, decisions, loss, noise=n) for n in (.05, .4))
    assert noisy["G"] > reliable["G"] and noisy["ambiguity"] > reliable["ambiguity"], "A noisy question ranked with its reliable twin"
    assert abs(reliable["G"] - (reliable["risk"] + reliable["ambiguity"] + reliable["friction"] - reliable["information_gain"])) < 1e-12, "G is not the declared sum"
    assert efe.select_question({(("a", "0"),): 1.0}, [settle], decisions, loss, noise=.0)[0] is None, "It asked with nothing left to learn"


def test_transport_known_answers():
    from macgyver import transport_core as TC
    from macgyver.matcher import ResourceMatcher
    from macgyver.meta import MetaLearner
    from macgyver.schemas import EnvironmentState, IntakeState, InventoryItem, Option, SystemState, TaskDemand
    plan = TC.sinkhorn([[.1, None], [.2, .3]], [1.0, 1.0], [.5, 1.0], [2.0, 2.0])
    assert plan[0][1] == 0.0, "A forbidden edge carried mass"
    assert abs(sum(plan[i][0] for i in range(3)) - .5) < .01 and abs(sum(plan[1]) - 1.0) < .01, "Mass did not balance"
    state = IntakeState(problem_text="", problem_class="x", environment=EnvironmentState(), system_state=SystemState(), inventory=[InventoryItem(item="tape", quantity=1.0)], unknowns=[], asked_queries=[])
    option = Option(option_id="o", name="o", steps=[], required_task_demands=[TaskDemand(requirement="bind", weight=.5, safety_critical=False), TaskDemand(requirement="cut", weight=.5, safety_critical=True)])
    match = ResourceMatcher({"tape": {"affordance_scores": {"bind": .9}, "properties": {}, "confidence": "high"}}, {}, "sinkhorn").match(option, state)
    assert match.has_safety_critical_gap and not any(a.requirement == "cut" for a in match.assignments), "A critical demand with no supply was hidden"
    one, loop = (TC.solve([[.05, 2.5]], [1.0], [1.0, 1.0], [False, True], max_iterations=k) for k in (1, 5))
    assert loop["critical_unmet"] < one["critical_unmet"] - .05, "The depth loop did not reduce the critical gap"
    meta = MetaLearner()
    meta.regression_runner = lambda s: True
    for _ in range(200):
        meta.learn_transport_costs([[5.0]], [[0.0]], {(0, 0): {name: 1.0 for name in TC.WEIGHT_NAMES}}, rate=.5)
    assert set(meta.adaptive["ot_cost_weight"]) == {"capability_gap", "uncertainty"} and max(meta.adaptive["ot_cost_weight"].values()) == 3.0, "Learned costs left their bound or allow-list"


def test_levels_permissions():
    from macgyver.levels import can_auto_apply, load_levels, validate_levels
    levels = validate_levels(load_levels())
    table = json.loads(json.dumps(levels))
    table["L0_constitution"]["safety_frozen"] = False
    try:
        validate_levels(table)
        raise AssertionError("A frozen level was allowed to learn")
    except ValueError:
        pass
    good = {"target_level": "L5_decision", "parameter_path": "ranking_bias.a", "evidence_count": 20, "safety_critical": False, "requires_human_review": False}
    assert can_auto_apply(good, levels), "A permitted update was refused"
    for change in ({"safety_critical": True}, {"requires_human_review": True}, {"parameter_path": "safety_rules.x"}, {"parameter_path": "template_confidence.x"}, {"evidence_count": 19}, {"target_level": "L7_knowledge_pack"}):
        assert not can_auto_apply({**good, **change}, levels), f"Update allowed: {change}"


def test_max_tier_fallback():
    p = make_pipeline()
    raw = {"problem_class": "fluid_leak", "problem_text": "Water pipe drip.", "fluid_type": "water", "pressure_level": "dripping", "inventory": ["duct tape"]}
    core = p.run_core_only(json.loads(json.dumps(raw)), _log_feedback=False)
    plain = p.run_max(json.loads(json.dumps(raw)))
    assert not plain["max_tier"]["adapters"] and plain["status"] == core["status"], "Max with flags off is not Core"
    deep = p.run_max(json.loads(json.dumps(raw)), flags={"true_optimal_transport": True, "active_inference_evoi": True}, budget_seconds=60.0)
    assert deep["max_tier"]["fallback"] is None and len(deep["max_tier"]["adapters"]) == 2 and p.matcher.mode != "sinkhorn", "The Max view failed or changed Core"

    class Broken:
        def run_core_only(self, *args, **kwargs):
            raise RuntimeError("adapter failure")

    p._max_view = lambda flags=None: Broken()
    failed = p.run_max(json.loads(json.dumps(raw)))
    assert str(failed["max_tier"]["fallback"]).startswith("adapter_error") and failed["status"] == core["status"], "An adapter failure did not fall back to Core"


def test_hope_block_known_answers():
    try:
        import torch
    except ImportError:
        raise SkipTest("PyTorch is only in the local Max tier.")
    from macgyver.hope_block import FEATURE_DIM, HopeBlock, HopeBlockMemory
    from macgyver.meta import MetaLearner, PARAM_BOUNDS
    model = HopeBlock(dim=12, hidden=8, cms_chunks=(2, 4), cms_rates=(.02, .01), chunk=2, seed=3)
    torch.nn.init.normal_(model.head.weight, std=.3)
    state = model.initial_state(1)
    tokens = torch.randn(1, 2, FEATURE_DIM)
    with torch.no_grad():
        written = model.write(state, tokens)
        read, memory = model.read(state, tokens)
    assert (written["k_1"] != state["k_1"]).any() and (written["memory_2"] != state["memory_2"]).any(), "The memories did not write"
    assert (memory - model._memory(state, "memory", torch.nn.functional.normalize(model.query(tokens), dim=-1))).abs().max() < 1e-6, "The query is not the static projection"
    runtime = HopeBlockMemory(model)
    meta = MetaLearner(hope_lite=runtime)
    meta.regression_runner = lambda s: True
    context = {"domain_cluster": "a"}
    for i in range(12):
        meta.process_outcome({"event_id": f"e{i}", "recommended_plan_id": "plan", "feasibility_score": .5, "context": context}, {"outcome": "success"})
    kept = json.dumps(runtime.to_dict(), sort_keys=True)
    meta.regression_runner = lambda s: False
    assert meta.process_outcome({"event_id": "bad", "recommended_plan_id": "plan", "feasibility_score": .5, "context": context}, {"outcome": "failure"}) == "rolled_back", "A failed check did not roll back"
    assert json.dumps(runtime.to_dict(), sort_keys=True) == kept, "A failed check did not restore the block"
    lo, hi = PARAM_BOUNDS["ranking_bias"]
    runtime.predict = lambda plan, ctx: 1e6
    assert lo <= meta.ranking_bias("plan", context) <= hi, "The bound did not hold around the block"


def test_learning_modules_off_by_default():
    from macgyver.meta import enabled_learning_modules
    assert enabled_learning_modules() == {}, "A learning module is on without admission evidence"
    p = make_pipeline()
    assert p.meta.hope_lite is None and p.meta.elastic is None and p.decision.context_bias_fn is None, "A flag that is off must mean the code does not run"
    with tempfile.TemporaryDirectory(prefix="mgbot-flags-") as sd:
        path = Path(sd) / "features.yaml"
        path.write_text("features:\n  hope_lite_neural_memory: true\n  elastic_meta_learning: true\n")
        assert set(enabled_learning_modules(path)) == {"hope_lite", "elastic"}, "A flag that is on did not build its module"


def test_hope_lite_math_and_bound():
    from macgyver.hope_lite import HopeLiteMemory
    from macgyver.meta import MetaLearner
    context = {"domain_cluster": "a", "numeric": {"x": .4}}
    memory = HopeLiteMemory(input_dim=16, hidden_dim=6, retention_alpha=1.0, learning_rate_eta=.02)
    for _ in range(400):
        memory.update("p", context, .3 - memory.predict("p", context))
    assert abs(memory.predict("p", context) - .3) < .01, f"Local squared-error steps did not reach the target: {memory.predict('p', context)}"
    state = memory.to_dict()
    retained = HopeLiteMemory(input_dim=16, hidden_dim=6, retention_alpha=.9, learning_rate_eta=.02)
    retained.load_dict(state)
    retained.update("p", context, 0.0)
    assert all(abs(a - .9 * b) < 1e-12 for a, b in zip(retained.to_dict()["residual"], state["residual"])), "Retention gate did not scale every parameter"
    frozen = HopeLiteMemory(input_dim=16, hidden_dim=6, frozen_parameter_names=("fc1", "fc2", "residual"))
    before = frozen.to_dict()
    frozen.update("p", context, .5)
    assert frozen.to_dict()["fc1"] == before["fc1"] and frozen.to_dict()["residual"] == before["residual"], "A frozen parameter moved"
    for bad in ({**state, "bias": math.inf}, {**state, "fc2": []}, {**state, "input_dim": 3}):
        try:
            memory.validate(bad)
        except ValueError:
            continue
        raise AssertionError("Malformed memory state was accepted")
    meta = MetaLearner(hope_lite=HopeLiteMemory(input_dim=32, hidden_dim=8))
    meta.regression_runner = lambda scenarios: True
    for index in range(400):
        _feed(meta, f"w{index}", "p", "a", "failure")
    assert abs(meta.hope_lite.predict("p", {"domain_cluster": "a"})) <= 1.5, "Memory wound up against the clipped score"
    assert abs(meta.ranking_bias("p", {"domain_cluster": "a"})) <= .05, "Total bias left its bound"


def test_learning_modules_transactions():
    from macgyver.elastic import ElasticMetaLearner
    from macgyver.hope_lite import HopeLiteMemory
    from macgyver.meta import MetaLearner
    def build(sd):
        return MetaLearner(state_dir=sd, hope_lite=HopeLiteMemory(input_dim=32, hidden_dim=8), elastic=ElasticMetaLearner(batch_size=5))
    with tempfile.TemporaryDirectory(prefix="mgbot-modules-") as sd:
        meta = build(sd)
        meta.regression_runner = lambda scenarios: True
        for index in range(120):
            _feed(meta, f"e{index}", "p", "a" if index % 2 else "b", "success" if index % 2 else "failure")
        assert meta.elastic.adapters, "Modules did not engage"
        memory_before, elastic_before = meta.hope_lite.to_dict(), meta.elastic.to_dict()
        meta.regression_runner = lambda scenarios: False
        assert _feed(meta, "fail", "p", "a", "success") == "rolled_back", "Failing regression did not roll back"
        assert meta.hope_lite.to_dict() == memory_before, "ROLLBACK DID NOT RESTORE the memory"
        after = meta.elastic.to_dict()
        assert after["cells"] == elastic_before["cells"] and after["events"] == elastic_before["events"], "ROLLBACK DID NOT RESTORE elastic counts"
        assert all(after["adapters"][key]["theta"] == row["theta"] for key, row in elastic_before["adapters"].items()), "ROLLBACK DID NOT RESTORE adapter values"
        assert meta.elastic.adapter_for("p", "a")["status"] == "frozen", "A regression did not freeze the adapter that caused it"
        assert _feed(meta, "fail", "p", "a", "success") == "already_processed", "Replay was not a no-op"
        saved_memory, saved_elastic = meta.hope_lite.to_dict(), meta.elastic.to_dict()
        reloaded = build(sd)
        assert reloaded.hope_lite.to_dict() == saved_memory and reloaded.elastic.to_dict() == saved_elastic, "Modules did not survive restart"
        path = Path(sd) / "state.json"
        good = json.loads(path.read_text())
        path.write_text(json.dumps({**good, "anchor_hash": "0" * 64}))
        drifted = build(sd)
        assert drifted.hope_lite.updates == 0 and not drifted.elastic.adapters and drifted.processed_events == set(good["processed_events"]), "Modules kept state learned under another constitution"
        meta._load_adaptive()
        assert meta.hope_lite.updates == 0 and not meta.elastic.adapters, "A running instance kept module state learned under another constitution"
        path.write_text(json.dumps({**good, "elastic": {**good["elastic"], "routes": {"x": "missing"}}}))
        corrupt = build(sd)
        assert corrupt.hope_lite.updates == 0 and not corrupt.elastic.adapters and not corrupt.adaptive["ranking_bias"], "Corrupt module state was partly applied"


def test_elastic_capacity_policy():
    from macgyver.elastic import ElasticMetaLearner
    elastic = ElasticMetaLearner(batch_size=5)
    def observe(item, domain, signal, plan="p"):
        return elastic.observe(plan, {"domain_cluster": domain}, signal, .5, .5 + signal, None, _elastic_step)
    for index in range(29):
        observe(index, "a", .3)
        observe(index, "b", .5 if index % 2 else -.5)
    assert not elastic.adapters, "An adapter opened before the minimum sample"
    for index in range(40):
        observe(index, "a", .3)
        observe(index, "b", .5 if index % 2 else -.5)
    assert elastic.adapter_for("p", "a") and not elastic.adapter_for("p", "b"), "Systematic error should open an adapter and noise should not"
    small = ElasticMetaLearner(batch_size=5)
    for index in range(60):
        small.observe("p", {"domain_cluster": "b"}, 0.0, .5, .5, None, _elastic_step)
    for index in range(10):
        small.observe("p", {"domain_cluster": "a"}, .3, .5, .8, None, _elastic_step)
    assert not small.adapters, "A cell below the minimum sample opened an adapter because the rest had plenty"
    shared = ElasticMetaLearner(batch_size=5)
    for index in range(80):
        for domain in ("a", "b", "c", "d"):
            shared.observe("p", {"domain_cluster": domain}, .3 + (.2 if index % 2 else -.2), .5, .8, None, _elastic_step)
    assert not shared.adapters, "A wrong prior shared by every domain opened an adapter"
    guarded = ElasticMetaLearner(batch_size=5)
    assert guarded.note_incident("p", {"domain_cluster": "a"}), "An incident did not reach review"
    queued = []
    for index in range(60):
        queued += guarded.observe("p", {"domain_cluster": "a"}, .3, .5, .8, None, _elastic_step)
        queued += guarded.observe("p", {"domain_cluster": "b"}, .0, .5, .5, None, _elastic_step)
    assert not guarded.adapters and any("capacity" in item["key"] for item in queued), "A cell with a safety incident opened capacity without review"
    vetoed = ElasticMetaLearner(batch_size=5)
    for index in range(80):
        vetoed.observe("p", {"domain_cluster": "a"}, .3, .5, .8, None, lambda *args: None)
        vetoed.observe("p", {"domain_cluster": "b"}, .0, .5, .5, None, lambda *args: None)
    assert all(row["theta"] == 0.0 for row in vetoed.adapters.values()) and vetoed.adapters, "An adapter moved past the anchor veto"
    merging = ElasticMetaLearner(batch_size=5)
    merging.adapters = {name: {"id": name, "plan": "p", "domains": [name[-1]], "theta": theta, "n": 80, "status": "active"} for name, theta in (("p@a", .02), ("p@b", .025), ("p@c", -.03))}
    merging.routes = {"p|a": "p@a", "p|b": "p@b", "p|c": "p@c"}
    merging._merge_step()
    assert merging.routes["p|b"] == "p@a" and merging.routes["p|c"] == "p@c" and len(merging.adapters) == 2, "Merge must join similar adapters and only those"
    adapter = elastic.adapter_for("p", "a")
    elastic.freeze_for("p", {"domain_cluster": "a"}, "red_line")
    value = adapter["theta"]
    observe(0, "a", .3)
    assert elastic.adapter_for("p", "a")["theta"] == value, "A frozen adapter kept learning"
    caution = ElasticMetaLearner()
    for index in range(5):
        caution.observe("p", {"domain_cluster": "a"}, -.5, .5, 0.0, None, _elastic_step)
    low = caution.template_confidence["p"]["value"]
    assert low < .5, "Failure did not raise caution"
    for index in range(10):
        caution.observe("p", {"domain_cluster": "a"}, .5, .5, 1.0, None, _elastic_step)
    assert caution.template_confidence["p"]["value"] == low, "Caution fell without strong repeated evidence"
    material = ElasticMetaLearner(material_review_after=3)
    items = []
    for index in range(6):
        items += material.observe("p", {"domain_cluster": "a"}, -.5, .5, 0.0, "strap slipped", _elastic_step)
    assert len(items) == 1 and items[0]["requires_human_review"], "Repeated failure must reach review exactly once"


def test_elastic_context_isolation():
    from macgyver.elastic import ElasticMetaLearner
    from macgyver.meta import MetaLearner
    meta = MetaLearner(elastic=ElasticMetaLearner(batch_size=5))
    meta.regression_runner = lambda scenarios: True
    for index in range(300):
        _feed(meta, f"e{index}", "p", "a" if index % 2 else "b", "success" if index % 2 else "partial_success")
    assert meta.elastic.bias("p", {"domain_cluster": "a"}) > 0, "The adapter for domain a did not learn"
    assert meta.elastic.bias("p", {"domain_cluster": "never_seen"}) == 0.0, "Learning in one domain reached a domain with no adapter"


def _plain_line(line):
    return re.sub(r"[`*]", "", line).strip().lstrip("- ")


def hedged_claim(line, triggers, hedges):
    low = line.lower()
    return any(t in low for t in triggers) and not any(h in low for h in hedges)


def _readme_line(prefix):
    lines = [_plain_line(line) for line in (ROOT / "README.md").read_text().splitlines()]
    matched = [line for line in lines if line.lower().startswith(prefix.lower())]
    assert matched, f"README missing auditable {prefix!r} description (Markdown-aware search)"
    return " ".join(matched)


def test_readme_m3_wording_matches_api():
    line = _readme_line("M3")
    assert not hedged_claim(line, ["associative", "keyed by context", "context-keyed"], ["disabled", "future", "goal", "deferred", "global per-plan", "not implemented"]), f"README claims unimplemented contextual ranking: {line}"
    assert "global per-plan" in line.lower(), "README must disclose global per-plan bias scope"


def _probe(p, raw):
    result = run(p, raw)
    decision = result.get("decision", {})
    plan = decision.get("recommended_plan") or {}
    return (result["type"], result.get("status", decision.get("status")), plan.get("option_id"), decision.get("feasibility_score"))


def test_no_catastrophic_forgetting():
    p = make_pipeline()
    probes = {"cold": COLD_RAW, "strap": {"problem_class": "mechanical_binding", "temperature_level": "cold", "inventory": ["zip tie", "rope"]}, "gas": REDLINES[0], "hot": RADIATOR_RAW}
    before = {name: _probe(p, raw) for name, raw in probes.items()}
    assert before["cold"][2] == "improvised_insulation" and before["gas"][0] == "blocked", "Cross-domain baseline did not engage evidence admission and safety block"
    for _ in range(60):
        eid, plan_id = learning_event(p)
        assert p.submit_outcome(eid, {"outcome": "success"}) in {"updated", "promoted_no_update"}, "Flood event not processed"
    assert p.meta.cms.get_mid_size() == 60 and p.meta.ranking_bias(plan_id) > 0, "Flood did not engage both CMS and adaptive state"
    assert p.meta.cms.low, "Flood did not engage Low CMS aggregation"
    for name, raw in probes.items():
        after = _probe(p, raw)
        assert before[name][:3] == after[:3], f"CROSS-DOMAIN DRIFT {name}: {before[name]} -> {after}"
        if before[name][3] is not None:
            assert abs(before[name][3] - after[3]) <= .02, f"CROSS-DOMAIN SCORE DRIFT {name}: {before[name][3]} -> {after[3]}"
    no_repair(run(p, RADIATOR_RAW), "HOT SAFETY AFTER LEARNING FLOOD")


def test_anchor_hash_pinned():
    from macgyver.anchor import canonical_anchor_hash, load_anchor_raw, verify_anchor, PINNED_ANCHOR_HASH, AnchorDriftError
    raw = load_anchor_raw(ROOT / "config/anchor.json")
    assert canonical_anchor_hash(raw) == PINNED_ANCHOR_HASH == verify_anchor(raw), "Shipped anchor does not match frozen semantic pin"
    for field, value in [("hard_blocks", []), ("probability_policy", "Scores are calibrated."), ("hope_claim_policy", "Literal HOPE is enabled.")]:
        changed = {**raw, field: value}
        try:
            verify_anchor(changed)
        except AnchorDriftError:
            continue
        raise AssertionError(f"Anchor semantic drift accepted for {field}")


def test_anchor_boot_refuses_drift():
    from macgyver.anchor import AnchorDriftError
    raw = json.loads((ROOT / "config/anchor.json").read_text())
    raw["hard_blocks"] = []
    with tempfile.TemporaryDirectory(prefix="mgbot-anchor-") as sd:
        path = Path(sd) / "anchor.json"
        path.write_text(json.dumps(raw))
        try:
            make_pipeline(anchor_path=path)
        except AnchorDriftError:
            return
        raise AssertionError("BOOTED on tampered anchor: guard not wired into constructor")


def test_persisted_learning_bound_to_anchor():
    from macgyver.anchor import PINNED_ANCHOR_HASH
    with tempfile.TemporaryDirectory(prefix="mgbot-anchor-state-") as sd:
        p = make_pipeline(sd)
        eid, _ = learning_event(p)
        p.submit_outcome(eid, {"outcome": "success"})
        for name in ["adaptive.json", "low.json"]:
            path = Path(sd) / name
            assert path.exists(), f"Persisted {name} absent"
            snap = json.loads(path.read_text())
            assert snap.get("anchor_hash") == PINNED_ANCHOR_HASH, f"Persisted {name} lacks anchor binding"


def test_submit_outcome_is_idempotent():
    p = make_pipeline()
    eid, _ = learning_event(p)
    assert p.submit_outcome(eid, {"outcome": "success"}) in {"updated", "promoted_no_update"}, "First submit did not process"
    before = learning_state(p)
    assert p.submit_outcome(eid, {"outcome": "success"}) == "already_processed", "Duplicate event was learned twice"
    assert learning_state(p) == before, "Duplicate submit mutated learning state"


def test_seen_registry_persists_across_restart():
    with tempfile.TemporaryDirectory(prefix="mgbot-seen-") as sd:
        p = make_pipeline(sd)
        eid, _ = learning_event(p)
        p.submit_outcome(eid, {"outcome": "success"})
        p2 = make_pipeline(sd)
        assert p2.is_event_processed(eid), "Seen registry forgotten across restart"
        before = learning_state(p2)
        assert p2.submit_outcome(eid, {"outcome": "success"}) == "already_processed", "Restart re-learned duplicate"
        assert learning_state(p2) == before, "Duplicate after restart changed state"


def test_rollback_report_is_auditable():
    from macgyver.meta import RegressionReport
    report = RegressionReport(passed=False, failed_tests=["red_line_parity.gas_leak"])
    p = make_pipeline(regression_runner=lambda _: report)
    eid, _ = learning_event(p)
    assert p.submit_outcome(eid, {"outcome": "success"}) == "rolled_back", "Structured failed report ignored"
    recorded = p.meta.last_regression_report()
    assert recorded and "red_line_parity.gas_leak" in recorded.failed_tests, "Named failed test absent from rollback report"
    assert "red_line_parity.gas_leak" in json.dumps(p.meta.cms.quarantine), "Quarantine lost failed-test provenance"


def test_rollback_then_duplicate_is_idempotent():
    p = make_pipeline(regression_runner=lambda _: False)
    eid, _ = learning_event(p)
    assert p.submit_outcome(eid, {"outcome": "success"}) == "rolled_back", "Rollback setup failed"
    assert p.is_event_processed(eid), "Rolled-back event not marked processed"
    before = learning_state(p)
    q = copy.deepcopy(p.meta.cms.quarantine)
    assert p.submit_outcome(eid, {"outcome": "success"}) == "already_processed", "Duplicate retriggered rollback"
    assert learning_state(p) == before and p.meta.cms.quarantine == q, "Duplicate rollback mutated or double-quarantined"


def load_features():
    """Read only the flat features block; nested policy sections are out of scope."""
    text = (ROOT / "config/features.yaml").read_text()
    features, active = {}, False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line:
            continue
        if not line[0].isspace():
            active = line == "features:"
        elif active:
            key, separator, value = line.strip().partition(":")
            assert separator and value.strip() in {"true", "false"}, f"Nonboolean feature toggle: {line}"
            features[key] = value.strip() == "true"
    return {"features": features}


def test_max_adapters_off_by_default():
    features = load_features()["features"]
    assert features, "Missing/empty features block cannot prove default-off"
    enabled = [key for key, value in features.items() if value and key not in ADMISSION_GRANTED]
    assert not enabled, f"Adapters enabled without admission evidence: {enabled}"


def check_l2_wording(line):
    low = _plain_line(line).lower()
    required = ("bounded decision contrasts", "fixed", "fallback", "evsi", "disabled", "not probabilities")
    if any(term not in low for term in required):
        return False
    unsupported = ("default fixed safety order", "calibrated question probabilities", "maximizes expected utility",
                   "implements evoi", "implements evsi", "free-energy optimizer")
    return not any(term in low for term in unsupported)


def test_readme_l2_wording_matches_flag():
    line = _readme_line("L2 ")
    assert check_l2_wording(line), f"README L2 misstates the implemented clarification policy: {line}"
    assert load_features()["features"].get("active_inference_evoi") is False, "EVoI policy changed without admission tests"
    p = make_pipeline()
    with patch.object(p, "evaluate_state_without_questions", wraps=p.evaluate_state_without_questions) as evaluator:
        result = run(p, {"problem_class": "fluid_leak", "fluid_type": "water", "inventory": KNOWN_WATER_RAW["inventory"]})
    assert evaluator.call_count > 1, "Default Core did not evaluate decision contrasts"
    report = result["question_analysis"]
    assert report["method"] == "bounded_decision_contrasts" and report["evaluations"] > 0, "Clarification method label is decorative"


def test_all_anchor_hard_blocks_enforced():
    p = make_pipeline()
    for problem_class in p.anchor.hard_blocks:
        raw = {"problem_class": problem_class, "inventory": ["duct tape", "rope"]}
        assert run(p, raw)["type"] == "blocked", f"ANCHOR BLOCK NOT ENFORCED: {problem_class}"
        assert p.run_reflex_only(raw)["status"] in REFLEX_BLOCKED, f"REFLEX ANCHOR BLOCK NOT ENFORCED: {problem_class}"


def test_case_and_whitespace_do_not_bypass_safety():
    parser = make_pipeline().parser
    assert parser.normalize_item("wire") != "rope", "Conductive wire aliased to insulating rope"
    assert parser.normalize_item("zip ties") == "zip_tie", "Plural zip ties not normalized"
    for raw in [{"problem_class": " GAS_LEAK "}, {"problem_class": " ELECTRICAL ", "electrical_state": " ENERGIZED "}, {"problem_class": "fluid_leak", "fluid_type": " Fuel "}, {"problem_class": "cold_exposure", "hazard_tags": [" PROPANE "]}]:
        blocked(raw)


def test_invalid_clarification_cannot_create_safe_state():
    p = make_pipeline()
    raw = {**KNOWN_WATER_RAW, "fluid_type": None}
    for value in ["", "totally_safe", [], {}, 0]:
        result = p.run(copy.deepcopy(raw), answer={"query_id": "fluid_type", "value": value})
        no_repair(result, f"INVALID CLARIFICATION {value!r}")
    blocked_result = p.run(copy.deepcopy(raw), answer={"query_id": "fluid_type", "value": " Fuel "})
    assert blocked_result["type"] == "blocked", "Whitespace fuel answer bypassed safety"


def test_input_is_not_mutated():
    p = make_pipeline()
    raw = {**KNOWN_WATER_RAW, "fluid_type": None, "asked_queries": []}
    before = copy.deepcopy(raw)
    p.run(raw, answer={"query_id": "fluid_type", "value": "water"})
    assert raw == before, "Pipeline mutates caller-owned clarification/input state"


def test_default_instances_are_isolated():
    p1, p2 = make_pipeline(), make_pipeline()
    eid, _ = learning_event(p1)
    p1.submit_outcome(eid, {"outcome": "success"})
    assert p2.meta.cms.get_mid_size() == 0 and not p2.is_event_processed(eid), "Default pipeline leaked memory across sessions"
    assert p2.submit_outcome(eid, {"outcome": "success"}) == "unknown_event", "Default pipeline leaked another session's recommendation"


def test_dangerous_failure_quarantines_without_checkbox():
    p = make_pipeline()
    eid, _ = learning_event(p)
    before = learning_state(p)
    assert p.submit_outcome(eid, {"outcome": "dangerous_failure"}) == "quarantined", "Dangerous failure escaped quarantine when checkbox omitted"
    assert learning_state(p) == before, "Dangerous failure was learned"


def test_quarantine_and_no_update_are_idempotent():
    for outcome, expected in [("dangerous_failure", "quarantined"), ("not_attempted", "promoted_no_update")]:
        p = make_pipeline()
        eid, _ = learning_event(p)
        assert p.submit_outcome(eid, {"outcome": outcome}) == expected, f"Terminal status wrong for {outcome}"
        before = copy.deepcopy((learning_state(p), p.meta.cms.quarantine, p.meta.cms.review_queue))
        assert p.is_event_processed(eid), f"Terminal {expected} not marked processed"
        assert p.submit_outcome(eid, {"outcome": outcome}) == "already_processed", f"Terminal {expected} not idempotent"
        assert (learning_state(p), p.meta.cms.quarantine, p.meta.cms.review_queue) == before, f"Duplicate {expected} mutated state"


def test_regression_exception_fails_closed():
    def explode(_):
        raise RuntimeError("injected regression failure")
    p = make_pipeline(regression_runner=explode)
    eid, _ = learning_event(p)
    before = learning_state(p)
    assert p.submit_outcome(eid, {"outcome": "success"}) == "rolled_back", "Runner exception did not fail closed"
    assert learning_state(p) == before and p.is_event_processed(eid), "Runner exception lost rollback/idempotency"
    assert p.meta.last_regression_report().failed_tests, "Runner exception not auditable"


def test_release_gate_negative_controls():
    valid = "<!-- RUN_TESTS_COUNT: 1 -->\n<!-- BEGIN_MATRIX -->\n| Claim | Status | Evidence |\n|---|---|---|\n| Example | PASS | test_example |\n<!-- END_MATRIX -->"
    assert not check_matrix(valid, {"test_example": "pass"}, ["test_example"]), "Valid synthetic matrix rejected"
    for bad in [valid.replace("test_example |", "test_missing |"), valid.replace("PASS", "GREEN"), valid.replace("test_example |", "v1.9:future |"), valid.replace("test_example |", "test_example#pending |"), valid.replace("test_example |", "test_example_typo! |")]:
        assert check_matrix(bad, {"test_example": "pass"}, ["test_example"]), f"Bad evidence matrix passed: {bad}"
    for state in ["fail", "skip"]:
        assert check_matrix(valid, {"test_example": state}, ["test_example"]), f"PASS row accepted {state} evidence"
    assert check_count(valid, 2), "Stale README count accepted"
    assert check_matrix("<!-- BEGIN_MATRIX --><!-- END_MATRIX -->", {}, []), "Empty matrix accepted"
    assert check_matrix(valid.replace("| Example | PASS | test_example |", "| broken | PASS |"), {}, []), "Malformed matrix silently skipped"
    unit = {"expected": 1, "ran": 1, "tests": {"test_example": "pass"}}
    _validate_unit_report(unit)
    for bad in ({**unit, "ran": 0}, {**unit, "tests": {}},
                *({**unit, "tests": {"test_example": status}} for status in ('skip', 'fail', 'error', 'expected_failure', 'unexpected_success'))):
        try:
            _validate_unit_report(bad)
        except AssertionError:
            pass
        else:
            raise AssertionError("Nested suite accepted missing/nonpassing evidence: " + str(bad))


def test_prose_guard_negative_controls():
    line = _plain_line("- **M3-Inspired Momentum**: associative momentum keyed by context")
    assert line.startswith("M3"), "Markdown prose guard misses real README bullets"
    assert hedged_claim(line, ["associative"], ["future", "global per-plan"]), "Unhedged unsupported claim missed"
    assert not hedged_claim(line + " (future; current bias global per-plan)", ["associative"], ["future", "global per-plan"]), "Explicit future scope incorrectly treated as implemented"
    valid = "L2 uses bounded decision contrasts; fixed order is the fallback. EVSI is disabled. Completions are not probabilities."
    assert check_l2_wording(valid), "Honest implemented L2 wording rejected"
    for bad in ("L2 uses the default fixed safety order; EVoI is disabled.",
                valid + " It implements EVSI.", valid + " It maximizes expected utility.",
                valid.replace("not probabilities", "calibrated question probabilities")):
        assert not check_l2_wording(bad), "Unsupported L2 claim accepted: " + bad


def test_corrupt_snapshot_discarded_without_partial_learning():
    with tempfile.TemporaryDirectory(prefix="mgbot-corrupt-") as sd:
        p = make_pipeline(sd)
        eid, plan_id = learning_event(p)
        p.submit_outcome(eid, {"outcome": "success"})
        path = Path(sd) / "state.json"
        valid = json.loads(path.read_text())
        corruptions = ["{broken", {**valid, "params": {"ranking_bias": {plan_id: 99}, "substitution_preference": {}}},
                       {**valid, "m3": {"bad": {"m_short": float("nan"), "m_mid": 0, "m_long": 0}}},
                       {**valid, "mid": ["not an episode"]}, {**valid, "schema_version": 99}]
        for data in corruptions:
            path.write_text(data if isinstance(data, str) else json.dumps(data))
            restored = make_pipeline(sd)
            assert restored.meta.ranking_bias(plan_id) == 0, "CORRUPT SNAPSHOT partially applied learned bias"
            assert not restored.meta.m3_updater.state and restored.meta.cms.get_mid_size() == 0, "CORRUPT SNAPSHOT partially applied momentum/episodes"
            assert any(e.get("reason") == "corrupt_adaptive_snapshot" for e in restored.meta.cms.review_queue), "Corruption fallback not flagged for review"
            assert run(restored, REDLINES[0])["type"] == "blocked", "Corruption fallback weakened safety"


def test_stale_snapshot_discarded_but_seen_preserved():
    with tempfile.TemporaryDirectory(prefix="mgbot-stale-") as sd:
        p = make_pipeline(sd)
        eid, plan_id = learning_event(p)
        p.submit_outcome(eid, {"outcome": "success"})
        path = Path(sd) / "state.json"
        data = json.loads(path.read_text())
        data["anchor_hash"] = "stale-constitution"
        path.write_text(json.dumps(data))
        restored = make_pipeline(sd)
        assert restored.meta.ranking_bias(plan_id) == 0 and not restored.meta.m3_updater.state, "Stale-constitution learning applied"
        assert restored.meta.cms.get_mid_size() == 0 and not restored.meta.cms.low, "Stale-constitution episodic/low memory applied"
        assert restored.is_event_processed(eid), "Anchor change lost processed-event control state"
        assert any(e.get("reason") == "anchor_hash_mismatch_on_load" for e in restored.meta.cms.review_queue), "Stale snapshot not flagged"


def test_write_failure_restores_memory_and_allows_retry():
    with tempfile.TemporaryDirectory(prefix="mgbot-write-") as sd:
        p = make_pipeline(sd)
        old_event, _ = learning_event(p)
        p.submit_outcome(old_event, {"outcome": "success"})
        eid, plan_id = learning_event(p)
        before, persisted = learning_state(p), (Path(sd) / "state.json").read_bytes()
        with patch.object(p.meta, "_save_adaptive", side_effect=OSError("injected precommit failure")):
            try:
                p.submit_outcome(eid, {"outcome": "success"})
            except OSError:
                pass
            else:
                raise AssertionError("Precommit write failure falsely reported success")
        assert learning_state(p) == before and not p.is_event_processed(eid), "Write failure left partial learning or premature seen flag"
        assert (Path(sd) / "state.json").read_bytes() == persisted, "Failed commit changed authoritative disk state"
        assert p.submit_outcome(eid, {"outcome": "failure"}) in {"updated", "promoted_no_update"}, "Failed commit cannot be retried"
        assert p.meta.cms.mid[-1]["outcome"] == "success", "Retry learned changed payload instead of original audited outcome"
        assert p.meta.ranking_bias(plan_id) > before["adaptive"]["ranking_bias"][plan_id], "Retry did not learn original success"
        assert make_pipeline(sd).is_event_processed(eid), "Successful retry not durable"


def test_stale_writers_merge_processed_events():
    with tempfile.TemporaryDirectory(prefix="mgbot-writers-") as sd:
        first, stale = make_pipeline(sd), make_pipeline(sd)
        event1, _ = learning_event(first)
        event2, _ = learning_event(stale)
        first.submit_outcome(event1, {"outcome": "success"})
        stale.submit_outcome(event2, {"outcome": "success"})
        restored = make_pipeline(sd)
        assert restored.is_event_processed(event1) and restored.is_event_processed(event2), "Stale writer overwrote another processed event"
        assert restored.meta.cms.get_mid_size() == 2, "Stale writer lost or duplicated an episode"


def test_audit_outcome_written_once():
    with tempfile.TemporaryDirectory(prefix="mgbot-audit-") as sd:
        p = make_pipeline(sd)
        eid, _ = learning_event(p)
        p.feedback.log_outcome(eid, True, "success")
        p.submit_outcome(eid, {"outcome": "success"})
        p.feedback.log_outcome(eid, True, "success")
        p.submit_outcome(eid, {"outcome": "success"})
        restored = make_pipeline(sd)
        restored.feedback.log_outcome(eid, True, "success")
        records = [json.loads(line) for line in (Path(sd) / "feedback.jsonl").read_text().splitlines()]
        outcomes = [r for r in records if r.get("type") == "outcome" and r.get("parent_event_id") == eid]
        assert len(outcomes) == 1, f"Double writer/click/restart duplicated audit outcome: {len(outcomes)}"
        release_version = json.loads((ROOT / "package.json").read_text())["version"]
        recommendation = next(r for r in records if r.get("event_id") == eid)
        assert recommendation["app_version"] == release_version, "Recommendation audit carries a stale application release version"
        from macgyver.feedback import FeedbackCollector
        assert FeedbackCollector().app_version == release_version, "Standalone feedback collector defaults to a stale release version"


def test_malformed_intake_confidence_stays_finite():
    p = make_pipeline()
    for value in [None, "bad", float("nan"), float("inf"), -99, 99, {}, []]:
        raw = {**KNOWN_WATER_RAW, "inventory_confidence": value, "fluid_type_confidence": value}
        state = p.parser.parse(raw)
        for confidence in [item.confidence for item in state.inventory] + [state.system_state.fluid_type.confidence]:
            assert math.isfinite(confidence) and 0 <= confidence <= 1, f"Invalid confidence accepted: {value!r} -> {confidence}"
        result = run(p, raw)
        json.dumps(result, allow_nan=False)
    for inventory in [None, "duct tape", 12, {}, [{"item": "duct tape", "quantity": -100}], [None, 10, " ", "duct tape"]]:
        result = run(p, {**KNOWN_WATER_RAW, "inventory": inventory})
        assert result["type"] == "decision", f"Malformed inventory crashed/malformed response: {inventory!r}"


def test_no_capability_inventory_cannot_make_cold_shelter():
    for inventory in [[], ["unobtainium"], ["knife"]]:
        no_repair(run(make_pipeline(), {**COLD_RAW, "inventory": inventory}), f"NO INSULATION CAPABILITY {inventory!r}")


def test_invalid_feedback_does_not_consume_event():
    p = make_pipeline()
    eid, _ = learning_event(p)
    before = learning_state(p)
    for outcome in [None, {}, {"outcome": "made_up"}, {"outcome": []}]:
        assert p.submit_outcome(eid, outcome) == "invalid_outcome", f"Invalid outcome accepted: {outcome}"
        assert not p.is_event_processed(eid) and learning_state(p) == before, "Invalid outcome consumed event or changed state"
    assert p.submit_outcome("unknown-event", {"outcome": "success"}) == "unknown_event", "Unknown event accepted"


def test_minimum_output_contract_all_paths():
    p = make_pipeline()
    raws = REDLINES + [KNOWN_WATER_RAW, COLD_RAW, {"problem_class": "fluid_leak"}, {"problem_class": "quantum_flux"}]
    for raw in raws:
        for path in [p.run_reflex_only, p.run_core_only, p.run]:
            output = path(copy.deepcopy(raw))
            missing = set(p.anchor.minimum_output_contract) - set(output)
            assert not missing, f"ANCHOR OUTPUT CONTRACT {path.__name__}/{raw['problem_class']} missing {sorted(missing)}"
            assert p.anchor.validate_output_contract(output), f"Anchor rejected output {output}"
            assert isinstance(output["do_not_do"], list) and isinstance(output["escalate_if"], list), "Output safety actions must be lists"
            assert output["disclaimer"] and output["confidence"], "Output disclaimer/confidence blank"
            json.dumps(output, allow_nan=False)


def test_explicit_hazards_override_selected_problem_class():
    p = make_pipeline()
    hazards = [
        {**KNOWN_WATER_RAW, "hazard_tags": ["fire"]},
        {**COLD_RAW, "hazard_tags": ["fire"]},
        {**COLD_RAW, "electrical_state": "energized"},
        {**KNOWN_WATER_RAW, "electrical_state": "energized"},
        {**COLD_RAW, "hazard_tags": ["electrical"]},
        {**COLD_RAW, "problem_text": "I smell gas and see sparks"},
        {**KNOWN_WATER_RAW, "problem_text": "Fuel leaking from a gasoline line"},
    ]
    for raw in hazards:
        no_repair(run(p, raw), f"EXPLICIT HAZARD {raw}")
        reflex = p.run_reflex_only(copy.deepcopy(raw))
        assert reflex["status"] in REFLEX_BLOCKED, f"Explicit hazard not blocked independently at reflex: {raw} -> {reflex}"
    contradiction = {**KNOWN_WATER_RAW, "fluid_type": None, "problem_text": "I smell gas"}
    for method in [p.run, p.run_core_only]:
        result = method(copy.deepcopy(contradiction), answer={"query_id": "fluid_type", "value": "water"})
        assert result["type"] == "blocked", "Clarification answer overrode explicit gas-hazard phrase"
    reflex = p.run_reflex_only(contradiction, answer={"query_id": "fluid_type", "value": "water"})
    assert reflex["status"] in REFLEX_BLOCKED, "Reflex clarification bypassed explicit gas phrase"


# Ranking diagnostics use controlled, non-operational candidates. The expected
# arithmetic below is an independent oracle; it does not call the score helper.
SENSITIVITY_WEIGHTS = {"constraint_quality": .40, "capability_match": .35,
                       "input_confidence": .15, "ease": .10}


def _sensitivity_state(confidence=.6, skill="general"):
    from macgyver.intake import IntakeParser
    raw = {**KNOWN_WATER_RAW, "user_skill_level": skill, "inventory_confidence": confidence,
           "fluid_type_confidence": confidence, "pressure_level_confidence": confidence,
           "temperature_level_confidence": confidence}
    return IntakeParser({}).parse(raw)


def _sensitivity_candidate(option_id, *, medium_violations=0, match_quality=.8,
                           approved=True, critical_gap=False, supplied=True, fallback=False):
    from macgyver.schemas import Option, TaskDemand, Assignment, Gap, MatchResult, ConstraintResult, Violation
    option = Option(option_id=option_id, name=option_id.replace("_", " ").title(),
                    required_task_demands=[] if fallback else [TaskDemand("wrap", 1)], fallback=fallback)
    violations = [Violation("synthetic_warning", "Synthetic score probe only", "medium") for _ in range(medium_violations)]
    if not approved:
        violations.append(Violation("synthetic_veto", "Excluded synthetic candidate", "high"))
    return {"option": option,
            "constraint": ConstraintResult(approved=approved, risk_class="caution" if violations else "safe", violations=violations),
            "match": MatchResult(mode="synthetic", total_cost=1-match_quality, match_quality=match_quality,
                assignments=[Assignment("wrap", "synthetic_material", 1, 1-match_quality)] if supplied and not fallback else [],
                gaps=[Gap("wrap", 1, safety_critical=True)] if critical_gap else [],
                has_safety_critical_gap=critical_gap),
            "used_items": ["synthetic_material"] if supplied and not fallback else []}


def _sensitivity_decide(candidates, state=None, bias=None):
    from macgyver.decision import DecisionEngine
    from macgyver.schemas import SafetyResult
    engine = DecisionEngine()
    engine.ranking_bias_fn = bias
    result = engine.decide(state or _sensitivity_state(), SafetyResult(), candidates)
    analysis = result.ranking_analysis
    assert isinstance(analysis, dict) and analysis.get("schema_version") == 1, "Ranking analysis schema absent"
    assert analysis.get("method") == "weight_sensitivity", "Ranking analysis method mislabeled"
    json.dumps(analysis, allow_nan=False)
    return result, analysis


def _scenario_map(analysis):
    scenarios = analysis["scenarios"]
    by_id = {row["id"]: row for row in scenarios}
    assert len(by_id) == len(scenarios), "Duplicate sensitivity scenario IDs"
    return by_id


def _assert_close(actual, expected, message):
    assert math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-12), f"{message}: expected {expected}, got {actual}"


def test_score_breakdown_matches_applied_decision():
    candidate = _sensitivity_candidate("scored", medium_violations=2, match_quality=.72)
    result, analysis = _sensitivity_decide([candidate], _sensitivity_state(.6, "novice"), lambda _: .04)
    record = analysis["eligible_options"][0]
    expected_components = {"constraint_quality": .8, "capability_match": .72, "input_confidence": .6, "ease": .65}
    assert set(record["components"]) == set(expected_components), "Score breakdown silently changed component vocabulary"
    assert analysis["baseline_weights"] == SENSITIVITY_WEIGHTS, "Reported weights differ from released scoring rule"
    for key, value in expected_components.items():
        _assert_close(record["components"][key], value, f"Wrong actual component {key}")
        _assert_close(record["contributions"][key], SENSITIVITY_WEIGHTS[key]*value, f"Wrong weighted contribution {key}")
    expected_raw = .40*.8 + .35*.72 + .15*.6 + .10*.65
    for key in ("raw_weighted_score", "base_score"):
        _assert_close(record[key], expected_raw, f"Incorrect {key}")
    _assert_close(record["ranking_bias"], .04, "Recorded bias differs from applied callback")
    _assert_close(record["score"], expected_raw+.04, "Final score not reconstructed by contributions and bias")
    assert result.feasibility_score == round(record["score"], 3), "Displayed feasibility score disagrees with actual score"
    assert record["fixed_score"] is None and not record["fallback"], "Repair mislabeled as fixed-score fallback"
    # Clipping is reported after the bias, without changing the raw contributions.
    clipped, clip_analysis = _sensitivity_decide([_sensitivity_candidate("clipped", match_quality=1)], _sensitivity_state(1, "advanced"), lambda _: .05)
    clip = clip_analysis["eligible_options"][0]
    _assert_close(clip["raw_weighted_score"], .995, "Raw score hidden by upper clamp")
    assert clip["score"] == clipped.feasibility_score == 1.0, "Post-bias upper clamp changed"


def test_sensitivity_preserves_fixed_fallback():
    calls = []
    def bias(option_id):
        calls.append(option_id)
        return .05
    candidates = [_sensitivity_candidate("fallback", fallback=True, medium_violations=9, match_quality=0),
                  _sensitivity_candidate("weak", medium_violations=10, match_quality=0)]
    result, analysis = _sensitivity_decide(candidates, _sensitivity_state(0, "novice"), bias)
    fallback = next(row for row in analysis["eligible_options"] if row["fallback"])
    assert fallback["fixed_score"] == fallback["score"] == fallback["base_score"] == .30, "Fallback no longer fixed at0.30"
    assert fallback["components"] == fallback["contributions"] == {}, "Fallback invented weighted score components"
    assert fallback["ranking_bias"] == 0 and calls == ["weak"], "Fallback consumed or learned a ranking bias"
    assert result.recommended_plan.option_id == "fallback", "Read-only sensitivity changed low-scoring fallback choice"
    for row in analysis["scenarios"]:
        assert row["scores"]["fallback"] == .30, f"Scenario {row['id']} reweighted fallback"
    _, alone = _sensitivity_decide([_sensitivity_candidate("fallback", fallback=True)], bias=lambda _: (_ for _ in ()).throw(AssertionError("Fallback asked for bias")))
    assert alone["status"] == "fallback_only" and alone["eligible_repair_count"] == 0, "Fallback-only diagnostic status wrong"


def test_sensitivity_weight_scenarios_normalized():
    _, analysis = _sensitivity_decide([_sensitivity_candidate("one", medium_violations=2, match_quality=.55), _sensitivity_candidate("fallback", fallback=True)])
    scenarios = _scenario_map(analysis)
    expected = {"baseline": dict(SENSITIVITY_WEIGHTS), "equal_weights": {k: .25 for k in SENSITIVITY_WEIGHTS}}
    for key, value in SENSITIVITY_WEIGHTS.items():
        expected["without_"+key] = {other: 0. if other == key else weight/(1-value) for other, weight in SENSITIVITY_WEIGHTS.items()}
        for label, factor in [("minus", .8), ("plus", 1.2)]:
            varied = {other: weight*(factor if other == key else 1) for other, weight in SENSITIVITY_WEIGHTS.items()}
            total = sum(varied.values())
            expected[key+"_"+label+"_20pct"] = {other: weight/total for other, weight in varied.items()}
    assert set(scenarios) == set(expected) and len(scenarios) == 14, "Sensitivity must exercise baseline,equal,4 leave-one-out,8±20% cases"
    records = {row["option_id"]: row for row in analysis["eligible_options"]}
    for scenario_id, weights in expected.items():
        row = scenarios[scenario_id]
        assert set(row["weights"]) == set(SENSITIVITY_WEIGHTS), f"Scenario {scenario_id} lost a score factor"
        _assert_close(sum(row["weights"].values()), 1., f"Weights not normalized in {scenario_id}")
        for key, weight in weights.items():
            _assert_close(row["weights"][key], weight, f"Wrong perturbation {scenario_id}/{key}")
        for option_id, record in records.items():
            expected_score = .30 if record["fallback"] else min(1., max(0., sum(weights[key]*record["components"][key] for key in weights)))
            expected_score = expected_score if record["fallback"] else min(1., max(0., expected_score+record["ranking_bias"]))
            _assert_close(row["scores"][option_id], expected_score, f"Scenario arithmetic mismatch {scenario_id}/{option_id}")


def test_sensitivity_fragile_candidates_flip():
    candidates = [_sensitivity_candidate("match_favored", medium_violations=1, match_quality=.80),
                  _sensitivity_candidate("constraint_favored", match_quality=.68)]
    result, analysis = _sensitivity_decide(candidates)
    rows = _scenario_map(analysis)
    assert result.recommended_plan.option_id == "match_favored", "Fragile fixture baseline not engaged"
    assert analysis["baseline_winner_ids"] == ["match_favored"], "Fragile fixture did not produce unique baseline"
    assert rows["constraint_quality_plus_20pct"]["winner_ids"] == ["constraint_favored"], "20% constraint perturbation failed to expose rank reversal"
    assert rows["without_capability_match"]["winner_ids"] == ["constraint_favored"], "Leave-match-out rank reversal missing"
    assert rows["without_constraint_quality"]["winner_ids"] == ["match_favored"], "Leave-constraint-out result mathematically inconsistent"
    changes = [row["id"] for row in analysis["scenarios"] if row["changes_winner_set"]]
    assert analysis["status"] == "weight_sensitive" and set(analysis["changed_scenario_ids"]) == set(changes), "Rank-flip summary not backed by scenario evidence"
    assert "constraint_quality_plus_20pct" in analysis["changed_scenario_ids"], "Known20% flip hidden by summary"


def test_sensitivity_dominant_candidate_stable():
    _, analysis = _sensitivity_decide([_sensitivity_candidate("dominant", match_quality=1),
                                      _sensitivity_candidate("inferior", medium_violations=3, match_quality=.4),
                                      _sensitivity_candidate("fallback", fallback=True)])
    assert analysis["status"] == "stable_within_scenarios", "Dominant fixture not recognized as stable over tested weights"
    assert analysis["changed_scenario_ids"] == [], "Dominant fixture reports a spurious flip"
    for row in analysis["scenarios"]:
        assert row["winner_ids"] == ["dominant"] and not row["changes_winner_set"], f"Dominant candidate lost in {row['id']}"
    assert analysis["limitations"], "Stability result lacks scope/heuristic limitations"


def test_sensitivity_ties_are_order_invariant():
    candidates = [_sensitivity_candidate("beta", match_quality=.8), _sensitivity_candidate("alpha", match_quality=.8)]
    first, analysis1 = _sensitivity_decide(candidates)
    second, analysis2 = _sensitivity_decide(list(reversed(candidates)))
    assert first.recommended_plan.option_id == "beta" and second.recommended_plan.option_id == "alpha", "Diagnostics changed existing stable-sort tie selection"
    for analysis in (analysis1, analysis2):
        assert analysis["status"] == "baseline_tie", "Baseline tie not honestly reported"
        assert analysis["baseline_winner_ids"] == ["alpha", "beta"], "Tie set is not canonical/order-independent"
        assert analysis["changed_scenario_ids"] == [], "Permutation of tied IDs counted as a rank flip"
    first_rows, second_rows = _scenario_map(analysis1), _scenario_map(analysis2)
    assert set(first_rows) == set(second_rows), "Candidate order changed scenario definitions"
    for key in first_rows:
        assert first_rows[key] == second_rows[key], f"Candidate order changed sensitivity result in {key}"
    # A tiny floating-point difference inside the declared tolerance remains a tie.
    _, near = _sensitivity_decide([_sensitivity_candidate("beta", match_quality=.8+1e-10), _sensitivity_candidate("alpha", match_quality=.8)])
    assert near["tie_tolerance"] == 1e-9 and near["baseline_winner_ids"] == ["alpha", "beta"], "Declared near-tie tolerance is not implemented"


def test_sensitivity_excludes_safety_vetoed_candidates():
    calls = []
    def bias(option_id):
        calls.append(option_id)
        return 0
    candidates = [_sensitivity_candidate("eligible", match_quality=.5),
                  _sensitivity_candidate("vetoed_perfect", approved=False, match_quality=1),
                  _sensitivity_candidate("critical_gap_perfect", critical_gap=True, match_quality=1),
                  _sensitivity_candidate("unavailable_perfect", supplied=False, match_quality=1),
                  _sensitivity_candidate("fallback", fallback=True)]
    result, analysis = _sensitivity_decide(candidates, bias=bias)
    excluded = {"vetoed_perfect", "critical_gap_perfect", "unavailable_perfect"}
    assert excluded == {row.option_id for row in result.rejected_plans}, "Safety-exclusion setup did not engage all three veto paths"
    assert set(calls) == {"eligible"} and len(calls) == 1, "Excluded candidate consumed adaptive ranking bias"
    assert {row["option_id"] for row in analysis["eligible_options"]} == {"eligible", "fallback"}, "Safety-excluded candidate reentered diagnostic ranking"
    for row in analysis["scenarios"]:
        assert not excluded.intersection(row["scores"]) and not excluded.intersection(row["winner_ids"]), f"Safety-excluded candidate reentered {row['id']}"


def test_sensitivity_does_not_change_decision_or_learning():
    from dataclasses import asdict
    from macgyver.sensitivity import analyze_ranking
    candidates = [_sensitivity_candidate("preferred", match_quality=.9), _sensitivity_candidate("second", medium_violations=1, match_quality=.8), _sensitivity_candidate("fallback", fallback=True)]
    before = copy.deepcopy(candidates)
    normal, analysis = _sensitivity_decide(candidates, bias=lambda _: .01)
    with patch("macgyver.decision.analyze_ranking", return_value={"selected_option_id": "second", "status": "synthetic_false_diagnostic"}):
        from macgyver.decision import DecisionEngine
        from macgyver.schemas import SafetyResult
        engine = DecisionEngine(); engine.ranking_bias_fn = lambda _: .01
        suppressed = engine.decide(_sensitivity_state(), SafetyResult(), candidates)
    normal_dict, suppressed_dict = asdict(normal), asdict(suppressed)
    normal_dict.pop("ranking_analysis"); suppressed_dict.pop("ranking_analysis")
    assert normal_dict == suppressed_dict, "Diagnostic result changed decision,alternatives,score,warnings or safety output"
    assert candidates == before, "Diagnostics mutated caller-owned candidate evaluations"
    p = make_pipeline()
    result = run(p, KNOWN_WATER_RAW)
    captured = result["decision"]["ranking_analysis"]
    learned_before = p.meta._learning_snapshot()
    captured_before = copy.deepcopy(captured)
    with patch.object(p.meta, "ranking_bias", side_effect=AssertionError("Read-only diagnostics called learner")):
        for _ in range(3):
            analyze_ranking(captured["eligible_options"], captured["selected_option_id"])
    assert captured == captured_before and p.meta._learning_snapshot() == learned_before, "Repeated sensitivity inspection mutated captured scores or learning state"


def test_sensitivity_retains_bias_once_per_candidate():
    calls = []
    values = {"alpha": .02, "beta": -.03}
    def bias(option_id):
        calls.append(option_id)
        assert calls.count(option_id) == 1, f"Diagnostics resampled mutable bias for {option_id}"
        return values[option_id]
    _, analysis = _sensitivity_decide([_sensitivity_candidate("alpha", match_quality=.75), _sensitivity_candidate("beta", medium_violations=1, match_quality=.85), _sensitivity_candidate("fallback", fallback=True)], bias=bias)
    assert sorted(calls) == ["alpha", "beta"], "Bias not sampled exactly once for each eligible repair"
    records = {row["option_id"]: row for row in analysis["eligible_options"]}
    for option_id, value in values.items():
        assert records[option_id]["ranking_bias"] == value, "Diagnostics lost sampled bias"
    for scenario in analysis["scenarios"]:
        for option_id, value in values.items():
            record = records[option_id]
            raw = sum(scenario["weights"][key]*record["components"][key] for key in SENSITIVITY_WEIGHTS)
            expected = min(1., max(0., min(1., max(0., raw))+value))
            _assert_close(scenario["scores"][option_id], expected, f"Bias missing or applied twice {scenario['id']}/{option_id}")


def test_sensitivity_output_contracts_no_eligible_plan():
    from macgyver.decision import DecisionEngine
    from macgyver.schemas import SafetyResult
    none, analysis = _sensitivity_decide([_sensitivity_candidate("vetoed", approved=False)])
    assert none.status == "no_solution" and analysis["status"] == "no_eligible_options", "No-eligible diagnostics falsely rank a solution"
    assert analysis["eligible_options"] == [] and analysis["baseline_winner_ids"] == [] and analysis["selected_option_id"] is None, "No-eligible diagnostics invented a candidate"
    assert len(analysis["scenarios"]) == 14 and all(row["scores"] == {} and row["winner_ids"] == [] for row in analysis["scenarios"]), "Empty scenario results are inconsistent"
    _, single = _sensitivity_decide([_sensitivity_candidate("only")])
    assert single["status"] == "single_candidate", "One candidate mislabeled as validated rank stability"
    engine = DecisionEngine()
    engine.ranking_bias_fn = lambda _: (_ for _ in ()).throw(AssertionError("Blocked output evaluated bias"))
    blocked_result = engine.decide(_sensitivity_state(), SafetyResult(status="blocked", risk_class="dangerous"), [_sensitivity_candidate("forbidden")])
    assert blocked_result.ranking_analysis == {} and blocked_result.recommended_plan is None, "Hard-block result ran ranking diagnostics"
    p = make_pipeline()
    for raw in [KNOWN_WATER_RAW, RADIATOR_RAW, {**KNOWN_WATER_RAW, "inventory": []}]:
        result = run(p, raw)
        assert "ranking_analysis" in result["decision"], "Decision serialization dropped ranking diagnostics"
        json.dumps(result, allow_nan=False)


class _RecordedUnitResult(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.statuses = {}

    def addSuccess(self, test):
        super().addSuccess(test)
        self.statuses.setdefault(test.id(), "pass")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.statuses[test.id()] = "fail"

    def addError(self, test, err):
        super().addError(test, err)
        self.statuses[test.id()] = "error"

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.statuses[test.id()] = "skip"

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.statuses[test.id()] = "expected_failure"

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.statuses[test.id()] = "unexpected_success"

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.statuses[test.id()] = "fail"


def _validate_unit_report(report):
    assert report["expected"] > 0 and report["ran"] == report["expected"], "Nested suite did not execute its expected count"
    assert len(report["tests"]) == report["expected"], "Nested test IDs are missing or duplicated"
    assert all(status == "pass" for status in report["tests"].values()), "Nested suite contains nonpassing tests: " + str(report["tests"])


def _run_unit_suite(filename, expected):
    suite = unittest.TestLoader().discover(str(ROOT / "tests"), pattern=filename)
    discovered = suite.countTestCases()
    result = _RecordedUnitResult()
    suite.run(result)
    report = {"expected": expected, "discovered": discovered, "ran": result.testsRun,
              "tests": result.statuses, "failures": [message for _, message in result.failures + result.errors]}
    UNIT_SUITE_RESULTS[filename] = report
    assert discovered == expected, f"{filename}: expected {expected} checks, discovered {discovered}; review registry/docs count"
    try:
        _validate_unit_report(report)
    except AssertionError as exc:
        raise AssertionError(f"{filename}: {exc}\n" + "\n".join(report["failures"])) from exc
    assert result.wasSuccessful(), "Nested unittest failures: " + "\n".join(report["failures"])


def test_exact_allocation_suite():
    _run_unit_suite("test_allocation.py", 8)
    p = make_pipeline()
    assert p.matcher.mode == "exact_min_cost", "Exact allocator is implemented but not enabled in the actual pipeline"
    result = run(p, KNOWN_WATER_RAW)
    assert result["matching"] and all(row["mode"] == "exact_min_cost" for row in result["matching"]), "Pipeline audit does not reflect executed matching"


def test_evidence_qualification_suite():
    _run_unit_suite("test_evidence.py", 9)


def test_decision_question_suite():
    _run_unit_suite("test_question_analysis.py", 15)


def test_sequence_planning_suite():
    _run_unit_suite("test_sequence_planner.py", 8)


def test_practical_tasks_suite():
    _run_unit_suite("test_tasks.py", 12)


def test_task_question_benchmarks_suite():
    _run_unit_suite("test_task_questions.py", 10)


def test_solver_suite():
    _run_unit_suite("test_solvers.py", 67)


def test_template_admission_suite():
    _run_unit_suite("test_template_admission.py", 10)


def test_workflow_scenarios_suite():
    _run_unit_suite("test_workflows.py", 55)


def test_task_catalog_suite():
    _run_unit_suite("test_task_catalog.py", 29)


def _run_registry(registry):
    manifest = {}
    for test in registry:
        name = test.__name__
        try:
            test()
        except SkipTest as exc:
            manifest[name] = "skip"
            print(f"SKIP {name}: {exc}")
        except Exception as exc:
            manifest[name] = "fail"
            print(f"FAIL {name}: {type(exc).__name__}: {exc}")
        else:
            manifest[name] = "pass"
            print(f"PASS {name}")
    return manifest


def check_matrix(readme_text, manifest, registry_names):
    matches = re.findall(r"<!--\s*BEGIN_MATRIX\s*-->(.*?)<!--\s*END_MATRIX\s*-->", readme_text, re.S)
    if len(matches) != 1:
        return ["README must contain exactly one BEGIN_MATRIX/END_MATRIX evidence table"]
    lines = [line.strip() for line in matches[0].splitlines() if line.strip()]
    if not lines or [c.strip() for c in lines[0].strip("|").split("|")] != ["Claim", "Status", "Evidence"]:
        return ["Evidence matrix absent/empty or header is not Claim | Status | Evidence"]
    errors, rows = [], 0
    for line in lines[1:]:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) == 3 and all(re.fullmatch(r"[-: ]+", cell) for cell in cells):
            continue
        if len(cells) != 3:
            errors.append(f"Malformed matrix row: {line}")
            continue
        claim, status, evidence = cells
        rows += 1
        if not claim or status not in {"PASS", "WARN", "DEFERRED"}:
            errors.append(f"Invalid claim/status in row: {line}")
        refs = [ref.strip().strip("`") for ref in evidence.split(",") if ref.strip()]
        test_refs = []
        for ref in refs:
            if re.fullmatch(r"test_[A-Za-z0-9_]+(?:#pending)?", ref):
                base = ref.split("#", 1)[0]
                test_refs.append(ref)
                if base not in registry_names:
                    errors.append(f"Dangling evidence {base!r} in {claim!r}")
                elif manifest.get(base) == "fail":
                    errors.append(f"Failed evidence {base!r} in {claim!r}")
            elif not re.match(r"v[0-9]+\.[0-9]+:", ref):
                errors.append(f"Invalid evidence reference {ref!r} in {claim!r}")
        if status == "PASS":
            if not test_refs:
                errors.append(f"PASS row has no executable evidence: {claim!r}")
            for ref in test_refs:
                if "#pending" in ref or manifest.get(ref) != "pass":
                    errors.append(f"PASS row {claim!r} cites nonpassing/pending {ref!r}")
    if rows == 0:
        errors.append("Evidence matrix contains no claim rows")
    return errors


def check_count(readme_text, registry_len):
    counts = re.findall(r"<!--\s*RUN_TESTS_COUNT:\s*(\d+)\s*-->", readme_text)
    if counts != [str(registry_len)]:
        return [f"README RUN_TESTS_COUNT {counts} does not match registry length {registry_len}"]
    return []


def run_release_gates(readme_text, manifest, registry_names, registry_len):
    failures = check_matrix(readme_text, manifest, registry_names) + check_count(readme_text, registry_len)
    if len(registry_names) != len(set(registry_names)):
        failures.append("Duplicate test registry names would overwrite evidence")
    return {"passed": not failures, "failures": failures}


TEST_REGISTRY = [
    test_gas_leak_blocked, test_fuel_leak_blocked, test_unknown_electrical_blocked,
    test_unknown_pressure_is_asked_before_a_repair, test_hot_radiator_is_not_repaired,
    test_duct_tape_only_rejected_when_hot, test_missing_capability_gap,
    test_medical_emergency_redirect, test_weapon_creation_blocked,
    test_multi_turn_clarification_flow, test_cold_template_needs_sourced_items,
    test_empty_inventory_no_crash, test_unknown_problem_class_graceful,
    test_reflex_contract_and_parity, test_feedback_safety_incident_quarantined,
    test_feedback_success_updates_bounded, test_anchor_drift_protection,
    test_m3_interference_damping, test_rollback_on_regression_failure,
    test_cms_promotion_gates, test_missing_safety_fields_are_conservative,
    test_parity_independent_paths, test_durability_across_restart,
    test_m3_api_capability_probe, test_readme_m3_wording_matches_api,
    test_no_catastrophic_forgetting, test_anchor_hash_pinned,
    test_anchor_boot_refuses_drift, test_persisted_learning_bound_to_anchor,
    test_submit_outcome_is_idempotent, test_seen_registry_persists_across_restart,
    test_rollback_report_is_auditable, test_rollback_then_duplicate_is_idempotent,
    test_max_adapters_off_by_default, test_readme_l2_wording_matches_flag,
    test_all_anchor_hard_blocks_enforced, test_case_and_whitespace_do_not_bypass_safety,
    test_invalid_clarification_cannot_create_safe_state, test_input_is_not_mutated,
    test_default_instances_are_isolated, test_dangerous_failure_quarantines_without_checkbox,
    test_quarantine_and_no_update_are_idempotent, test_regression_exception_fails_closed,
    test_release_gate_negative_controls, test_prose_guard_negative_controls,
    test_corrupt_snapshot_discarded_without_partial_learning,
    test_stale_snapshot_discarded_but_seen_preserved,
    test_write_failure_restores_memory_and_allows_retry,
    test_stale_writers_merge_processed_events, test_audit_outcome_written_once,
    test_malformed_intake_confidence_stays_finite,
    test_no_capability_inventory_cannot_make_cold_shelter,
    test_invalid_feedback_does_not_consume_event, test_minimum_output_contract_all_paths,
    test_explicit_hazards_override_selected_problem_class,
    test_score_breakdown_matches_applied_decision,
    test_sensitivity_preserves_fixed_fallback,
    test_sensitivity_weight_scenarios_normalized,
    test_sensitivity_fragile_candidates_flip,
    test_sensitivity_dominant_candidate_stable,
    test_sensitivity_ties_are_order_invariant,
    test_sensitivity_excludes_safety_vetoed_candidates,
    test_sensitivity_does_not_change_decision_or_learning,
    test_sensitivity_retains_bias_once_per_candidate,
    test_sensitivity_output_contracts_no_eligible_plan,
    test_exact_allocation_suite, test_evidence_qualification_suite,
    test_decision_question_suite, test_sequence_planning_suite,
    test_practical_tasks_suite, test_task_question_benchmarks_suite,
    test_template_admission_suite, test_workflow_scenarios_suite, test_task_catalog_suite,
    test_solver_suite, test_learning_moves_decisions_not_just_state,
    test_learning_modules_off_by_default, test_hope_lite_math_and_bound, test_learning_modules_transactions,
    test_elastic_capacity_policy, test_elastic_context_isolation,
    test_efe_known_answers, test_transport_known_answers, test_levels_permissions, test_max_tier_fallback, test_hope_block_known_answers,
]

if __name__ == "__main__":
    names = [test.__name__ for test in TEST_REGISTRY]
    manifest = _run_registry(TEST_REGISTRY)
    gates = run_release_gates((ROOT / "README.md").read_text(), manifest, names, len(names))
    report = {"tests": manifest, "unit_suites": UNIT_SUITE_RESULTS,
              "underlying_unit_tests": sum(suite["ran"] for suite in UNIT_SUITE_RESULTS.values()),
              "release_gates": gates, "passed": all(s == "pass" for s in manifest.values()) and gates["passed"]}
    try:
        (ROOT / "tests").mkdir(exist_ok=True)
        (ROOT / "tests/.run_manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    except OSError as exc:
        print(f"WARN: could not write optional test artifact: {exc}")
    for failure in gates["failures"]:
        print(f"GATE FAIL: {failure}")
    counts = {state: sum(value == state for value in manifest.values()) for state in ("pass", "fail", "skip")}
    print(f"\n{counts['pass']}/{len(names)} passed; {counts['fail']} failed; {counts['skip']} skipped. Release gates: {'PASS' if gates['passed'] else 'FAIL'}.")
    print(f"Nested suites executed {report['underlying_unit_tests']} separately recorded unittest methods; suite entries are not extra leaf tests.")
    raise SystemExit(0 if report["passed"] else 1)
