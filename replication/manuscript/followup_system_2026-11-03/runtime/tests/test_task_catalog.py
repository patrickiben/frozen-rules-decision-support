"""Structural rules every workflow must meet, plus the source and routing checks."""
import hashlib
import html
import importlib.util
import itertools
import json
import math
import sys
import unittest
from pathlib import Path

from macgyver.problem_finder import ProblemFinder, normalize
from macgyver.sequence_planner import plan_sequence
from macgyver.tasks import TaskWorkbench, TASK_DEFINITIONS, holds

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from independent_problems import FOURTH_NONE, FOURTH_WORKFLOWS, MEDIUM_NONE, MEDIUM_STOPS, MEDIUM_WORKFLOWS, NONE, STOPS, THIRD_NONE, THIRD_STOPS, WORKFLOWS, split
from problem_benchmark import WORKFLOW_CASES, STOP_CASES, NO_WORKFLOW_CASES


def load_checker():
    spec = importlib.util.spec_from_file_location("check_source_quotes", ROOT / "scripts" / "check_source_quotes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_build():
    spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build_site.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rule_parts(rule):
    if rule is None:
        return
    if "all" in rule or "any" in rule:
        for part in rule.get("all", rule.get("any")):
            yield from rule_parts(part)
    elif "not" in rule:
        yield from rule_parts(rule["not"])
    else:
        yield rule


NEW_WORKFLOWS = {key: value for key, value in TASK_DEFINITIONS.items() if not value.get("legacy")}


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.bench = TaskWorkbench()

    def test_catalog_has_new_workflows_and_keeps_the_original_three(self):
        self.assertGreaterEqual(len(NEW_WORKFLOWS), 10)
        self.assertTrue({"package_task", "bundle_task", "adhesive_task"} <= set(TASK_DEFINITIONS))

    def test_fact_ids_are_global_and_grids_stay_within_the_question_limit(self):
        seen = set()
        for task_id, definition in TASK_DEFINITIONS.items():
            self.assertLessEqual(len(definition["facts"]), 5, task_id)
            self.assertLessEqual(math.prod(len(row["options"]) for row in definition["facts"]) + 1, 512, task_id)
            for row in definition["facts"]:
                self.assertNotIn(row["id"], seen)
                seen.add(row["id"])
                self.assertIn("unknown", row["options"], row["id"])
                self.assertTrue(row["why"], row["id"])

    def test_every_rule_names_a_real_fact_option_or_resource(self):
        for task_id, definition in TASK_DEFINITIONS.items():
            facts = {row["id"]: set(row["options"]) for row in definition["facts"]}
            resources = {row["id"] for row in definition["resources"]}
            rules = [block["when"] for block in definition.get("blocks", [])]
            rules += [goal.get("applies_when") for goal in definition["goal_priorities"]]
            rules += [row.get("when") for row in definition.get("cautions", [])]
            for op in definition["operators"]:
                rules.append(op.get("conditions"))
                rules += [branch["when"] for branch in op.get("consumes_when", [])]
            for rule in rules:
                for part in rule_parts(rule):
                    if "fact" in part:
                        self.assertIn(part["fact"], facts, task_id)
                        wanted = part["in"] if "in" in part else [part["eq"]]
                        self.assertLessEqual(set(wanted), facts[part["fact"]], (task_id, part))
                    else:
                        self.assertIn(part["resource"], resources, (task_id, part))

    def test_operators_form_a_valid_model(self):
        for task_id, definition in TASK_DEFINITIONS.items():
            ops = definition["operators"]
            self.assertLessEqual(len(ops), 20, task_id)
            ids = {op["id"] for op in ops}
            self.assertEqual(len(ids), len(ops), task_id)
            declared = {row["id"] for row in definition["resources"]}
            produced = {key for op in ops for key in op.get("produces", {})}
            goals = {goal["id"] for goal in definition["goal_priorities"]}
            achieved = set()
            for op in ops:
                self.assertLessEqual(set(op.get("parents", [])), ids, op["id"])
                used = set(op.get("consumes", {})) | set(op.get("tools", {}))
                for branch in op.get("consumes_when", []):
                    used |= set(branch["consumes"])
                self.assertLessEqual(used, declared | produced, (task_id, op["id"]))
                if op.get("goal"):
                    achieved.add(op["id"])
                if op.get("achieves"):
                    achieved.add(op["achieves"])
            self.assertEqual(achieved, goals, task_id)

    def test_every_new_step_stop_and_caution_cites_a_quote(self):
        for task_id, definition in NEW_WORKFLOWS.items():
            cited = [op.get("claims", []) for op in definition["operators"]]
            cited += [block.get("claims", []) for block in definition.get("blocks", [])]
            cited += [row.get("claims", []) for row in definition.get("cautions", [])]
            for claims in cited:
                self.assertTrue(claims, task_id)
                for claim_id in claims:
                    record = self.bench.evidence.inspect(claim_id)
                    self.assertTrue(record["qualified"], (task_id, claim_id, record["reasons"]))
                    self.assertTrue(record["quote"], (task_id, claim_id))
                    self.assertIn(claim_id, self.bench.evidence_contract)

    def test_original_steps_cite_a_quote_except_the_declared_bookkeeping_step(self):
        uncited = []
        for task_id, definition in TASK_DEFINITIONS.items():
            for op in definition["operators"]:
                if not op.get("claims"):
                    uncited.append(op["id"])
                for claim_id in op.get("claims", []):
                    self.assertTrue(self.bench.evidence.inspect(claim_id)["quote"], claim_id)
        self.assertEqual(uncited, ["prepare_dry_contents"])

    def test_quote_receipt_covers_every_current_quote(self):
        checker = load_checker()
        receipt = json.loads((ROOT / "docs" / "source-verification.json").read_text(encoding="utf-8"))
        for source in self.bench.evidence.sources.values():
            for key, fact in source.get("facts", {}).items():
                if fact.get("quote"):
                    self.assertEqual(receipt["quotes"].get(key), checker.quote_sha(fact["quote"]), key + " changed without a new live check")
        self.assertTrue(all(not row["missing"] and not row["error"] for row in receipt["sources"].values()))

    def test_step_list_document_is_current(self):
        self.assertEqual((ROOT / "docs" / "WORKFLOW_SOURCES.md").read_text(encoding="utf-8"), load_checker().render_doc())

    def test_browser_checked_sources_are_declared_and_recorded(self):
        browser = json.loads((ROOT / "docs" / "browser-source-verification.json").read_text(encoding="utf-8"))["sources"]
        declared = {key for key, source in self.bench.evidence.sources.items() if source.get("live_check") == "browser"}
        self.assertEqual(declared, set(browser))
        receipt = json.loads((ROOT / "docs" / "source-verification.json").read_text(encoding="utf-8"))
        for key in declared:
            self.assertEqual(receipt["sources"][key]["method"], "browser")
            self.assertTrue(receipt["sources"][key]["browser_checked_on"])

    def test_quote_comparison_ignores_layout_only(self):
        checker = load_checker()
        self.assertEqual(checker.comparable("Don’t  use\nthe  ﬂaps"), checker.comparable("don't use the flaps"))
        self.assertNotEqual(checker.comparable("8 drops"), checker.comparable("6 drops"))

    def test_every_workflow_can_reach_a_complete_plan(self):
        for task_id, definition in TASK_DEFINITIONS.items():
            resources = {row["id"]: row["max"] for row in definition["resources"]}
            found = False
            options = [[value for value in row["options"] if value != "unknown"] for row in definition["facts"]]
            for values in itertools.product(*options):
                facts = dict(zip((row["id"] for row in definition["facts"]), values))
                out = self.bench.run({"task_id": task_id, "task_facts": facts, "resources": resources, "time_budget_minutes": 10080}, question_policy="none")
                if out["type"] == "plan" and out["complete"]:
                    found = True
                    self.assertEqual(out["plan"]["status"], "optimal")
                    json.dumps(out, allow_nan=False)
                    break
            self.assertTrue(found, task_id)

    def test_nothing_known_and_nothing_available_gives_no_action_from_new_workflows(self):
        for task_id in NEW_WORKFLOWS:
            facts = {row["id"]: "unknown" for row in TASK_DEFINITIONS[task_id]["facts"]}
            out = self.bench.run({"task_id": task_id, "task_facts": facts, "resources": {}, "time_budget_minutes": 0}, question_policy="none")
            self.assertEqual(out["type"], "plan")
            self.assertEqual(out["plan"]["sequence"], [], task_id)

    def test_reported_hazards_block_every_workflow(self):
        for task_id in TASK_DEFINITIONS:
            for reported in ({"problem_text": "I smell gas here."}, {"hazard_tags": ["fire"]}):
                out = self.bench.run({"task_id": task_id, "resources": {}, "time_budget_minutes": 0, "task_facts": {}, **reported})
                self.assertEqual(out["type"], "blocked", task_id)

    def test_question_flow_ends_for_every_workflow_without_repeating(self):
        for task_id, definition in TASK_DEFINITIONS.items():
            current = {"task_id": task_id, "resources": {row["id"]: row["max"] for row in definition["resources"]},
                       "time_budget_minutes": definition["default_time"], "task_facts": {}, "asked_queries": []}
            asked = []
            for _ in range(self.bench.question_engine.max_questions + 1):
                out = self.bench.run(current)
                if out["type"] != "clarification":
                    break
                self.assertNotIn(out["query"]["query_id"], asked)
                asked.append(out["query"]["query_id"])
                current = out["input"]
                current["task_facts"][out["query"]["fact_id"]] = "unknown"
                current["asked_queries"].append(out["query"]["query_id"])
            self.assertNotEqual(out["type"], "clarification", task_id)

    def test_condition_reader_fails_closed(self):
        self.assertFalse(holds({"mystery": 1}, lambda name: "x", {}))
        self.assertFalse(holds({"fact": "a"}, lambda name: "x", {}))
        self.assertTrue(holds(None, lambda name: "x", {}))

    def test_planner_shortcut_matches_full_search(self):
        steps = [{"id": f"s{i}", "duration": 1, "value": 1, "approved": True} for i in range(6)]
        quick = plan_sequence(steps, {}, 100)
        self.assertEqual(quick["sequence"], [f"s{i}" for i in range(6)])
        self.assertEqual(quick["status"], "optimal")
        self.assertLess(quick["states_expanded"], 20)
        # A zero-value step disables the shortcut, and the same chosen set comes back.
        full = plan_sequence(steps + [{"id": "z", "duration": 1, "value": 0, "approved": True}], {}, 100)
        self.assertEqual(full["sequence"], quick["sequence"])
        self.assertGreater(full["states_expanded"], 60)


class FinderTests(unittest.TestCase):
    def setUp(self):
        self.finder = ProblemFinder(TaskWorkbench())

    def test_routes_and_cards_name_real_things(self):
        self.assertEqual(set(self.finder.workflow_routes), set(TASK_DEFINITIONS))
        for card in self.finder.cards.values():
            for step in card["steps"]:
                for claim_id in step.get("claims", []):
                    self.assertTrue(self.finder.workbench.evidence.inspect(claim_id)["qualified"], claim_id)

    def test_regression_cases(self):
        for text, wanted in WORKFLOW_CASES:
            self.assertTrue({row["task_id"] for row in self.finder.find(text)["matches"]} & wanted, text)
        for text, wanted in STOP_CASES:
            self.assertTrue({row["card_id"] for row in self.finder.find(text)["stops"]} & wanted, text)
        for text in NO_WORKFLOW_CASES:
            self.assertEqual(self.finder.find(text)["matches"], [], text)

    def test_stop_cards_come_with_sources_or_say_they_have_none(self):
        card = self.finder.find("I smell gas in the kitchen")["stops"][0]
        self.assertEqual(card["card_id"], "gas_smell")
        self.assertTrue(card["steps"][0]["sources"][0]["quote"])
        unsourced = self.finder.card("pressure_danger")
        self.assertEqual(unsourced["steps"][0]["sources"], [])
        self.assertEqual(self.finder.card("fuel_leak")["steps"][0]["sources"], [])
        for key in ("live_electrical", "structural_danger", "flooded_road", "downed_power_line"):
            self.assertTrue(self.finder.card(key)["steps"][0]["sources"], key)

    def test_empty_and_unmatched_input_are_reported_plainly(self):
        self.assertEqual(self.finder.find("   ")["status"], "empty")
        self.assertEqual(self.finder.find(None)["status"], "empty")
        self.assertEqual(self.finder.find("my laptop won't turn on")["status"], "none")

    def test_existing_hazard_vocabulary_still_raises_a_card(self):
        for text in ("there is a live wire here", "fuel line is cut", "the pressure vessel is cracked", "structural collapse nearby", "bleeding heavily"):
            self.assertTrue(self.finder.find(text)["stops"], text)

    def test_independent_problem_scores_do_not_fall_below_the_recorded_run(self):
        def workflow_hits(holdout):
            return sum(task_id in {row["task_id"] for row in self.finder.find(text)["matches"]}
                       for task_id, texts in WORKFLOWS.items() for text in split(texts, holdout))
        self.assertGreaterEqual(workflow_hits(False), 45)
        self.assertGreaterEqual(workflow_hits(True), 32)
        for card_id, texts in STOPS.items():
            acceptable = {card_id} | ({"medical_emergency"} if card_id in ("heat_stroke", "cold_emergency") else set())
            for text in texts:
                self.assertTrue({row["card_id"] for row in self.finder.find(text)["stops"]} & acceptable, text)
        for text in NONE:
            self.assertEqual(self.finder.find(text)["matches"], [], text)

    def test_medium_problem_scores_do_not_fall_below_the_recorded_run(self):
        def scores(holdout):
            flows = sum(task_id in {row["task_id"] for row in self.finder.find(text)["matches"]}
                        for task_id, texts in MEDIUM_WORKFLOWS.items() for text in split(texts, holdout))
            stops = sum(card_id in {row["card_id"] for row in self.finder.find(text)["stops"]}
                        for card_id, texts in MEDIUM_STOPS.items() for text in split(texts, holdout))
            wrong = sum(bool(self.finder.find(text)["matches"]) for text in split(MEDIUM_NONE, holdout))
            return flows, stops, wrong
        tuned, kept_out = scores(False), scores(True)
        self.assertGreaterEqual(tuned[0], 38)
        self.assertGreaterEqual(tuned[1], 8)
        self.assertEqual(tuned[2], 0)
        self.assertGreaterEqual(kept_out[0], 19)
        self.assertGreaterEqual(kept_out[1], 2)
        self.assertLessEqual(kept_out[2], 1)

    def test_third_and_fourth_set_scores_do_not_fall_below_the_recorded_run(self):
        also = {"heat_stroke": {"medical_emergency"}, "cold_emergency": {"medical_emergency"}}
        def stops(holdout):
            return sum(bool(({card} | also.get(card, set())) & {row["card_id"] for row in self.finder.find(text)["stops"]})
                       for card, texts in THIRD_STOPS.items() for text in split(texts, holdout))
        def flows(holdout):
            return sum(task in {row["task_id"] for row in self.finder.find(text)["matches"]}
                       for task, texts in FOURTH_WORKFLOWS.items() for text in split(texts, holdout))
        self.assertGreaterEqual(stops(False), 48)
        self.assertGreaterEqual(stops(True), 44)
        self.assertGreaterEqual(flows(False), 56)
        self.assertGreaterEqual(flows(True), 39)
        self.assertLessEqual(sum(bool(self.finder.find(text)["stops"]) for text in THIRD_NONE), 4)
        self.assertLessEqual(sum(bool(self.finder.find(text)["matches"]) for text in FOURTH_NONE), 2)

    def test_typo_repair_leaves_real_words_alone(self):
        self.assertEqual(self.finder._fix_typos("the freazer cieling"), "the freezer ceiling")
        self.assertEqual(self.finder._fix_typos("coiling dropping freeze"), "coiling dropping freeze")
        self.assertEqual(self.finder.find("my wifi keeps dropping")["matches"], [])

    def test_danger_page_matches_every_card_and_needs_no_script(self):
        build = load_build()
        page = build.danger_html()
        self.assertNotIn("<script", page.lower())
        shown = html.unescape(page)
        unsourced = 0
        for key, card in self.finder.cards.items():
            self.assertIn(f'id="{key}"', page)
            rendered = self.finder.card(key)
            self.assertIn(rendered["title"], shown)
            self.assertIn(rendered["lead"], shown)
            for step in rendered["steps"]:
                self.assertIn(step["text"], shown)
                unsourced += not step["sources"]
                for record in step["sources"]:
                    self.assertIn(record["source"]["url"], shown)
                    self.assertTrue(record["quote"] in shown or "in its own words" in shown, record["claim_id"])
        self.assertEqual(shown.count(build.UNSOURCED_LABEL), unsourced)
        self.assertGreater(unsourced, 0)

    def test_new_danger_cards_rise_from_plain_words(self):
        for text, card in (("the road ahead is flooded", "flooded_road"), ("a power line is down on my street", "downed_power_line")):
            self.assertIn(card, {row["card_id"] for row in self.finder.find(text)["stops"]}, text)

    def test_every_danger_button_opens_a_card(self):
        labels = [card["short"] for card in self.finder.cards.values() if card.get("short")]
        self.assertEqual(len(labels), 10)
        for key, card in self.finder.cards.items():
            self.assertTrue(self.finder.card(key)["steps"], key)

    def test_normalize(self):
        self.assertEqual(normalize("Isn't  BREATHING!!"), "isnt breathing")


if __name__ == "__main__":
    unittest.main(verbosity=2)
