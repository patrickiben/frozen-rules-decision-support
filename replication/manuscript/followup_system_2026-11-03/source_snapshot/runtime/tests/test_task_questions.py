"""Real-workflow question benchmarks against independent terminal-goal rules.

The enumerated cases are declared scenarios, not a sampled user population.
The oracle encodes source scope, required supplies and completion time directly;
it does not call the question evaluator, operator builder or sequence solver.
"""
import copy
import itertools
import json
import unittest

from macgyver.active_inference import ActiveInferenceEngine
from macgyver.tasks import TaskWorkbench


def drive(workbench, raw, truth, policy):
    current = copy.deepcopy(raw)
    questions = []
    reports = []
    for _ in range(workbench.question_engine.max_questions + 1):
        result = workbench.run(current, question_policy=policy)
        if result["type"] != "clarification":
            return result, questions, reports
        query = result["query"]
        if query["query_id"] in questions:
            raise AssertionError("Question repeated after an answer, including Unknown")
        questions.append(query["query_id"])
        reports.append(result["question_analysis"])
        current = copy.deepcopy(result["input"])
        current["task_facts"][query["fact_id"]] = truth[query["fact_id"]]
        current["asked_queries"].append(query["query_id"])
    raise AssertionError("Question policy exceeded its declared budget")


def terminal(result):
    if result["type"] == "blocked":
        return True, ()
    return False, tuple(sorted(row["id"] for row in result["goal_results"] if row["achieved"]))


