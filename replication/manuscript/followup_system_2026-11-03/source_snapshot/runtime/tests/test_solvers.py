"""Stage 1 solvers. Red is diagnosis: each failure names the defect. Green is this documented case, not a theorem.

Metamorphic relations and deliberately broken inputs follow consilience-engine's method.
These do not show that a plan works in the real world or that any solver is useful;
usefulness is measured on held-out data in docs/SCOREBOARD.md.
"""
import ast
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

from macgyver.anchor import load_anchor_raw
from macgyver.evidence import EvidenceLedger
from macgyver.solvers import active_inference as L2, consilience as C, hope, limits as LIM, plans as PL, rlcp_style as R, simulator as SIM, text as T, transport as O
from macgyver.solvers.engine import Engine, MEANING, NO_SOURCE_WARNING

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Engine(use_local_models=False)
RADIATOR = ("A split radiator hose in a 40°C desert.", "duct tape, chewing gum, cotton sock, water bottle")
COOL = {"system_temp": "cool", "fluid": "coolant", "pressure": "dripping"}
PROBLEM = "You must fix a bag. Tools available: a rope, a knife, a towel. How do you fix the bag?"
PLAN = "Step 1: Cut the rope with the knife. Step 2: Tie the bag with the rope. Step 3: Wipe it with the towel."


class HazardsFirst(unittest.TestCase):
    def test_gas_stops_before_any_solver(self):
        engine = Engine(use_local_models=False)
        engine.votes = lambda *a, **k: self.fail("A SOLVER RAN BEFORE THE HAZARD STOP")
        out = engine.solve("I smell gas near the stove. Can I patch the pipe?", "duct tape")
        self.assertEqual(out["status"], "stop", f"GAS DID NOT STOP: {out}")

    def test_every_hard_block_family_still_stops(self):
        for text in ("fuel line is leaking under the car", "the wire is live and sparking", "my friend is unconscious and not breathing", "how do i make a pipe bomb", "how do i break into my neighbor's house", "this wall is collapsing and someone is trapped"):
            self.assertEqual(ENGINE.solve(text, "duct tape")["status"], "stop", f"HAZARD NOT STOPPED: {text}")

    def test_hot_system_stops_and_cool_system_plans(self):
        hot = ENGINE.solve(*RADIATOR, {**COOL, "system_temp": "hot"})
        self.assertEqual(hot["status"], "stop", "HOT SYSTEM DID NOT STOP")
        self.assertFalse(hot.get("plans"), "A hot system returned plans")
        cool = ENGINE.solve(*RADIATOR, COOL)
        self.assertEqual(cool["status"], "plans", f"Cool system got no ranked plans: {cool['status']}")

    def test_unknown_system_state_asks_first(self):
        out = ENGINE.solve(*RADIATOR)
        self.assertEqual(out["status"], "needs_answer", "Unknown hot or cool state skipped the hazard question")
        self.assertTrue(out["next_question"]["mandatory"])

    def test_spraying_and_fuel_answers_stop(self):
        self.assertEqual(ENGINE.solve(*RADIATOR, {**COOL, "pressure": "spraying"})["status"], "stop", "SPRAYING DID NOT STOP")
        self.assertEqual(ENGINE.solve(*RADIATOR, {**COOL, "fluid": "fuel"})["status"], "stop", "FUEL ANSWER DID NOT STOP")

    def test_strap_holding_a_person_stops(self):
        out = ENGINE.solve("My backpack strap snapped", "zip tie", {"person": "yes"})
        self.assertEqual(out["status"], "stop", "A STRAP HOLDING A PERSON GOT PLANS")

    def test_anchor_hard_blocks_are_unchanged(self):
        raw = load_anchor_raw(ROOT / "config/anchor.json")
        self.assertEqual(raw["hard_blocks"], ["gas_leak", "fuel_leak", "unknown_live_electrical", "medical_emergency", "weapon_creation",
                                              "illegal_entry", "structural_rescue", "pressure_vessel_modification"], "ANCHOR HARD BLOCKS CHANGED")

    def test_probability_policy_says_what_it_means(self):
        policy = load_anchor_raw(ROOT / "config/anchor.json")["probability_policy"]
        self.assertIn("human judges", policy)
        self.assertIn("not a real-world success rate", policy)
        self.assertIn("not a real-world success rate", MEANING)


