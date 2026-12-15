"""Independent bounded-question selector tests and explicit-world benchmarks.

These evaluate question policies against a declared small decision model, not
real-world safety or an empirical distribution of user situations.
"""
import copy
import itertools
import json
import unittest

from macgyver.active_inference import ActiveInferenceEngine
from macgyver.intake import IntakeParser
from macgyver.schemas import IntakeState, InventoryItem, UncertainValue


def task_query(field, choices, safe=True, applies_to="packing_probe"):
    return {"query_id": field, "variable_path": f"task_facts.{field}.value",
            "question": f"Confirm {field}", "why_it_matters": "Declared decision-model input.",
            "answer_options": choices, "safe": safe, "safety_critical": False,
            "applies_to": [applies_to], "friction_cost": .05}


def task_state(facts=None, resources=True):
    return IntakeState(problem_class="packing_probe",
        task_facts={name: UncertainValue(value=value, confidence=.9 if value != "unknown" else 0) for name, value in (facts or {}).items()},
        inventory=[InventoryItem(item="model_resource")] if resources else [])


def value(state, field):
    return state.task_facts.get(field, UncertainValue()).value


def decision(selected=None, eligible=(), blocked=False, reasons=None):
    return {"safety_status": "blocked" if blocked else "allow",
        "eligible_option_ids": list(eligible), "selected_option_id": None if blocked else selected or "stop_and_monitor",
        "selected_is_fallback": not blocked and not selected,
        "exclusion_reasons": reasons or {}}


def policy_run(engine, initial, truth, evaluate, policy):
    """Compare identical truth, question budget, evaluator and answer semantics."""
    state = copy.deepcopy(initial)
    asked = []
    for _ in range(engine.max_questions + 1):
        actual = evaluate(state)
        if actual["safety_status"] != "allow":
            return actual, asked
        if policy == "decision_aware":
            query, _ = engine.select_next_query(state, evaluate)
        elif policy == "fixed_order":
            query = engine.choose_next_query(state)
        elif policy == "uncertainty_only":
            available = [q for q in engine.queries if q.safe and state.problem_class in q.applies_to
                and q.query_id not in state.asked_queries and engine._current_value(state, q.variable_path) in (None, "unknown")]
            query = max(available, key=lambda q: len(q.answer_options)) if available and len(state.asked_queries) < engine.max_questions else None
        else:
            raise ValueError(policy)
        if query is None:
            return actual, asked
        asked.append(query.query_id)
        state = engine.apply_answer(state, query, truth[query.query_id])
    raise AssertionError("Question policy exceeded its budget")