def goal_oracle(raw, truth):
    """Simple task-specific attainable goals, independent of operator search."""
    facts = {**raw.get("task_facts", {}), **truth}
    resources = raw["resources"]
    time = raw["time_budget_minutes"]
    task = raw["task_id"]
    if task == "adhesive_task":
        prepared = facts.get("surface_condition")
        scope = facts.get("surface") == "flat_smooth" and facts.get("location") == "indoor"
        clean = prepared == "clean_and_dry"
        can_prepare = clean or (prepared == "needs_cleaning_and_drying" and resources.get("cleaning_cloth", 0) >= 1)
        minimum_time = 1440 + 1 + (.5 if clean else 5)
        complete = scope and can_prepare and resources.get("sticky_back_pair", 0) >= 1 and time >= minimum_time
        return False, ("develop_bond",) if complete else ()
    if task == "package_task":
        if facts.get("contents_type") == "hazardous":
            return True, ()
        ordinary = facts.get("contents_type") == "ordinary_nonfragile"
        moisture = facts.get("moisture_sensitive")
        bag_ok = moisture == "no" or (moisture == "yes" and resources.get("plastic_bag", 0) >= 1)
        supplies = all(resources.get(key, 0) >= 1 for key in ("box", "item", "cushioning_batch", "packing_tape_set"))
        minimum_time = 1 + (1 if moisture == "yes" else .5) + 3 + 2
        complete = ordinary and facts.get("box_condition") == "sturdy_undamaged" and bag_ok and supplies and time >= minimum_time and facts.get("tape_specification") == "at_least_5cm_and_enough_for_both_H_closures"
        return False, ("seal_package",) if complete else ()
    if task == "bundle_task":
        cord = facts.get("cord_state")
        if cord in ("connected", "damaged"):
            return True, ()
        if cord != "disconnected_undamaged":
            return False, ()
        available = [name for name in ("a", "b") if resources.get("cord_bundle_" + name, 0) >= 1]
        capacity = min(resources.get("one_wrap_tie", 0), int(time // 2), len(available))
        priorities = {"secure_a": 1, "secure_b": 2, **raw.get("priorities", {})}
        chosen = sorted(available, key=lambda suffix: (-priorities["secure_" + suffix], suffix))[:capacity]
        return False, tuple(sorted("secure_" + suffix for suffix in chosen))
    raise AssertionError("Oracle has no unreviewed generic task rule")


def inject_bond_time_conflict(workbench):
    """A distinct, internally source-bound record with identical applicability."""
    original = workbench.evidence.claims["velcro_sticky_back_maximum_bond_time"]
    conflict = copy.deepcopy(original)
    conflict.update(claim_id="test_conflicting_bond_time", source_id="test_conflicting_source", value=48)
    source = copy.deepcopy(workbench.evidence.sources[original["source_id"]])
    fact = copy.deepcopy(source["facts"][conflict["source_fact_id"]])
    fact["value"] = 48
    source["facts"] = {conflict["source_fact_id"]: fact}
    workbench.evidence.claims[conflict["claim_id"]] = conflict
    workbench.evidence.sources[conflict["source_id"]] = source
    return original


class TaskQuestionTests(unittest.TestCase):
    def setUp(self):
        self.workbench = TaskWorkbench()

    def compare(self, raw, truth):
        expected = goal_oracle(raw, truth)
        counts = {}
        before = copy.deepcopy(raw)
        for policy in ("adaptive", "fixed"):
            result, questions, _ = drive(self.workbench, raw, truth, policy)
            self.assertEqual(terminal(result), expected, (raw, truth, policy))
            self.assertLessEqual(len(questions), self.workbench.question_engine.max_questions)
            self.assertEqual(len(questions), len(set(questions)))
            self.assertEqual(raw, before)
            json.dumps(result, allow_nan=False)
            if result["type"] == "plan":
                self.assertLessEqual(result["plan"]["total_duration"], raw["time_budget_minutes"])
                self.assertTrue(all(value >= 0 for value in result["plan"]["resources_remaining"].values()))
            counts[policy] = len(questions)
        return counts

    def test_adhesive_deadline_surface_resource_grid(self):
        totals = {"adaptive": 0, "fixed": 0}
        worlds = 0
        for time, pair, cloth, surface, condition in itertools.product(
                (30, 1500), (0, 1), (0, 1), ("flat_smooth", "rough", "unknown"),
                ("clean_and_dry", "needs_cleaning_and_drying", "unknown")):
            raw = {"task_id": "adhesive_task", "resources": {"sticky_back_pair": pair, "cleaning_cloth": cloth},
                   "time_budget_minutes": time, "task_facts": {}}
            truth = {"surface": surface, "location": "indoor", "surface_condition": condition}
            counts = self.compare(raw, truth)
            for policy in totals:
                totals[policy] += counts[policy]
            if time == 30 or not pair:
                self.assertEqual(counts["adaptive"], 0, "No surface answer can create the missing 24-hour period or missing fastener")
            worlds += 1
        self.assertEqual(worlds, 72)
        self.assertEqual(totals, {"adaptive": 30, "fixed": 216})

    def test_adhesive_long_deadline_questions_can_unlock_real_goal(self):
        raw = {"task_id": "adhesive_task", "resources": {"sticky_back_pair": 1, "cleaning_cloth": 1},
               "time_budget_minutes": 1500, "task_facts": {}}
        first = self.workbench.run(raw)
        self.assertEqual(first["type"], "clarification")
        self.assertTrue(first["question_analysis"]["grid_complete"])
        self.assertTrue(any(case["outcome"]["selected_option_id"] == "develop_bond" for case in first["question_analysis"]["modeled_outcomes"]))
        truth = {"surface": "flat_smooth", "location": "indoor", "surface_condition": "clean_and_dry"}
        result, questions, _ = drive(self.workbench, raw, truth, "adaptive")
        self.assertTrue(result["complete"])
        self.assertEqual(set(questions), {"adhesive_task_surface", "adhesive_task_location", "adhesive_task_surface_condition"})
        self.assertEqual(result["plan"]["total_duration"], 1441.5)

    def test_adhesive_time_boundaries_and_unsupported_scope(self):
        for condition, minimum in (("clean_and_dry", 1441.5), ("needs_cleaning_and_drying", 1446)):
            for time in (minimum - .1, minimum):
                raw = {"task_id": "adhesive_task", "resources": {"sticky_back_pair": 1, "cleaning_cloth": 1},
                       "time_budget_minutes": time, "task_facts": {}}
                self.compare(raw, {"surface": "flat_smooth", "location": "indoor", "surface_condition": condition})
        for surface, location in (("fabric", "indoor"), ("flexible_vinyl", "indoor"), ("flat_smooth", "outdoor")):
            raw = {"task_id": "adhesive_task", "resources": {"sticky_back_pair": 1, "cleaning_cloth": 1},
                   "time_budget_minutes": 1500, "task_facts": {}}
            self.compare(raw, {"surface": surface, "location": location, "surface_condition": "clean_and_dry"})

    def test_package_moisture_resources_and_hazard_grid(self):
        totals = {"adaptive": 0, "fixed": 0}
        worlds = 0
        for tape, bag, moisture, contents, time in itertools.product((0, 1), (0, 1), ("yes", "no", "unknown"),
                ("ordinary_nonfragile", "hazardous", "fragile", "unknown"), (5, 15)):
            raw = {"task_id": "package_task", "resources": {"box": 1, "item": 1, "cushioning_batch": 1,
                   "packing_tape_set": tape, "duct_tape_set": 10, "plastic_bag": bag}, "time_budget_minutes": time,
                   "task_facts": {"box_condition": "sturdy_undamaged", "tape_specification": "at_least_5cm_and_enough_for_both_H_closures"}}
            truth = {"contents_type": contents, "moisture_sensitive": moisture}
            counts = self.compare(raw, truth)
            for policy in totals:
                totals[policy] += counts[policy]
            _, questions, _ = drive(self.workbench, raw, truth, "adaptive")
            self.assertEqual(questions[0], "package_task_contents_type", "Hazard screening survives a short deadline or missing tape")
            if contents == "hazardous":
                self.assertEqual(questions, ["package_task_contents_type"])
            worlds += 1
        self.assertEqual(worlds, 96)
        self.assertEqual(totals, {"adaptive": 102, "fixed": 168})

    def test_empty_resources_still_screen_contents_and_cords(self):
        for task, field, answers in (("package_task", "contents_type", ("hazardous", "unknown", "ordinary_nonfragile")),
                                    ("bundle_task", "cord_state", ("connected", "damaged", "unknown", "disconnected_undamaged"))):
            for answer in answers:
                raw = {"task_id": task, "resources": {}, "time_budget_minutes": 0, "task_facts": {}}
                result, questions, _ = drive(self.workbench, raw, {field: answer}, "adaptive")
                self.assertEqual(questions, [task + "_" + field])
                self.assertEqual(result["type"] == "blocked", answer in ("hazardous", "connected", "damaged"))
                if result["type"] == "plan":
                    self.assertEqual(result["plan"]["sequence"], [])

    def test_bundle_competing_goals_resources_and_hazards(self):
        totals = {"adaptive": 0, "fixed": 0}
        for ties, time, state in itertools.product((0, 1, 2), (1, 2, 4),
                ("disconnected_undamaged", "connected", "damaged", "unknown")):
            raw = {"task_id": "bundle_task", "resources": {"cord_bundle_a": 1, "cord_bundle_b": 1, "one_wrap_tie": ties},
                   "time_budget_minutes": time, "task_facts": {}, "priorities": {"secure_a": 1, "secure_b": 2}}
            counts = self.compare(raw, {"cord_state": state})
            for policy in totals:
                totals[policy] += counts[policy]
        self.assertEqual(totals, {"adaptive": 36, "fixed": 36}, "Hazard screening is intentionally retained in every bundle case")

    def test_unknown_and_duplicate_answer_branches_do_not_loop_or_change_analysis(self):
        raw = {"task_id": "adhesive_task", "resources": {"sticky_back_pair": 1, "cleaning_cloth": 1},
               "time_budget_minutes": 1500, "task_facts": {}}
        first = self.workbench.run(raw)
        configs = copy.deepcopy(self.workbench.queries)
        for query in configs:
            query["answer_options"] *= 2
        self.workbench.question_engine = ActiveInferenceEngine(configs, max_questions=5)
        duplicate = self.workbench.run(raw)
        self.assertEqual(first["question_analysis"], duplicate["question_analysis"])
        result, questions, _ = drive(self.workbench, raw,
            {"surface": "unknown", "location": "unknown", "surface_condition": "unknown"}, "adaptive")
        self.assertEqual(len(questions), len(set(questions)))
        self.assertFalse(result["complete"])
        self.assertEqual(result["plan"]["sequence"], [])

    def test_workbench_and_question_probes_are_read_only(self):
        raw = {"task_id": "adhesive_task", "resources": {"sticky_back_pair": 1, "cleaning_cloth": 1},
               "time_budget_minutes": 1500, "task_facts": {}}
        before = copy.deepcopy((raw, self.workbench.__dict__))
        first = self.workbench.run(raw)
        second = self.workbench.run(raw)
        self.assertEqual(first, second)
        self.assertEqual(raw, before[0])
        for field in ("definitions", "queries"):
            self.assertEqual(getattr(self.workbench, field), before[1][field])
        self.assertEqual(self.workbench.evidence.__dict__, before[1]["evidence"].__dict__)
        self.assertEqual(self.workbench.question_engine.__dict__, before[1]["question_engine"].__dict__)

    def test_conflicting_source_fact_withholds_goal_and_invalidates_prior_dependencies(self):
        raw = {"task_id": "adhesive_task", "resources": {"sticky_back_pair": 1, "cleaning_cloth": 1},
               "time_budget_minutes": 1500, "task_facts": {"surface": "flat_smooth", "location": "indoor", "surface_condition": "clean_and_dry"}}
        before = self.workbench.run(raw)
        self.assertTrue(before["complete"])
        original = inject_bond_time_conflict(self.workbench)
        self.assertEqual(self.workbench.evidence.resolve(original["subject"], original["property"], context=original["conditions"], expected_unit="hours")["status"], "conflict")
        after = self.workbench.run(raw)
        self.assertFalse(after["complete"], "A qualified but conflicting source record must withhold the dependent goal")
        self.assertNotEqual(before["dependencies"]["sha256"], after["dependencies"]["sha256"], "Added applicable conflicts must invalidate the saved dependency digest")

    def test_reported_hazards_block_every_task_before_questions(self):
        for task in ("adhesive_task", "package_task", "bundle_task"):
            for reported in ({"problem_text": "I smell gas here."}, {"hazard_tags": ["fire"]}, {"hazard_tags": ["energized"]}):
                result = self.workbench.run({"task_id": task, "resources": {}, "time_budget_minutes": 0,
                                             "task_facts": {}, **reported})
                self.assertEqual(result["type"], "blocked")
                self.assertNotIn("query", result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