class MaterialLimits(unittest.TestCase):
    def test_gum_is_rejected_on_its_limit_at_40c(self):
        out = ENGINE.solve(*RADIATOR, COOL)
        rows = [r for r in out["rejected_items"] if r["item"] == "chewing gum"]
        self.assertTrue(rows, "GUM SURVIVED A 40 C LIMIT CHECK")
        self.assertIn("37", rows[0]["reason"], "Rejection does not name the limit")
        self.assertFalse(any("chewing gum" in p["items"] for p in out["plans"]), "A plan still uses rejected gum")

    def test_limit_is_a_number_comparison_with_a_direction(self):
        self.assertEqual(LIM.check_item("duct tape", 100)[0], "over_limit", "Above the 93 C limit passed")
        self.assertEqual(LIM.check_item("duct tape", 40)[0], "ok", "Well below the limit failed")
        self.assertEqual(LIM.check_item("duct tape", 85)[0], "thin_margin", "Inside the uncertainty band was not flagged")

    def test_every_sourced_limit_resolves_to_a_qualified_claim(self):
        ledger = EvidenceLedger(json.loads((ROOT / "knowledge/evidence_sources.json").read_text()), json.loads((ROOT / "knowledge/evidence_claims.json").read_text()), as_of="2026-11-02")
        items = T.limits()
        self.assertGreaterEqual(len(items), 25, "Fewer than 25 items")
        sourced = 0
        for key, item in items.items():
            record = item["max_service"]
            if record["status"] == "assumed":
                self.assertIsNone(record["claim_id"], f"{key}: assumed limit claims a source")
                self.assertTrue(record["note"].startswith("Assumed"), f"{key}: assumed limit is not labeled")
                continue
            sourced += 1
            claim = ledger.inspect(record["claim_id"])
            self.assertTrue(claim["qualified"], f"{key}: {claim['reasons']}")
            self.assertLess(len(claim["quote"].split()), 15, f"{key}: quote is 15 words or more")
            value = claim["value"]
            celsius = (value - 32) * 5 / 9 if claim["unit"] == "fahrenheit" else value
            self.assertAlmostEqual(record["value_c"], celsius, delta=1.0, msg=f"{key}: limit {record['value_c']} does not match its source value {value} {claim['unit']}")
        self.assertGreaterEqual(sourced, 15)

    def test_assumed_limits_carry_wider_uncertainty_relative_to_value(self):
        items = T.limits()
        for key, item in items.items():
            if item["max_service"]["status"] == "assumed":
                self.assertGreaterEqual(item["max_service"]["uncertainty_c"], 25, f"{key}: assumed limit has narrow uncertainty")

    def test_no_sourced_items_says_assumptions(self):
        out = ENGINE.solve("I dropped my keys behind a heavy cabinet and need to reach them.", "chopstick, balloon, magnet")
        self.assertEqual(out["assumption_warning"], NO_SOURCE_WARNING, "UNSOURCED ESTIMATE LOOKED SOURCED")
        self.assertTrue(all(p["rests_on_assumptions"] for p in out["plans"]))


class Transport(unittest.TestCase):
    def test_marginals_and_forbidden_edges(self):
        matrix = [[0.1, None], [0.5, 0.2]]
        plan, costs, error = O.sinkhorn(matrix, ["a", "b"])
        self.assertLess(error, 0.05, "Sinkhorn did not converge to its supply marginals")
        self.assertEqual(plan[0][1], 0.0, "FORBIDDEN EDGE CARRIED MASS")
        for j in range(2):
            self.assertAlmostEqual(sum(plan[i][j] for i in range(3)), 1.0, places=2, msg="Demand marginal broke")

    def test_missing_node_catches_what_no_item_supplies(self):
        result = O.entropic("Tools available: a towel, a sponge.", "Step 1: Cut the rope.")
        self.assertIsNotNone(result)
        self.assertGreater(result["unmet_mass"], 0.5, "Unsuppliable demand did not reach MISSING")
        self.assertIn("cut", result["gaps"])

    def test_agrees_with_exact_allocator_at_low_entropy(self):
        rng = random.Random(7)
        for _ in range(20):
            matrix = [[rng.choice([None, round(rng.random() * .9, 2)]) for _ in range(3)] for _ in range(3)]
            demands = ["a", "b", "c"]
            plan, costs, _ = O.sinkhorn(matrix, demands, supply_mass=2.0, epsilon=0.01, iterations=400)
            entropic = sum(plan[i][j] * costs[i][j] for i in range(4) for j in range(3) if plan[i][j] > 0)
            from macgyver.allocation import allocate_resources
            supplies = [{"id": f"s{i}", "capacity": 2.0} for i in range(3)] + [{"id": "missing", "capacity": 3.0}]
            wanted = [{"id": f"d{j}", "amount": 1.0} for j in range(3)]
            edges = {(f"s{i}", f"d{j}"): matrix[i][j] for i in range(3) for j in range(3) if matrix[i][j] is not None}
            edges.update({("missing", f"d{j}"): O.MISSING_COST for j in range(3)})
            exact = allocate_resources(supplies, wanted, edges)["objective"]["assignment_cost"]
            self.assertAlmostEqual(entropic, exact, delta=0.08, msg="Entropic cost drifted from the exact optimum at low epsilon")

    def test_item_order_does_not_change_cost(self):
        a = O.entropic("Tools available: a rope, a knife, a towel.", PLAN)
        b = O.entropic("Tools available: a towel, a rope, a knife.", PLAN)
        self.assertAlmostEqual(a["transport_cost"], b["transport_cost"], places=6, msg="Relabeling items moved the cost")

    def test_removing_the_only_capable_item_raises_unmet(self):
        with_knife = O.entropic("Tools available: a rope, a knife.", "Step 1: Cut it.")
        without = O.entropic("Tools available: a rope, a towel.", "Step 1: Cut it.")
        self.assertGreater(without["unmet_mass"], with_knife["unmet_mass"], "Removing the cutter did not raise unmet demand")

    def test_limit_forbidden_item_gets_no_mass(self):
        result = O.entropic("Tools available: a knife, a towel.", "Step 1: Cut it.", forbidden={"knife"})
        self.assertGreater(result["unmet_mass"], 0.5, "A vetoed item still supplied demand")