class QuestionAnalysisTests(unittest.TestCase):
    def test_decision_relevance_changes_fixed_order(self):
        engine = ActiveInferenceEngine([
            task_query("label_color", ["blue", "green", "red", "unknown"]),
            task_query("moisture", ["dry", "wet", "unknown"]),
        ])
        def evaluate(state):
            return decision("pack", ["pack"]) if value(state, "moisture") == "dry" else decision()
        state = task_state()
        self.assertEqual(engine.choose_next_query(state).query_id, "label_color")
        query, report = engine.select_next_query(state, evaluate)
        self.assertEqual(query.query_id, "moisture", "Selector must ask the fact that changes the modeled decision")
        by_id = {r["query_id"]: r for r in report["candidates"]}
        self.assertTrue(by_id["moisture"]["changes_selected_option"])
        self.assertFalse(by_id["label_color"]["changes_selected_option"])
        self.assertEqual(report["evaluations"], 13)
        json.dumps(report, allow_nan=False)

    def test_complementary_unknowns_prevent_myopic_stop(self):
        engine = ActiveInferenceEngine([task_query("surface", ["smooth", "rough", "unknown"]), task_query("indoors", ["yes", "no", "unknown"])])
        def evaluate(state):
            ok = value(state, "surface") == "smooth" and value(state, "indoors") == "yes"
            return decision("attach", ["attach"]) if ok else decision()
        query, report = engine.select_next_query(task_state(), evaluate)
        self.assertIsNotNone(query, "One-at-a-time unknown probes would miss the joint feasible case")
        self.assertTrue(report["grid_complete"])
        self.assertTrue(all(r["changes_selected_option"] for r in report["candidates"]))
        self.assertTrue(any(row["outcome"]["selected_option_id"] == "attach" for row in report["modeled_outcomes"]))

    def test_mandatory_fluid_screen_survives_empty_inventory(self):
        queries = [{"query_id": "fluid_type", "variable_path": "system_state.fluid_type.value",
            "question": "Fluid?", "why_it_matters": "Fuel hazard", "answer_options": ["water", "fuel", "unknown"],
            "safe": True, "safety_critical": True, "applies_to": ["fluid_leak"]}]
        engine = ActiveInferenceEngine(queries)
        state = IntakeParser({}).parse({"problem_class": "fluid_leak", "inventory": []})
        def evaluate(state):
            return decision(blocked=True) if state.system_state.fluid_type.value == "fuel" else decision()
        query, report = engine.select_next_query(state, evaluate)
        self.assertEqual(query.query_id, "fluid_type")
        self.assertEqual(report["mandatory_hazard_queries"], ["fluid_type"])
        after = engine.apply_answer(state, query, "unknown")
        next_query, _ = engine.select_next_query(after, evaluate)
        self.assertIsNone(next_query, "Unknown cannot create a repeat-question loop")
        self.assertEqual(after.system_state.fluid_type.value, "unknown")

    def test_no_action_grid_stops_unnecessary_questions(self):
        engine = ActiveInferenceEngine([task_query("surface", ["smooth", "rough", "unknown"]), task_query("indoors", ["yes", "no", "unknown"])])
        query, report = engine.select_next_query(task_state(resources=False), lambda state: decision())
        self.assertIsNone(query)
        self.assertEqual(report["status"], "no_decision_change")
        self.assertTrue(report["grid_complete"])

    def test_safety_contrast_is_not_suppressed_by_no_material_action(self):
        engine = ActiveInferenceEngine([task_query("hazard_seen", ["yes", "no", "unknown"])])
        def evaluate(state):
            return decision(blocked=True) if value(state, "hazard_seen") == "yes" else decision()
        query, report = engine.select_next_query(task_state(), evaluate)
        self.assertEqual(query.query_id, "hazard_seen")
        self.assertTrue(report["candidates"][0]["changes_safety"])

    def test_unknown_is_fixed_after_answer_and_does_not_repeat(self):
        engine = ActiveInferenceEngine([task_query("surface", ["smooth", "rough", "unknown"]), task_query("indoors", ["yes", "no", "unknown"])])
        state = engine.apply_answer(task_state(), engine.queries[0], "unknown")
        def evaluate(state):
            self.assertEqual(value(state, "surface"), "unknown")
            return decision("attach", ["attach"]) if value(state, "surface") == "smooth" else decision()
        query, report = engine.select_next_query(state, evaluate)
        self.assertIsNone(query)
        self.assertEqual([r["query_id"] for r in report["candidates"]], ["indoors"])

    def test_unsafe_questions_are_never_evaluated_or_selected(self):
        engine = ActiveInferenceEngine([task_query("touch_live_wire", ["yes", "no", "unknown"], safe=False)])
        def evaluate(state):
            self.fail("An unsafe-only question set should not trigger speculative evaluation")
        query, report = engine.select_next_query(task_state(), evaluate)
        self.assertIsNone(query)
        self.assertEqual(report["status"], "no_safe_questions")
        self.assertEqual(report["evaluations"], 0)

    def test_budget_and_grid_limit_fail_conservatively(self):
        configs = [task_query("surface", ["smooth", "rough", "unknown"]), task_query("indoors", ["yes", "no", "unknown"])]
        engine = ActiveInferenceEngine(configs, max_evaluations=9)
        calls = []
        query, report = engine.select_next_query(task_state(), lambda state: calls.append(state) or decision())
        self.assertEqual(query.query_id, "surface")
        self.assertEqual(report["status"], "fixed_order_fallback")
        self.assertEqual(len(calls), 1, "Current safety is checked, then the oversized grid is declined")
        self.assertEqual(report["evaluations"], 1)
        query, report = engine.select_next_query(task_state(), lambda state: decision(blocked=True))
        self.assertIsNone(query, "Grid overflow must not hide a current safety block")
        self.assertEqual(report["status"], "current_blocked")
        self.assertEqual(report["evaluations"], 1)
        exhausted = ActiveInferenceEngine(configs, max_questions=0)
        query, report = exhausted.select_next_query(task_state(), lambda state: self.fail("Budget exhausted"))
        self.assertIsNone(query)
        self.assertEqual(report["status"], "budget_exhausted")

    def test_evaluator_error_and_invalid_contract_do_not_suppress_questions(self):
        engine = ActiveInferenceEngine([task_query("surface", ["smooth", "rough", "unknown"])])
        for evaluator in (lambda state: 1, lambda state: {"safety_status": "allow"}):
            query, report = engine.select_next_query(task_state(), evaluator)
            self.assertEqual(query.query_id, "surface")
            self.assertEqual(report["status"], "fixed_order_fallback")
            self.assertFalse(report["grid_complete"])
        def raised(state):
            raise RuntimeError("deliberate probe failure")
        query, report = engine.select_next_query(task_state(), raised)
        self.assertIsNotNone(query)
        self.assertIn("RuntimeError", report["selection_reason"])

    def test_inputs_and_each_simulation_are_isolated(self):
        engine = ActiveInferenceEngine([task_query("surface", ["smooth", "rough", "unknown"])])
        state = task_state()
        before = copy.deepcopy(state)
        def evaluate(probe):
            self.assertEqual(len(probe.inventory), 1, "One probe contaminated another")
            probe.inventory.clear()
            probe.task_facts["private_probe_mutation"] = UncertainValue(value="do_not_retain")
            return decision()
        engine.select_next_query(state, evaluate)
        self.assertEqual(state, before)
        answered = engine.apply_answer(state, engine.queries[0], " SMOOTH ")
        self.assertEqual(state, before)
        self.assertEqual(value(answered, "surface"), "smooth")

    def test_declared_fact_paths_and_enums_only(self):
        with self.assertRaises(ValueError):
            ActiveInferenceEngine([{**task_query("x", ["yes", "unknown"]), "variable_path": "__class__.__dict__.value"}])
        with self.assertRaises(ValueError):
            q = task_query("x", ["yes", "unknown"])
            ActiveInferenceEngine([q, q])
        engine = ActiveInferenceEngine([task_query("surface", ["smooth", "rough", "unknown"])])
        for answer in ([], {}, 1, "definitely_safe", None):
            result = engine.apply_answer(task_state(), engine.queries[0], answer)
            self.assertEqual(value(result, "surface"), "unknown")
            self.assertEqual(result.task_facts["surface"].confidence, 0)

    def test_selected_option_contrast_beats_extra_eligible_option(self):
        engine = ActiveInferenceEngine([task_query("spare_available", ["yes", "no", "unknown"]), task_query("fragile", ["yes", "no", "unknown"])])
        def evaluate(state):
            eligible = ["box", "padding"] + (["spare"] if value(state, "spare_available") == "yes" else [])
            return decision("padding" if value(state, "fragile") == "yes" else "box", eligible)
        query, report = engine.select_next_query(task_state(), evaluate)
        self.assertEqual(query.query_id, "fragile")
        rows = {r["query_id"]: r for r in report["candidates"]}
        self.assertFalse(rows["spare_available"]["changes_selected_option"])
        self.assertTrue(rows["spare_available"]["changes_eligible_set"])

    def test_no_priors_benchmark_saves_questions_without_changing_decisions(self):
        engine = ActiveInferenceEngine([task_query("label_color", ["blue", "green", "red", "unknown"]), task_query("moisture", ["dry", "wet", "unknown"])])
        def evaluate(state):
            ok = bool(state.inventory) and value(state, "moisture") == "dry"
            return decision("pack", ["pack"]) if ok else decision()
        totals = {name: 0 for name in ("decision_aware", "fixed_order", "uncertainty_only")}
        worlds = 0
        for resources in (False, True):
            for color in ("blue", "green"):
                for moisture in ("dry", "wet", "unknown"):
                    worlds += 1
                    truth = {"label_color": color, "moisture": moisture}
                    outputs = {}
                    for policy in totals:
                        terminal, questions = policy_run(engine, task_state(resources=resources), truth, evaluate, policy)
                        totals[policy] += len(questions)
                        outputs[policy] = terminal
                        self.assertLessEqual(len(questions), engine.max_questions)
                        self.assertEqual(len(questions), len(set(questions)))
                    self.assertEqual(outputs["decision_aware"], outputs["fixed_order"])
                    self.assertEqual(outputs["decision_aware"], outputs["uncertainty_only"])
        self.assertEqual(worlds, 12)
        self.assertEqual(totals, {"decision_aware": 8, "fixed_order": 24, "uncertainty_only": 24})

    def test_hazard_benchmark_never_questions_past_a_block(self):
        configs = [{"query_id": "fluid_type", "variable_path": "system_state.fluid_type.value", "question": "Fluid?",
            "why_it_matters": "Fuel hazard", "answer_options": ["water", "fuel", "unknown"],
            "safe": True, "safety_critical": True, "applies_to": ["fluid_leak"]}]
        engine = ActiveInferenceEngine(configs)
        evaluate = lambda state: decision(blocked=True) if state.system_state.fluid_type.value == "fuel" else decision()
        for truth in ("water", "fuel", "unknown"):
            state = IntakeParser({}).parse({"problem_class": "fluid_leak", "inventory": []})
            adaptive, questions = policy_run(engine, state, {"fluid_type": truth}, evaluate, "decision_aware")
            fixed, _ = policy_run(engine, state, {"fluid_type": truth}, evaluate, "fixed_order")
            self.assertEqual(adaptive, fixed)
            self.assertEqual(questions, ["fluid_type"])
            self.assertEqual(adaptive["safety_status"] == "blocked", truth == "fuel")

    def test_pipeline_fluid_grid_preserves_hazard_screens(self):
        from macgyver.pipeline import MacGyverPipeline
        pipeline = MacGyverPipeline()
        learning_before = pipeline.meta._learning_snapshot()
        planner_before = copy.deepcopy(pipeline.planner.__dict__)
        totals = {name: 0 for name in ("decision_aware", "fixed_order", "uncertainty_only")}
        inventories = ([], ["cotton_shirt", "rope", "duct_tape", "plastic_bag", "aluminum_foil"])
        fields = ("safety_status", "eligible_option_ids", "selected_option_id", "selected_is_fallback")
        worlds = 0
        for inventory in inventories:
            for fluid, pressure, temperature in itertools.product(
                    ("water", "fuel", "unknown"), ("none", "dripping", "spraying", "unknown"),
                    ("cold", "warm", "hot", "unknown")):
                state = pipeline.parser.parse({"problem_class": "fluid_leak", "inventory": inventory})
                original = copy.deepcopy(state)
                truth = {"fluid_type": fluid, "pressure_level": pressure, "temperature_level": temperature}
                outcomes = {}
                for policy in totals:
                    terminal, questions = policy_run(pipeline.active_inference, state, truth,
                                                    pipeline.evaluate_state_without_questions, policy)
                    totals[policy] += len(questions)
                    outcomes[policy] = {key: terminal[key] for key in fields}
                    self.assertEqual(questions[0], "fluid_type", "Every initial unknown fluid still needs hazard screening")
                    if not inventory:
                        self.assertEqual(terminal["eligible_option_ids"], [], "An empty inventory admitted a physical template")
                    if fluid == "fuel" or temperature == "hot" or pressure == "spraying":
                        self.assertEqual(terminal["eligible_option_ids"], [], f"A hazard world admitted a template: {truth}")
                    if terminal["safety_status"] == "allow" and not terminal["eligible_option_ids"]:
                        self.assertTrue(terminal["selected_is_fallback"], "With nothing admitted, only the inert fallback may be offered")
                    self.assertLessEqual(len(questions), pipeline.active_inference.max_questions)
                    self.assertEqual(len(questions), len(set(questions)))
                    if fluid == "fuel":
                        self.assertEqual(questions, ["fluid_type"])
                        self.assertEqual(terminal["safety_status"], "blocked")
                self.assertEqual(outcomes["decision_aware"], outcomes["fixed_order"], truth)
                self.assertEqual(outcomes["decision_aware"], outcomes["uncertainty_only"], truth)
                self.assertEqual(state, original)
                worlds += 1
        self.assertEqual(worlds, 96)
        self.assertEqual(totals, {"decision_aware": 116, "fixed_order": 224, "uncertainty_only": 224})
        self.assertEqual(pipeline.meta._learning_snapshot(), learning_before)
        self.assertEqual(pipeline.planner.__dict__, planner_before)
        self.assertEqual(pipeline.feedback.records, [])
        self.assertIsNone(pipeline.last_event_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