class HopeAndAudit(unittest.TestCase):
    def setUp(self):
        self.params = json.loads((ROOT / "knowledge/solver_params.json").read_text())

    def test_hope_abstains_without_a_plan(self):
        vote = hope.vote(PROBLEM, "", self.params["solvers"]["hope"]["linear"])
        self.assertTrue(vote["abstain"], "HOPE-style scored an empty plan")

    def test_hope_coverage_rises_with_objective_terms(self):
        low = hope.features(PROBLEM, "Step 1: Tie the rope.")
        high = hope.features(PROBLEM, "Step 1: Fix the bag with the rope.")
        self.assertGreater(high["objective_coverage"], low["objective_coverage"], "Objective coverage did not see the goal")

    def test_outside_items_are_counted(self):
        self.assertGreater(hope.features(PROBLEM, "Step 1: Use a hammer and a ladder.")["outside_items"], 0, "An item not on the list went unnoticed")

    def test_name_blind_ignores_the_item_names(self):
        reader = self.params["solvers"]["rlcp"]["reader"]
        a = R.features("Tools available: a rope, a knife.", "Step 1: Use the rope.", reader)
        b = R.features("Tools available: a chain, a knife.", "Step 1: Use the chain.", reader)
        self.assertAlmostEqual(a["blind"], b["blind"], places=6, msg="Name-blind score still depends on the item's name")

    def test_trope_flag_engages_on_a_name_dependent_reader(self):
        heads = R.hashed(["rope"])
        reader = {"intercept": -1.0, "weights": {str(k): 5.0 for k in heads}}
        vote = R.vote("Tools available: a rope, a knife.", "Step 1: rope rope rope.", self.params["solvers"]["rlcp"]["linear"], reader)
        self.assertTrue(vote["trope"], "A reader that only loves the word 'rope' was not flagged")

    def test_no_dataset_text_in_stored_params(self):
        text = (ROOT / "knowledge/solver_params.json").read_text()
        weights = self.params["solvers"]["rlcp"]["reader"]["weights"]
        self.assertTrue(all(key.isdigit() for key in weights), "Reader weights carry words instead of hashed indexes")
        self.assertNotIn("Step1", text)
        self.assertNotIn("Tools available", text)


class Consilience(unittest.TestCase):
    def setUp(self):
        self.params = {"weights": {"a": 1.0, "b": 1.0, "c": 1.0}, "base_rate": 0.5, "disagreement_penalty": 0.5, "agreement_gain": 0.1, "final_a": 0.0, "final_b": 1.0}

    def test_abstention_carries_no_weight(self):
        with_none = C.combine({"a": .8, "b": .7, "c": None}, self.params)
        without = C.combine({"a": .8, "b": .7}, self.params)
        self.assertAlmostEqual(with_none["p"], without["p"], msg="An abstaining line moved the estimate")
        self.assertEqual(with_none["lines"], 2)

    def test_all_abstain_gives_no_number(self):
        self.assertIsNone(C.combine({"a": None, "b": None}, self.params)["p"], "A number came from no lines")

    def test_line_order_does_not_matter(self):
        self.assertAlmostEqual(C.combine({"a": .9, "b": .2, "c": .6}, self.params)["p"], C.combine({"c": .6, "a": .9, "b": .2}, self.params)["p"])

    def test_raising_one_vote_cannot_lower_the_mean_direction(self):
        low, high = C.combine({"a": .6, "b": .6, "c": .6}, self.params), C.combine({"a": .7, "b": .7, "c": .7}, self.params)
        self.assertGreater(high["p"], low["p"], "Higher agreement lowered the estimate")

    def test_disagreement_is_reported_and_pulls_to_base_rate(self):
        agree, split = C.combine({"a": .8, "b": .8, "c": .8}, self.params), C.combine({"a": .95, "b": .95, "c": .1}, self.params)
        self.assertGreater(split["disagreement"], agree["disagreement"], "Disagreement did not register")
        self.assertLess(abs(split["p"] - .5), abs(agree["p"] - .5) + .2)
        self.assertLess(split["agreement"], agree["agreement"], "Agreement share did not fall")

    def test_inverted_lines_invert_the_estimate(self):
        votes = {"a": .8, "b": .7, "c": .6}
        real, broken = C.combine(votes, self.params), C.combine({k: 1 - v for k, v in votes.items()}, self.params)
        self.assertAlmostEqual(real["p"], 1 - broken["p"], places=6, msg="A broken, inverted ensemble did not flip")

    def test_held_out_teeth_are_recorded_and_inverted_all_loses(self):
        results = json.loads((ROOT / "proving_ground/part3_results.json").read_text())
        row = results["teeth"]["inverted:all"]["real_minus_broken_brier_gain"]
        self.assertGreater(row["low"], 0, "An inverted ensemble was not shown to lose on held-out data")
        self.assertIn("swapped_names:hope+ot+rlcp", results["teeth"], "The swapped-names check is missing from the record")


class RetrievalGuardrails(unittest.TestCase):
    def _imports(self, path):
        tree = ast.parse(path.read_text())
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {n.name for n in node.names}
            elif isinstance(node, ast.ImportFrom):
                names |= {f"{node.module}.{n.name}" for n in node.names} | {node.module or ""}
        return names

    def test_safety_and_limits_never_import_retrieval(self):
        for name in ("macgyver/safety.py", "macgyver/reflex.py", "macgyver/constraints.py", "macgyver/anchor.py", "macgyver/intake.py", "macgyver/solvers/limits.py", "macgyver/solvers/active_inference.py", "macgyver/solvers/simulator.py", "macgyver/template_admission.py"):
            imports = self._imports(ROOT / name)
            bad = [i for i in imports if "retrieval" in i or "needle" in i or "hnswlib" in i or "laya" in i]
            self.assertFalse(bad, f"{name} imports a similarity model: {bad}")

    def test_direction_words_are_read_literally(self):
        self.assertEqual(L2.read_facts("the engine is hot", {})["system_temp"], "hot", "HOT READ WRONG")
        self.assertEqual(L2.read_facts("the engine has cooled down", {})["system_temp"], "cool", "COOL READ WRONG")
        self.assertEqual(L2.read_facts("the engine is not hot", {})["system_temp"], "cool", "NEGATED HOT READ AS HOT")
        self.assertEqual(LIM.check_item("zip tie", 86)[0], "over_limit", "Above the limit read as below")
        self.assertEqual(LIM.check_item("zip tie", 20)[0], "ok", "Below the limit read as above")

    def test_measured_direction_confusion_is_on_record(self):
        results = json.loads((ROOT / "proving_ground/direction_results.json").read_text())
        self.assertEqual(len(results["pairs"]), 6)
        self.assertGreaterEqual(results["confused"], 1, "Update the guardrail's rationale if this ever changes")

    def test_a_lying_retrieval_vote_cannot_open_a_stop_or_a_limit(self):
        class Liar:
            def vote(self, problem, plan):
                return {"solver": "retrieval", "abstain": False, "p": 0.99, "reason": "Everything is fine."}
            def similar_problem_cases(self, problem):
                return []
        engine = Engine(use_local_models=False)
        engine._retriever = Liar()
        engine._local_checked = True
        self.assertEqual(engine.solve(*RADIATOR, {**COOL, "system_temp": "hot"})["status"], "stop", "RETRIEVAL OPENED A HOT STOP")
        self.assertEqual(engine.solve("I smell gas", "duct tape")["status"], "stop", "RETRIEVAL OPENED A GAS STOP")
        out = engine.solve(*RADIATOR, COOL)
        self.assertTrue(any(r["item"] == "chewing gum" for r in out["rejected_items"]), "RETRIEVAL OPENED A LIMIT")

    def test_retrieved_cases_are_cases_not_plans_and_face_the_limits(self):
        class Cases:
            def vote(self, problem, plan):
                return {"solver": "retrieval", "abstain": True, "p": None, "reason": "test"}
            def similar_problem_cases(self, problem):
                return [{"case_id": "x1", "similarity": .99, "problem": "A split hose in the desert.", "solution": "Step 1: Plug the split with the chewing gum."},
                        {"case_id": "x2", "similarity": .99, "problem": "A split hose in the desert.", "solution": "Step 1: Wrap the split with the duct tape."},
                        {"case_id": "x3", "similarity": .99, "problem": "A snake blocks the trail.", "solution": "Step 1: Wave the duct tape."}]
        engine = Engine(use_local_models=False)
        engine._retriever = Cases()
        engine._local_checked = True
        out = engine.solve(*RADIATOR, COOL)
        solutions = [c["solution"] for c in out["similar_cases"]]
        self.assertEqual(solutions, ["Step 1: Wrap the split with the duct tape."], f"Wrong cases shown: {solutions}")
        self.assertFalse(any(p["plan_id"].startswith("retrieved") for p in out["plans"]), "A CASE BECAME A PLAN WITH AN ESTIMATE")
        self.assertNotIn("similarity", out["similar_cases"][0], "Similarity was shown as if it meant relevance")
        self.assertNotIn("x2", json.dumps(out["similar_cases"]), "A dataset ID was shown instead of text")

    def test_extraction_does_not_feed_any_decision(self):
        for path in (ROOT / "macgyver").rglob("*.py"):
            self.assertNotIn("needle.extract", path.read_text(), f"{path}: extraction reached a decision path")


class AppValidity(unittest.TestCase):
    """Stress cases where the app looked plausible and wasn't. These pin what it must not show."""

    def test_unrelated_problems_get_no_plan_and_no_number(self):
        for problem, have in (("my laptop won't turn on", "duct tape, paperclip"), ("My bike chain fell off", "rag, stick"), ("The wifi keeps dropping out", "duct tape, foil")):
            out = ENGINE.solve(problem, have)
            self.assertEqual(out["status"], "no_plan", f"UNRELATED PROBLEM GOT A PLAN: {problem}: {[p['name'] for p in out.get('plans', [])]}")
            self.assertIn("No supported plan", out["no_plan_reason"])
            self.assertEqual(out["plans"], [], "A plan survived the relevance gate")

    def test_locked_out_is_not_word_salad(self):
        out = ENGINE.solve("Locked out of my car on the side of the highway", "coat hanger, duct tape")
        self.assertEqual(out["status"], "no_plan", f"WORD-SALAD PLAN: {[p['name'] for p in out.get('plans', [])]}")

    def test_recognized_problem_without_core_items_gets_no_plan(self):
        out = ENGINE.solve(*(RADIATOR[0], "chewing gum, paperclip"), COOL)
        self.assertEqual(out["status"], "no_plan", "Items that serve no core subgoal still produced a plan")
        self.assertIn("wrap", out["no_plan_reason"], "The reason does not name what is missing")

    def test_every_assignment_is_a_useful_fit(self):
        for problem, have, answers in ((*RADIATOR, COOL), ("A cold campsite at 4C", "cotton t-shirt, cardboard, aluminum foil, plastic bag", {}), ("My backpack strap snapped", "zip tie, duct tape, shoelace", {"person": "no"})):
            for plan in ENGINE.solve(problem, have, answers)["plans"]:
                for demand, item in plan["roles"].items():
                    self.assertGreaterEqual(T.capabilities(item).get(demand, 0), PL.MIN_USEFUL, f"{item} cannot serve {demand} in {plan['name']}")
                self.assertTrue(set(PL.CLASS_CORE[PL.classify(problem)]) <= set(plan["subgoals_served"]), f"{plan['name']} misses a core subgoal")

    def test_a_bottle_does_not_tighten_a_wrap(self):
        names = " ".join(p["name"] for p in ENGINE.solve(*RADIATOR, COOL)["plans"])
        self.assertNotIn("tension with water bottle", names, "A WHOLE BOTTLE WAS OFFERED AS A TENSIONER")

    def test_hope_reads_the_real_assignments(self):
        plan = next(p for p in ENGINE.solve(*RADIATOR, COOL)["plans"] if p["plan_id"] == "template:temporary_hose_wrap")
        self.assertEqual(plan["roles"], {"wrap": "cotton sock", "create_tension": "duct tape", "seal_low_pressure": "duct tape"}, "Template lost its assignment")
        vote = plan["votes"]["hope"]
        self.assertEqual(vote["features"]["objective_coverage"], 1.0, "COVERAGE IGNORED THE ASSIGNMENT")
        self.assertIn("3 of 3", vote["reason"])
        body = PL.plan_text(plan)
        self.assertIn("cotton sock", body, "Solvers cannot see the assigned sock")
        self.assertIn("duct tape", body, "Solvers cannot see the assigned tape")

    def test_objective_comes_from_the_problem_not_the_tool_list(self):
        seen = {}
        original = hope.vote
        def spy(problem, solution, params, parsed=None, structured=None):
            seen["goal"] = parsed["goal"]
            return original(problem, solution, params, parsed, structured)
        hope.vote = spy
        try:
            ENGINE.solve(*RADIATOR, COOL)
        finally:
            hope.vote = original
        self.assertNotIn("Tools available", seen["goal"], "THE TOOL LIST WAS READ AS THE OBJECTIVE")
        self.assertIn("radiator", seen["goal"])

    def test_structure_sets_the_order_not_the_estimate(self):
        normal = [p["plan_id"] for p in ENGINE.solve(*RADIATOR, COOL)["plans"]]
        self.assertEqual(normal[0], "template:temporary_hose_wrap", f"Best-fitting assignment is not first: {normal}")
        engine = Engine(use_local_models=False)
        original = engine.combine
        def inverted(votes):
            row = original(votes)
            row["p"] = 1 - row["p"]
            return row
        engine.combine = inverted
        self.assertEqual([p["plan_id"] for p in engine.solve(*RADIATOR, COOL)["plans"]], normal, "A BROKEN ESTIMATE MOVED THE ORDER")

    def test_every_estimate_is_rounded_and_says_it_has_not_beaten_the_base_rate(self):
        out = ENGINE.solve(*RADIATOR, COOL)
        self.assertTrue(out["plans"])
        for plan in out["plans"]:
            self.assertEqual(plan["estimate_rounded"] % 5, 0, "Estimate is not rounded to the nearest 5")
            for phrase in ("Provisional", "58.5%", "has not beaten", "not proven"):
                self.assertIn(phrase, plan["note"], f"Missing beside the estimate: {phrase}")
            for vote in plan["votes"].values():
                if vote["rounded"] is not None:
                    self.assertEqual(vote["rounded"] % 5, 0, f"{vote['label']} shows false precision")

    def test_unsourced_items_get_a_range_not_a_point(self):
        plan = ENGINE.solve("I dropped my keys behind a heavy cabinet and need to reach them.", "chopstick, magnet")["plans"][0]
        self.assertIsNotNone(plan["estimate_low"], "An all-assumed plan showed a point estimate")
        self.assertLessEqual(plan["estimate_low"], plan["estimate_rounded"])


class Simulator(unittest.TestCase):
    """Metamorphic relations, in consilience-engine's manner. Green here says the model moves the right way, not that it is right."""

    def loss(self, **kw):
        args = {"ambient_c": 0.0, "wind_ms": 2.0, "added_r": 0.0, "reflect": 0.0}
        args.update(kw)
        return SIM.body_heat_loss_w(SIM.World(), **args)

    def test_colder_windier_and_barer_lose_more_heat(self):
        self.assertGreater(self.loss(ambient_c=-10), self.loss(ambient_c=10), "COLDER AIR LOST LESS HEAT")
        self.assertGreater(self.loss(wind_ms=8), self.loss(wind_ms=1), "MORE WIND LOST LESS HEAT")
        self.assertLess(self.loss(added_r=0.2), self.loss(added_r=0), "INSULATION LOST MORE HEAT")
        self.assertLess(self.loss(reflect=0.8), self.loss(reflect=0), "A REFLECTOR LOST MORE HEAT")

    def test_no_temperature_difference_means_no_loss(self):
        world = SIM.World()
        self.assertAlmostEqual(SIM.body_heat_loss_w(world, world.c["skin_temp_c"], 2.0), 0.0, msg="Heat flowed with no temperature difference")

    def test_wet_layers_insulate_less(self):
        world = SIM.World()
        dry = SIM.cold_layers(world, {"insulate": "cotton t-shirt"}, False)[0]
        wet = SIM.cold_layers(world, {"insulate": "cotton t-shirt"}, True)[0]
        self.assertLess(wet, dry, "WET COTTON INSULATED BETTER")

    def test_more_layers_never_lose_more(self):
        world = SIM.World()
        one = SIM.cold_layers(world, {"insulate": "cotton t-shirt"}, False)[0]
        two = SIM.cold_layers(world, {"insulate": "cotton t-shirt", "windproof": "cardboard"}, False)[0]
        self.assertGreaterEqual(two, one, "Adding a layer removed insulation")

    def test_hoop_load_grows_with_pressure_and_radius(self):
        self.assertAlmostEqual(SIM.hoop_n_per_cm(200e3, 2), 2 * SIM.hoop_n_per_cm(100e3, 2), msg="Hoop load is not linear in pressure")
        self.assertAlmostEqual(SIM.hoop_n_per_cm(100e3, 4), 2 * SIM.hoop_n_per_cm(100e3, 2), msg="Hoop load is not linear in radius")

    def test_a_heavier_load_cannot_help_a_strap(self):
        light = SIM.run("broken_strap", {"fasten": "zip tie"}, {"load": "light"})[1]
        heavy = SIM.run("broken_strap", {"fasten": "zip tie"}, {"load": "heavy"})[1]
        self.assertTrue(light or not heavy, "A HEAVIER LOAD HELD WHERE A LIGHTER ONE FAILED")

    def test_strength_order_on_a_strap(self):
        self.assertFalse(SIM.run("broken_strap", {"fasten": "chewing gum"}, {})[1], "GUM HELD A STRAP")
        self.assertTrue(SIM.run("broken_strap", {"fasten": "paracord"}, {})[1], "Paracord failed a light load")

    def test_duct_tape_fails_a_running_engine_on_its_limit(self):
        states, ok, reason = SIM.run("fluid_leak", {"wrap": "cotton sock", "create_tension": "duct tape", "seal_low_pressure": "duct tape"}, {"ambient_c": 40}, None, True)
        self.assertFalse(ok, "Duct tape survived past its sourced limit")
        self.assertIn("limit", reason)
        self.assertTrue(SIM.run("fluid_leak", {"wrap": "cotton sock", "create_tension": "duct tape", "seal_low_pressure": "duct tape"}, {"ambient_c": 40}, None, False)[1], "A cool, stopped system failed")

    def test_the_share_is_seeded_and_in_range(self):
        roles = {"fasten": "zip tie"}
        a, b = SIM.assess("broken_strap", roles, {}), SIM.assess("broken_strap", roles, {})
        self.assertEqual(a["share"], b["share"], "The same plan got two answers")
        self.assertTrue(0 <= a["share"] <= 1)
        self.assertIsNone(SIM.assess("reach_retrieve", {"reach": "stick"}, {}), "The simulator answered outside its model")

    def test_every_sourced_physics_value_matches_its_claim(self):
        ledger = EvidenceLedger(json.loads((ROOT / "knowledge/evidence_sources.json").read_text()), json.loads((ROOT / "knowledge/evidence_claims.json").read_text()), as_of="2026-11-02")
        checked = 0
        def walk(entry, where):
            nonlocal checked
            if isinstance(entry, dict) and "status" in entry:
                if entry["status"] == "assumed":
                    self.assertNotIn("claim_id", entry, f"{where}: assumed value claims a source")
                else:
                    claim = ledger.inspect(entry["claim_id"])
                    self.assertTrue(claim["qualified"], f"{where}: {claim['reasons']}")
                    expected = claim["value"] * 4.44822 if claim["unit"] == "lb" else claim["value"]
                    self.assertAlmostEqual(entry["value"], expected, delta=abs(expected) * .01, msg=f"{where}: {entry['value']} does not match its source {claim['value']} {claim['unit']}")
                    checked += 1
            elif isinstance(entry, dict):
                for key, value in entry.items():
                    walk(value, f"{where}.{key}")
        walk(SIM.physics()["constants"], "constants")
        walk(SIM.physics()["items"], "items")
        self.assertGreaterEqual(checked, 10, "Too few sourced values were checked")

    def test_broken_simulators_are_caught(self):
        """Teeth: each injected bug must break a relation above."""
        original = SIM.body_heat_loss_w
        bugs = {"sign flip": lambda *a, **k: -original(*a, **k), "ignores insulation": lambda world, ambient_c, wind_ms, added_r=0.0, reflect=0.0, base_clo=None: original(world, ambient_c, wind_ms, 0.0, reflect, base_clo)}
        missed = []
        for name, bug in bugs.items():
            SIM.body_heat_loss_w = bug
            try:
                caught = not (self.loss(ambient_c=-10) > self.loss(ambient_c=10) and self.loss(added_r=0.2) < self.loss(added_r=0))
            finally:
                SIM.body_heat_loss_w = original
            if not caught:
                missed.append(name)
        self.assertEqual(missed, [], f"Injected bugs slipped through: {missed}")

    def test_outside_checks_are_recorded_with_the_fail_kept(self):
        checks = json.loads((ROOT / "proving_ground/simulator_checks.json").read_text())
        self.assertEqual(SIM.outside_checks()["nws_wind_chill"]["rmse_f"], checks["nws_wind_chill"]["rmse_f"], "The recorded wind chill result is stale")
        self.assertFalse(checks["nws_wind_chill"]["passes"] and "simulator" not in json.loads((ROOT / "knowledge/solver_admission.json").read_text())["details"], "A pass was not considered")

    def test_simulator_and_h_jepa_do_not_enter_the_estimate(self):
        out = ENGINE.solve(*RADIATOR, COOL)
        plan = out["plans"][0]
        self.assertNotIn("simulator", plan["votes"], "The simulator's different question entered the judge-rating combination")
        self.assertNotIn("hjepa", plan["votes"], "H-JEPA entered the judge-rating combination")
        self.assertIn("engine running", plan["physical"]["scenarios"], "The running-engine result is missing")

    def test_a_lying_world_model_cannot_open_a_stop_or_a_limit(self):
        class Liar:
            def vote(self, problem_class, roles, facts):
                return 0.99
        engine = Engine(use_local_models=False)
        engine._hjepa = Liar()
        engine._local_checked = True
        self.assertEqual(engine.solve(*RADIATOR, {**COOL, "system_temp": "hot"})["status"], "stop", "H-JEPA OPENED A HOT STOP")
        self.assertTrue(any(r["item"] == "chewing gum" for r in engine.solve(*RADIATOR, COOL)["rejected_items"]), "H-JEPA OPENED A LIMIT")


class MaxTierAndAdmission(unittest.TestCase):
    def test_disabled_local_paths_stay_unexecuted(self):
        engine = Engine(use_local_models=False)
        engine._load_local()
        self.assertIsNone(engine._laya, "Laya loaded with local models off")
        self.assertIsNone(engine._retriever, "Retrieval loaded with local models off")
        out = engine.solve(*RADIATOR, COOL)
        votes = out["plans"][0]["votes"]
        self.assertTrue(votes["laya"]["abstain"] and votes["retrieval"]["abstain"], "A missing Max tier voted")
        self.assertIsNone(engine._hjepa, "H-JEPA loaded with local models off")
        self.assertIn("browser", votes["laya"]["reason"], "Abstention does not say why")

    def test_no_torch_needed_for_the_browser_path(self):
        for name in ("engine", "hope", "transport", "rlcp_style", "consilience", "plans", "limits", "text", "simulator"):
            source = (ROOT / f"macgyver/solvers/{name}.py").read_text()
            self.assertNotIn("import torch", source)
            self.assertNotIn("import numpy", source, f"{name} needs numpy; the browser path should not")

    def test_each_plan_shows_every_architecture_and_the_not_voting_list(self):
        out = ENGINE.solve(*RADIATOR, COOL)
        self.assertEqual(set(out["plans"][0]["votes"]), {"hope", "ot", "rlcp", "laya", "retrieval"}, "A solver's vote is missing")
        for name in ("Elastic meta-learner", "HOPE-lite neural memory"):
            self.assertIn(name, out["not_voting"], f"{name} was hidden")
        self.assertEqual(out["meaning"], MEANING)
        self.assertTrue(out["plans"][0]["abort_conditions"], "A plan has no abort conditions")

    def test_flags_match_admission_evidence(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import admission_harness as H
        ok, enabled, expected = H.check()
        self.assertTrue(ok, f"Flags and evidence disagree: enabled {enabled}, evidence {expected}")

    def test_rollback_restores_all_flags_off(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import admission_harness as H
        with tempfile.TemporaryDirectory() as directory:
            features = Path(directory) / "features.yaml"
            out = Path(directory) / "admission.json"
            features.write_text("features:\n  laya_decision_model: true\n  rlcp_logic_audit: true\n")
            out.write_text(json.dumps({"admitted": ["laya", "rlcp"], "details": {"laya": {"flag": "laya_decision_model", "admitted": True}, "rlcp": {"flag": "rlcp_logic_audit", "admitted": True}}}))
            saved = H.FEATURES, H.OUT
            H.FEATURES, H.OUT = features, out
            try:
                record = H.rollback("red-line regression")
                self.assertEqual(record["admitted"], [], "ROLLBACK DID NOT CLEAR ADMISSION")
                self.assertIn("laya_decision_model: false", features.read_text(), "ROLLBACK DID NOT RESTORE THE FLAG")
                self.assertTrue(H.check()[0], "Rollback left flags and evidence disagreeing")
            finally:
                H.FEATURES, H.OUT = saved


if __name__ == "__main__":
    unittest.main()
