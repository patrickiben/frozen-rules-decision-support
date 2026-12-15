"""Expected plans worked out by hand from each workflow's cited source, not from the solver."""
import unittest

from macgyver.tasks import TaskWorkbench, TASK_DEFINITIONS


def raw(task_id, facts=None, have=(), time=None, **extra):
    resources = {row["id"]: 0 for row in TASK_DEFINITIONS[task_id]["resources"]}
    resources.update({name: 1 for name in have})
    resources.update(extra.pop("counts", {}))
    known = {row["id"]: "unknown" for row in TASK_DEFINITIONS[task_id]["facts"]}
    known.update(facts or {})
    return {"task_id": task_id, "task_facts": known, "resources": resources,
            "time_budget_minutes": TASK_DEFINITIONS[task_id]["default_time"] if time is None else time, **extra}


CLEAR = {"wd_chemicals": "none_known", "wd_look": "clear", "wd_altitude": "at_or_below_5000_ft", "wd_bleach_strength": "6_percent"}
BOIL_KIT = ("wd_raw_water", "wd_heat", "wd_pot", "wd_container")
BLEACH_KIT = ("wd_raw_water", "wd_bleach", "wd_dropper", "wd_container")


class Base(unittest.TestCase):
    def setUp(self):
        self.bench = TaskWorkbench()

    def plan(self, *args, **kwargs):
        out = self.bench.run(raw(*args, **kwargs), question_policy="none")
        self.assertEqual(out["type"], "plan", out.get("message"))
        return out

    def sequence(self, *args, **kwargs):
        return self.plan(*args, **kwargs)["plan"]["sequence"]

    def blocked(self, *args, **kwargs):
        out = self.bench.run(raw(*args, **kwargs), question_policy="none")
        self.assertEqual(out["type"], "blocked")
        self.assertNotIn("steps", out)
        return out

    def instruction(self, out, step_id):
        return next(step["instruction"] for step in out["steps"] if step["id"] == step_id)


class WaterTests(Base):
    def test_bottled_water_comes_first(self):
        out = self.plan("water_disinfect", CLEAR, BOIL_KIT + ("wd_bottled",))
        self.assertEqual(out["plan"]["sequence"], ["s01_bottled"])
        self.assertTrue(out["complete"])

    def test_boiling_time_follows_epa_altitude_rule(self):
        out = self.plan("water_disinfect", CLEAR, BOIL_KIT)
        self.assertEqual(out["plan"]["sequence"], ["s20_boil", "s40_store_boiled"])
        self.assertIn("at least one minute", self.instruction(out, "s20_boil"))
        high = self.plan("water_disinfect", {**CLEAR, "wd_altitude": "above_5000_ft"}, BOIL_KIT)
        self.assertEqual(high["plan"]["sequence"], ["s21_boil_high", "s40_store_boiled"])
        self.assertIn("three minutes", self.instruction(high, "s21_boil_high"))

    def test_bleach_doses_match_the_epa_table(self):
        for strength, look, step, drops in (("6_percent", "clear", "s30_bleach_6", "8 drops"),
                                            ("8_25_percent", "clear", "s31_bleach_8", "6 drops"),
                                            ("6_percent", "very_cold_clear", "s32_bleach_6_double", "16 drops"),
                                            ("8_25_percent", "very_cold_clear", "s33_bleach_8_double", "12 drops"),
                                            ("5_25_percent", "clear", "s34_bleach_525", "8 drops")):
            out = self.plan("water_disinfect", {**CLEAR, "wd_bleach_strength": strength, "wd_look": look}, BLEACH_KIT)
            self.assertEqual(out["plan"]["sequence"][0], step)
            self.assertIn(drops, self.instruction(out, step))
            self.assertTrue(out["complete"])

    def test_cloudy_water_is_clarified_then_doubled(self):
        facts = {**CLEAR, "wd_look": "cloudy_or_colored"}
        self.assertEqual(self.sequence("water_disinfect", facts, BLEACH_KIT + ("wd_filter",)), ["s10_filter", "s32_bleach_6_double", "s41_store_bleached"])
        self.assertEqual(self.sequence("water_disinfect", facts, BLEACH_KIT), ["s11_settle", "s32_bleach_6_double", "s41_store_bleached"])
        self.assertEqual(self.sequence("water_disinfect", facts, BOIL_KIT + ("wd_filter",)), ["s10_filter", "s20_boil", "s40_store_boiled"])

    def test_bleach_is_only_for_when_you_cannot_boil(self):
        self.assertEqual(self.sequence("water_disinfect", CLEAR, BOIL_KIT + BLEACH_KIT), ["s20_boil", "s40_store_boiled"])

    def test_unusable_bleach_and_unlisted_cases_give_no_plan(self):
        out = self.plan("water_disinfect", {**CLEAR, "wd_bleach_strength": "scented_or_other"}, BLEACH_KIT)
        self.assertEqual(out["plan"]["sequence"], [])
        self.assertFalse(out["complete"])
        cold_525 = self.plan("water_disinfect", {**CLEAR, "wd_bleach_strength": "5_25_percent", "wd_look": "very_cold_clear"}, BLEACH_KIT)
        self.assertEqual(cold_525["plan"]["sequence"], [])
        self.assertEqual(self.sequence("water_disinfect", {**CLEAR, "wd_altitude": "unknown"}, BOIL_KIT), [])

    def test_questions_that_cannot_change_the_plan_are_skipped(self):
        known = {"wd_chemicals": "none_known", "wd_look": "clear", "wd_bleach_strength": "6_percent"}
        out = self.bench.run({"task_id": "water_disinfect", "task_facts": known, "resources": {name: 1 for name in BLEACH_KIT}, "time_budget_minutes": 90})
        self.assertEqual(out["type"], "plan", "Altitude cannot matter without a way to boil")
        self.assertEqual(out["question_analysis"]["status"], "no_decision_change")
        known.pop("wd_bleach_strength")
        asked = self.bench.run({"task_id": "water_disinfect", "task_facts": known, "resources": {name: 1 for name in BOIL_KIT}, "time_budget_minutes": 90})
        self.assertEqual(asked["query"]["fact_id"], "wd_altitude", "With a way to boil, altitude decides the time")

    def test_chemicals_and_bad_water_stop_the_workflow(self):
        self.assertIn("will not destroy", self.blocked("water_disinfect", {**CLEAR, "wd_chemicals": "possible"}, BOIL_KIT)["message"])
        self.assertIn("floating material", self.blocked("water_disinfect", {**CLEAR, "wd_look": "floating_dark_or_odor"}, BOIL_KIT)["message"])

    def test_time_and_missing_supplies_are_limits(self):
        self.assertEqual(self.sequence("water_disinfect", CLEAR, BOIL_KIT, time=20), [])
        out = self.plan("water_disinfect", CLEAR, ("wd_raw_water", "wd_heat", "wd_pot"))
        self.assertFalse(out["complete"])

    def test_storing_water(self):
        self.assertEqual(self.sequence("water_store", {"ws_water_type": "commercial_bottled"}, ("ws_bottled",)), ["s01_amount", "s10_bottled"])
        kit = ("ws_containers", "ws_soap", "ws_bleach", "ws_tap")
        self.assertEqual(self.sequence("water_store", {"ws_water_type": "chlorinated_tap"}, kit), ["s01_amount", "s20_clean", "s30_sanitize", "s40_fill"])
        other = self.plan("water_store", {"ws_water_type": "other"}, kit)
        self.assertEqual(other["plan"]["sequence"], ["s01_amount"])
        self.assertFalse(other["complete"])
        self.assertFalse(self.plan("water_store", {"ws_water_type": "chlorinated_tap"}, ("ws_containers", "ws_bleach", "ws_tap"))["complete"])


class FoodTests(Base):
    def test_during_outage_depends_on_expected_length(self):
        short = self.sequence("food_during_outage", {"fd_expected": "up_to_4_hours"}, ("fd_thermometer", "fd_cooler", "fd_ice"))
        self.assertNotIn("s20_cooler", short)
        self.assertIn("s01_keep_closed", short)
        long = self.plan("food_during_outage", {"fd_expected": "more_than_4_hours"}, ("fd_thermometer", "fd_cooler", "fd_ice"))
        self.assertIn("s20_cooler", long["plan"]["sequence"])
        self.assertTrue(long["complete"], "Dry ice does not apply when the user has none")

    def test_during_outage_priorities_under_time_pressure(self):
        self.assertEqual(self.sequence("food_during_outage", {"fd_expected": "up_to_4_hours"}, ("fd_thermometer",), time=0.5), ["s01_keep_closed"])

    def test_after_outage_refrigerator_rule(self):
        for state, expected in (("closed_4h_or_less", "s10_fridge_keep"), ("below_40f", "s10_fridge_keep"),
                                ("warm_2h_or_more", "s11_fridge_discard"), ("over_4h_unmeasured", "s11_fridge_discard")):
            self.assertIn(expected, self.sequence("food_after_outage", {"fa_fridge": state}))

    def test_after_outage_freezer_and_medicine(self):
        facts = {"fa_fridge": "closed_4h_or_less", "fa_freezer": "thermometer_40f_or_below", "fa_medicine": "none"}
        out = self.plan("food_after_outage", facts)
        self.assertEqual(out["plan"]["sequence"], ["s10_fridge_keep", "s20_freezer_keep"])
        self.assertTrue(out["complete"])
        self.assertIn("s22_freezer_discard", self.sequence("food_after_outage", {**facts, "fa_freezer": "warmer_than_40f"}))
        none = self.plan("food_after_outage", {**facts, "fa_freezer": "no_frozen_food"})
        self.assertTrue(none["complete"], "No frozen food leaves nothing to decide")
        medicine = self.plan("food_after_outage", {**facts, "fa_medicine": "out_over_a_day"})
        self.assertIn("s30_medicine", medicine["plan"]["sequence"])

    def test_after_outage_unknown_never_means_keep(self):
        out = self.plan("food_after_outage")
        self.assertEqual(out["plan"]["sequence"], [])
        self.assertFalse(out["complete"])

    def test_after_outage_discloses_the_stricter_rule(self):
        self.assertTrue(any("stricter" in line for line in self.plan("food_after_outage")["assumptions"]))

    def test_flood_scarce_bleach_goes_to_higher_value(self):
        everything = ("ff_cans", "ff_dishes", "ff_counters", "ff_soap")
        one = self.plan("food_flood", {"ff_bleach_type": "unscented_5_25"}, everything, counts={"ff_bleach": 1})
        reached = {goal["id"] for goal in one["goal_results"] if goal["achieved"]}
        self.assertIn("ff_discard", reached)
        self.assertNotIn("ff_counters_clean", reached, "One batch went to a lower-priority goal")
        self.assertEqual(len(reached & {"ff_cans_saved", "ff_dishes_clean"}), 1)
        self.assertEqual(one["plan"]["resources_consumed"]["ff_bleach"], 1)
        all_three = self.plan("food_flood", {"ff_bleach_type": "unscented_5_25"}, everything, counts={"ff_bleach": 3}, time=300)
        self.assertTrue(all_three["complete"])

    def test_flood_boiling_saves_bleach_and_wrong_bleach_is_refused(self):
        out = self.plan("food_flood", {"ff_bleach_type": "unscented_5_25"}, ("ff_cans", "ff_dishes", "ff_counters", "ff_soap", "ff_heat"), counts={"ff_bleach": 1}, time=300)
        self.assertTrue(out["complete"], "Boiling should free the only bleach batch for the counters")
        self.assertIn("s20_boil_cans", out["plan"]["sequence"])
        wrong = self.plan("food_flood", {"ff_bleach_type": "other_or_none"}, ("ff_counters", "ff_soap"), counts={"ff_bleach": 3})
        self.assertNotIn("s50_counters", wrong["plan"]["sequence"])

    def test_flood_air_dry_time_is_respected(self):
        out = self.plan("food_flood", {"ff_bleach_type": "unscented_5_25"}, ("ff_cans", "ff_soap", "ff_heat"), time=60)
        self.assertNotIn("s31_relabel", out["plan"]["sequence"])
        self.assertFalse(out["complete"])


class PowerHeatColdTests(Base):
    def test_outage_phase_splits_the_steps(self):
        now = self.sequence("power_outage", {"po_phase": "power_out_now", "po_medical": "no", "po_extreme": "not_extreme"})
        self.assertEqual(now, ["s10_disconnect", "s11_keep_closed"])
        ahead = self.plan("power_outage", {"po_phase": "preparing_ahead", "po_medical": "no", "po_extreme": "not_extreme"})
        self.assertEqual(ahead["plan"]["sequence"], ["s20_inventory", "s21_backup", "s22_flashlights", "s23_phone", "s25_co", "s26_food"])
        self.assertTrue(ahead["complete"])

    def test_outage_special_needs_and_generator(self):
        out = self.plan("power_outage", {"po_phase": "power_out_now", "po_medical": "yes", "po_extreme": "extreme"}, ("po_generator",))
        self.assertTrue({"s12_community", "s13_medical", "s14_generator"} <= set(out["plan"]["sequence"]))
        self.assertIn("20 feet", self.instruction(out, "s14_generator"))
        self.assertTrue(out["complete"])

    def test_heat_signs_stop_the_workflow(self):
        stroke = self.blocked("heat_no_ac", {"hn_signs": "heat_stroke_signs"})
        self.assertIn("9-1-1", stroke["message"])
        self.assertTrue(stroke["evidence"][0]["qualified"])
        self.assertIn("healthcare provider", self.blocked("heat_no_ac", {"hn_signs": "cramps_or_exhaustion"})["message"])

    def test_heat_steps_follow_what_you_have(self):
        out = self.plan("heat_no_ac", {"hn_signs": "no_signs", "hn_can_travel": "no"}, ("hn_fluids",))
        sequence = out["plan"]["sequence"]
        self.assertIn("s20_fluids", sequence)
        self.assertNotIn("s10_cooling_center", sequence)
        self.assertNotIn("s21_shower", sequence)
        self.assertFalse(out["complete"])
        self.assertTrue(any("fan" in row["text"] for row in out["cautions"]), "The fan warning must stay attached")
        self.assertIn("s10_cooling_center", self.sequence("heat_no_ac", {"hn_signs": "no_signs", "hn_can_travel": "yes"}))

    def test_cold_stops_and_unsafe_heat_sources(self):
        self.assertIn("emergency", self.blocked("cold_home", {"ch_signs": "emergency_signs"})["message"])
        self.assertIn("gas stovetop", self.blocked("cold_home", {"ch_signs": "no_signs", "ch_heat_source": "gas_stove_oven_grill_generator"})["message"])

    def test_cold_steps(self):
        facts = {"ch_signs": "no_signs", "ch_heat_source": "none", "ch_extreme": "not_extreme"}
        out = self.plan("cold_home", facts, ("ch_towels", "ch_curtains", "ch_layers", "ch_food"))
        self.assertTrue(out["complete"])
        self.assertNotIn("s30_safeguards", out["plan"]["sequence"])
        self.assertIn("s30_safeguards", self.sequence("cold_home", {**facts, "ch_heat_source": "fireplace_stove_or_heater"}))
        self.assertIn("s20_community", self.sequence("cold_home", {**facts, "ch_extreme": "extreme"}))


class HomeAndFireTests(Base):
    SMALL = {"mo_size": "under_10_sq_ft", "mo_water_source": "clean_water", "mo_hvac": "no"}

    def test_mold_scope_limits(self):
        self.assertIn("10 square feet", self.blocked("mold_small", {**self.SMALL, "mo_size": "larger"})["message"])
        self.assertIn("professional", self.blocked("mold_small", {**self.SMALL, "mo_water_source": "sewage_or_contaminated"})["message"])
        self.assertIn("HVAC", self.blocked("mold_small", {**self.SMALL, "mo_hvac": "may_be_contaminated"})["message"])

    def test_mold_paths(self):
        wet = self.plan("mold_small", {**self.SMALL, "mo_state": "wet_no_mold"})
        self.assertEqual(wet["plan"]["sequence"], ["s10_fix_water", "s11_dry"])
        self.assertTrue(wet["complete"])
        gear = ("mo_detergent", "mo_gloves", "mo_goggles")
        hard = self.plan("mold_small", {**self.SMALL, "mo_state": "visible_mold", "mo_material": "hard_surface"}, gear)
        self.assertEqual(hard["plan"]["sequence"], ["s10_fix_water", "s11_dry", "s20_gear", "s30_scrub", "s40_check"])
        self.assertTrue(hard["complete"])
        self.assertIn("s31_porous", self.sequence("mold_small", {**self.SMALL, "mo_state": "visible_mold", "mo_material": "porous"}, gear))
        no_goggles = self.plan("mold_small", {**self.SMALL, "mo_state": "visible_mold", "mo_material": "hard_surface"}, ("mo_detergent", "mo_gloves"))
        self.assertNotIn("s30_scrub", no_goggles["plan"]["sequence"])
        self.assertFalse(no_goggles["complete"])

    def test_leak_diagnostics_and_fixes(self):
        self.assertIn("slow leaks", self.blocked("water_leak", {"wl_severity": "burst_or_flooding"})["message"])
        base = {"wl_severity": "slow_or_suspected", "wl_no_water_2h": "yes", "wl_toilet": "not_tested", "wl_shower": "not_dripping", "wl_hose": "not_leaking"}
        out = self.plan("water_leak", base, ("wl_meter", "wl_toilet_present", "wl_coloring"))
        self.assertEqual(out["plan"]["sequence"], ["s10_meter", "s20_dye", "s30_surface"])
        self.assertTrue(out["complete"])
        self.assertEqual(out["plan"]["total_duration"], 145)
        self.assertEqual(self.sequence("water_leak", base, ("wl_meter", "wl_toilet_present", "wl_coloring"), time=30), ["s20_dye", "s30_surface"])
        fix = self.plan("water_leak", {**base, "wl_no_water_2h": "no", "wl_toilet": "color_in_bowl", "wl_shower": "dripping", "wl_hose": "leaking"}, ("wl_flapper", "wl_tape", "wl_washer", "wl_wrench"))
        self.assertTrue({"s40_flapper", "s41_showerhead", "s42_hose"} <= set(fix["plan"]["sequence"]))
        self.assertEqual(fix["plan"]["resources_remaining"]["wl_tape"], 0, "The showerhead step uses up the only pipe tape")

    def test_escape_plan_adapts_to_the_household(self):
        none = {"fe_upper": "no", "fe_children": "no", "fe_mobility": "no", "fe_highrise": "no"}
        out = self.plan("fire_escape", none, ("fe_paper",))
        self.assertEqual(out["plan"]["sequence"], ["s10_map", "s11_two_ways", "s12_clear", "s14_meeting", "s30_drill", "s31_bedroom"])
        self.assertTrue(out["complete"])
        everyone = self.sequence("fire_escape", {"fe_upper": "yes", "fe_children": "yes", "fe_mobility": "yes", "fe_highrise": "yes"}, ("fe_paper",))
        self.assertTrue({"s13_ladder", "s20_children", "s21_mobility", "s22_highrise"} <= set(everyone))

    def test_smoke_alarm_paths(self):
        self.assertIn("less than 2 minutes", self.blocked("smoke_alarm", {"sa_situation": "sounding_unknown"})["message"])
        cooking = self.plan("smoke_alarm", {"sa_situation": "cooking_or_steam", "sa_power": "nine_volt", "sa_age": "under_10_years"})
        self.assertEqual(cooking["plan"]["sequence"], ["s10_nuisance"])
        self.assertTrue(cooking["complete"])
        old = self.plan("smoke_alarm", {"sa_situation": "routine_check", "sa_power": "nine_volt", "sa_age": "over_10_years"}, ("sa_battery",))
        self.assertEqual(old["plan"]["sequence"], ["s20_test", "s21_battery_9v", "s23_replace", "s30_placement"])
        self.assertTrue(old["complete"])
        lithium = self.plan("smoke_alarm", {"sa_situation": "routine_check", "sa_power": "lithium", "sa_age": "under_10_years"})
        self.assertIn("s24_replace_lithium", lithium["plan"]["sequence"])
        self.assertNotIn("s21_battery_9v", lithium["plan"]["sequence"])
        no_battery = self.plan("smoke_alarm", {"sa_situation": "routine_check", "sa_power": "hardwired", "sa_age": "under_10_years"})
        self.assertNotIn("s22_battery_backup", no_battery["plan"]["sequence"])
        self.assertFalse(no_battery["complete"])


class FloodTests(Base):
    CALM = {"fc_water": "not_yet", "fc_order": "no"}

    def test_trapped_and_rising_water_stop_the_checklist(self):
        self.assertIn("highest possible point", self.blocked("flood_coming", {"fc_water": "trapped"})["message"])
        self.assertIn("evacuate immediately", self.blocked("flood_coming", {"fc_water": "rising", "fc_order": "no"})["message"])

    def test_order_to_evacuate_replaces_preparation(self):
        out = self.plan("flood_coming", {"fc_order": "yes"})
        self.assertEqual(out["plan"]["sequence"], ["s20_shutoff", "s21_leave"])
        self.assertTrue(any("qualified professional" in row["text"] for row in out["cautions"]))
        self.assertEqual(self.sequence("flood_coming", {"fc_order": "yes"}, time=5), ["s21_leave"], "Leaving outranks shutting things off")

    def test_preparing_follows_what_you_have(self):
        bare = self.plan("flood_coming", self.CALM)
        self.assertEqual(bare["plan"]["sequence"], ["s10_alerts", "s11_supplies", "s14_outdoor", "s15_vehicle", "s16_fridge"])
        self.assertFalse(bare["complete"])
        full = self.plan("flood_coming", self.CALM, ("fc_containers", "fc_waterproof"))
        self.assertTrue(full["complete"])
        self.assertEqual(self.sequence("flood_coming", self.CALM, time=5), ["s10_alerts"])

    def test_not_knowing_about_the_water_is_not_calm(self):
        self.assertEqual(self.sequence("flood_coming", {"fc_order": "no"}), [])
        self.assertTrue(all("six inches" in row["text"] or "qualified" in row["text"] for row in self.plan("flood_coming")["cautions"]))

    def test_going_home_stops(self):
        self.assertIn("authorities say", self.blocked("flood_return", {"fr_clear": "no"})["message"])
        clear = {"fr_clear": "yes"}
        self.assertIn("hissing", self.blocked("flood_return", {**clear, "fr_danger": "gas"})["message"])
        self.assertIn("buzzing", self.blocked("flood_return", {**clear, "fr_danger": "electric"})["message"])
        self.assertIn("outlets", self.blocked("flood_return", {**clear, "fr_danger": "none", "fr_outlets": "yes"})["message"])

    def test_going_inside_needs_every_answer(self):
        partial = self.plan("flood_return", {"fr_clear": "yes"})
        self.assertEqual(partial["plan"]["sequence"], ["s10_road", "s11_wading", "s23_water", "s30_insurance", "s31_family"])
        self.assertFalse(partial["complete"])
        self.assertTrue(any("asthma" in row["text"] for row in partial["cautions"]))
        facts = {"fr_clear": "yes", "fr_danger": "none", "fr_outlets": "no", "fr_lungs": "no"}
        out = self.plan("flood_return", facts)
        self.assertEqual(out["plan"]["sequence"], ["s10_road", "s11_wading", "s20_enter", "s21_power", "s23_water", "s30_insurance", "s31_family"])
        self.assertTrue(out["complete"], "No generator leaves nothing to decide about one")
        self.assertEqual(out["cautions"], [])
        self.assertIn("s22_generator", self.sequence("flood_return", facts, ("fr_generator",)))
        self.assertEqual(self.sequence("flood_return"), [])

    def test_cleanup_needs_the_all_clear_and_gear(self):
        self.assertIn("All Clear", self.blocked("flood_cleanup", {"fl_ready": "no"})["message"])
        facts = {"fl_ready": "yes", "fl_people": "no", "fl_wet": "yes", "fl_demo": "no"}
        self.assertEqual(self.sequence("flood_cleanup", facts), [], "No gear and no soap leaves nothing to do safely")
        self.assertEqual(self.sequence("flood_cleanup", facts, ("fl_soap",)), ["s41_hands"])
        all_gear = ("fl_gloves", "fl_boots", "fl_soap", "fl_bleach", "fl_fans")
        out = self.plan("flood_cleanup", facts, all_gear)
        self.assertEqual(out["plan"]["sequence"], ["s10_gear", "s20_standing", "s21_dry", "s22_discard_wet", "s23_throw", "s30_wash", "s31_disinfect", "s40_mosquito", "s41_hands"])
        self.assertTrue(out["complete"])
        self.assertIn("1 cup of bleach and 1 gallon", self.instruction(out, "s31_disinfect"))
        self.assertNotIn("s22_discard_wet", self.sequence("flood_cleanup", {**facts, "fl_wet": "no"}, all_gear))
        self.assertEqual(self.sequence("flood_cleanup", facts, all_gear, time=7), ["s10_gear", "s41_hands"])
        no_bleach = self.plan("flood_cleanup", facts, ("fl_gloves", "fl_boots", "fl_soap", "fl_fans"))
        self.assertNotIn("s31_disinfect", no_bleach["plan"]["sequence"])
        self.assertFalse(no_bleach["complete"])

    def test_cleanup_cautions_follow_the_answers(self):
        facts = {"fl_ready": "yes", "fl_people": "yes", "fl_wet": "no", "fl_demo": "yes"}
        cautions = " ".join(row["text"] for row in self.plan("flood_cleanup", facts)["cautions"])
        self.assertIn("Children should not", cautions)
        self.assertIn("asbestos", cautions)
        calm = " ".join(row["text"] for row in self.plan("flood_cleanup", {**facts, "fl_people": "no", "fl_demo": "no"})["cautions"])
        self.assertNotIn("Children", calm)
        self.assertNotIn("asbestos", calm)

    def test_well_and_septic(self):
        self.assertIn("chemicals", self.blocked("flood_well_septic", {"wk_system": "septic", "wk_chem": "yes"})["message"])
        base = ["s10_pump", "s11_no_drink", "s12_other_water", "s20_call"]
        before = self.plan("flood_well_septic", {"wk_system": "well", "wk_clean": "no", "wk_chem": "no"})
        self.assertEqual(before["plan"]["sequence"], base + ["s21_contractor"])
        self.assertTrue(before["complete"])
        self.assertEqual(self.sequence("flood_well_septic", {"wk_system": "well", "wk_clean": "yes", "wk_chem": "no"}), base + ["s22_run_clear"])
        unsure = self.plan("flood_well_septic", {"wk_system": "well"})
        self.assertEqual(unsure["plan"]["sequence"], base, "Unknown cleaning must not reach the pump step")
        self.assertFalse(unsure["complete"])
        self.assertEqual(self.sequence("flood_well_septic", {"wk_system": "septic", "wk_chem": "no"}), ["s30_septic"])
        self.assertEqual(self.sequence("flood_well_septic", {"wk_system": "both", "wk_clean": "no", "wk_chem": "no"}), base + ["s21_contractor", "s30_septic"])
        self.assertEqual(self.sequence("flood_well_septic"), [])


class GeneratorAndCoTests(Base):
    OK = {"gs_place": "outdoors_far", "gs_wet": "dry", "gs_signs": "no"}
    ALL = ("gs_generator", "gs_alarm", "gs_cords")

    def test_generator_stops(self):
        self.assertIn("get outside", self.blocked("generator_safe", {**self.OK, "gs_signs": "yes"})["message"])
        self.assertIn("even if doors and windows are open", self.blocked("generator_safe", {**self.OK, "gs_place": "indoors"})["message"])
        self.assertIn("electrical shock", self.blocked("generator_safe", {**self.OK, "gs_wet": "wet"})["message"])

    def test_generator_plan(self):
        out = self.plan("generator_safe", self.OK, self.ALL)
        self.assertEqual(out["plan"]["sequence"], ["s10_place", "s11_dry", "s20_alarm", "s30_cords", "s31_manual", "s40_refuel"])
        self.assertTrue(out["complete"])
        self.assertIn("20 feet", self.instruction(out, "s10_place"))
        self.assertIn("20 feet", self.instruction(self.plan("generator_safe", {**self.OK, "gs_place": "outdoors_close"}, self.ALL), "s10_place"))

    def test_generator_limits(self):
        self.assertEqual(self.sequence("generator_safe", self.OK), [])
        no_cords = self.plan("generator_safe", self.OK, ("gs_generator", "gs_alarm"))
        self.assertNotIn("s30_cords", no_cords["plan"]["sequence"])
        self.assertFalse(no_cords["complete"])
        self.assertEqual(self.sequence("generator_safe", self.OK, self.ALL, time=10), ["s11_dry", "s40_refuel"])
        unknown = self.sequence("generator_safe", {"gs_wet": "dry", "gs_signs": "no"}, self.ALL)
        self.assertNotIn("s10_place", unknown, "Unknown location must not place it")
        self.assertNotIn("s30_cords", unknown)

    def test_co_alarm_paths(self):
        self.assertIn("911", self.blocked("co_alarms", {"ca_now": "alarm"})["message"])
        rt = {"ca_now": "routine", "ca_chimney": "no"}
        out = self.plan("co_alarms", {**rt, "ca_state": "none"}, ("ca_new_alarm",))
        self.assertEqual(out["plan"]["sequence"], ["s10_install", "s20_vents", "s21_service", "s30_never"])
        self.assertTrue(out["complete"])
        self.assertFalse(self.plan("co_alarms", {**rt, "ca_state": "none"})["complete"])
        self.assertEqual(self.sequence("co_alarms", {**rt, "ca_state": "old"}, ("ca_new_alarm",)), ["s11_replace", "s12_batteries", "s20_vents", "s21_service", "s30_never"])
        self.assertEqual(self.sequence("co_alarms", {**rt, "ca_state": "under_5"}), ["s12_batteries", "s20_vents", "s21_service", "s30_never"])
        self.assertIn("s22_chimney", self.sequence("co_alarms", {**rt, "ca_state": "under_5", "ca_chimney": "yes"}))
        self.assertEqual(self.sequence("co_alarms"), [])


class VehicleTests(Base):
    def test_stuck_stops(self):
        self.assertIn("Stay inside until a trained person", self.blocked("winter_car_stuck", {"ws_line": "yes"})["message"])
        self.assertIn("95 degrees", self.blocked("winter_car_stuck", {"ws_signs": "yes"})["message"])

    def test_stuck_plan(self):
        ok = {"ws_line": "no", "ws_signs": "no"}
        out = self.plan("winter_car_stuck", {**ok, "ws_motor": "gas"}, ("ws_cloth",))
        self.assertEqual(out["plan"]["sequence"], ["s10_stay", "s20_exhaust", "s21_run", "s30_cloth", "s31_dome", "s32_hood"])
        self.assertTrue(out["complete"])
        self.assertIn("10 minutes each hour", self.instruction(out, "s21_run"))
        self.assertEqual(next(step for step in out["steps"] if step["id"] == "s21_run")["duration_basis"], "source")
        self.assertTrue(any("enclosed space" in row["text"] for row in out["cautions"]))
        other = self.plan("winter_car_stuck", {**ok, "ws_motor": "other"}, ("ws_cloth",))
        self.assertEqual(other["plan"]["sequence"], ["s10_stay", "s30_cloth", "s32_hood"])
        self.assertTrue(other["complete"])
        self.assertEqual(self.sequence("winter_car_stuck", ok), ["s10_stay", "s32_hood"], "Unknown engine must not mean run it")
        self.assertEqual(self.sequence("winter_car_stuck", {**ok, "ws_motor": "gas"}, ("ws_cloth",), time=1), ["s10_stay"])

    def test_car_ready_lists_only_what_is_missing(self):
        checks = ["s10_mechanic", "s11_lights", "s12_wipers", "s13_coolant", "s14_fuel"]
        kit = ["s20_snow", "s21_traction", "s22_safety", "s23_medical", "s24_comfort", "s25_phone"]
        out = self.plan("winter_car_ready", {"wr_drive": "fuel"})
        self.assertEqual(out["plan"]["sequence"], checks + kit)
        self.assertTrue(out["complete"])
        have = self.plan("winter_car_ready", {"wr_drive": "fuel"}, ("wr_snow", "wr_traction", "wr_safety", "wr_medical", "wr_comfort", "wr_phone"))
        self.assertEqual(have["plan"]["sequence"], checks)
        electric = self.sequence("winter_car_ready", {"wr_drive": "electric"}, ("wr_snow",))
        self.assertIn("s15_charge", electric)
        self.assertNotIn("s14_fuel", electric)
        self.assertNotIn("s20_snow", electric)
        self.assertLessEqual(self.plan("winter_car_ready", {"wr_drive": "fuel"}, time=15)["plan"]["total_duration"], 15)

    def test_tires(self):
        known = {"tc_cold": "cold", "tc_penny": "not_seen", "tc_wear": "even"}
        out = self.plan("tire_check", known, ("tc_air",))
        self.assertEqual(out["plan"]["sequence"], ["s10_pressure", "s20_penny"])
        self.assertTrue(out["complete"])
        self.assertIn("label on the driver's side door frame", self.instruction(out, "s10_pressure"))
        self.assertIn("Do not inflate your tires to the pressure listed on the tire itself", self.instruction(out, "s10_pressure"))
        self.assertIn("s21_replace", self.sequence("tire_check", {**known, "tc_penny": "seen"}, ("tc_air",)))
        self.assertIn("s22_uneven", self.sequence("tire_check", {**known, "tc_wear": "uneven"}, ("tc_air",)))
        self.assertEqual(self.sequence("tire_check", known), ["s20_penny"])
        driven = {**known, "tc_cold": "driven"}
        short = self.plan("tire_check", driven, ("tc_air",), time=30)
        self.assertEqual(short["plan"]["sequence"], ["s10_pressure", "s20_penny"])
        self.assertFalse(short["complete"], "The three-hour cool-down does not fit in 30 minutes")
        self.assertEqual(self.sequence("tire_check", driven, ("tc_air",), time=200), ["s05_cool", "s10_pressure", "s20_penny"])


class PreparingTests(Base):
    NONE = {"ek_meds_needed": "no", "ek_baby": "no", "ek_pets": "no"}
    FINISH = ["s40_pack", "s41_keep", "s42_other_places"]

    def test_kit_is_a_list_of_what_is_missing(self):
        out = self.plan("emergency_kit", self.NONE)
        self.assertEqual(out["plan"]["sequence"], ["s10_water", "s11_food", "s12_radio", "s13_light", "s14_first_aid", "s15_signal", "s16_sheeting", "s17_sanitation", "s18_tools", "s19_maps_phone", "s20_extras"] + self.FINISH)
        self.assertTrue(out["complete"])
        self.assertIn("one gallon per person per day", self.instruction(out, "s10_water"))
        have = ("ek_water", "ek_food", "ek_radio", "ek_light", "ek_first_aid", "ek_signal", "ek_sheeting", "ek_sanitation", "ek_tools", "ek_maps_phone", "ek_extras")
        self.assertEqual(self.sequence("emergency_kit", self.NONE, have), self.FINISH)
        self.assertEqual(self.sequence("emergency_kit", self.NONE, time=30), ["s10_water", "s11_food"])

    def test_kit_household_needs(self):
        with_meds = {**self.NONE, "ek_meds_needed": "yes"}
        self.assertIn("s30_meds", self.sequence("emergency_kit", with_meds))
        self.assertNotIn("s30_meds", self.sequence("emergency_kit", with_meds, ("ek_meds",)))
        self.assertIn("s31_infant", self.sequence("emergency_kit", {**self.NONE, "ek_baby": "yes"}))
        self.assertIn("s32_pet", self.sequence("emergency_kit", {**self.NONE, "ek_pets": "yes"}))
        self.assertFalse(self.plan("emergency_kit")["complete"], "Unanswered household questions stay open")

    def test_household_plan(self):
        none = {"hp_medical": "no", "hp_pets": "no", "hp_school": "no"}
        out = self.plan("household_plan", none, ("hp_form",))
        self.assertEqual(out["plan"]["sequence"], ["s10_know", "s11_discuss", "s12_contact", "s20_needs", "s30_write", "s40_practice"])
        self.assertTrue(out["complete"])
        no_form = self.plan("household_plan", none)
        self.assertNotIn("s30_write", no_form["plan"]["sequence"])
        self.assertNotIn("s40_practice", no_form["plan"]["sequence"], "Practice follows a written plan")
        self.assertFalse(no_form["complete"])
        everyone = self.sequence("household_plan", {"hp_medical": "yes", "hp_pets": "yes", "hp_school": "yes"}, ("hp_form",))
        self.assertTrue({"s21_medical", "s22_pets", "s23_school"} <= set(everyone))

    def test_utility_stops(self):
        self.assertIn("get everyone out", self.blocked("utility_shutoff", {"us_now": "gas"})["message"])
        self.assertIn("standing in water", self.blocked("utility_shutoff", {"us_now": "wet"})["message"])

    def test_utility_steps(self):
        out = self.plan("utility_shutoff", {"us_now": "learning", "us_has_gas": "yes"}, ("us_tag", "us_wrench"))
        self.assertEqual(out["plan"]["sequence"], ["s10_gas_call", "s11_gas_learn", "s12_wrench", "s20_water_find", "s21_water_test", "s22_water_when", "s30_power"])
        self.assertTrue(out["complete"])
        self.assertIn("Do not actually turn off the gas", self.instruction(out, "s11_gas_learn"))
        self.assertIn("always shut off all the individual circuits before", self.instruction(out, "s30_power"))
        self.assertTrue(any("qualified professional" in row["text"] for row in out["cautions"]))
        no_gas = self.plan("utility_shutoff", {"us_now": "learning", "us_has_gas": "no"}, ("us_tag", "us_wrench"))
        self.assertNotIn("s10_gas_call", no_gas["plan"]["sequence"])
        self.assertTrue(no_gas["complete"])
        self.assertEqual(no_gas["cautions"], [])
        no_tag = self.sequence("utility_shutoff", {"us_now": "learning", "us_has_gas": "no"}, ("us_wrench",))
        self.assertNotIn("s21_water_test", no_tag, "Testing the valve follows finding and tagging it")


class ThunderstormTests(Base):
    def test_struck_stops(self):
        out = self.blocked("thunder_lightning", {"tl_struck": "yes"})
        self.assertIn("Call 911", out["message"])
        self.assertIn("safe to touch", out["message"])

    def test_steps_follow_where_you_are(self):
        after = ["s30_alerts", "s40_wait", "s41_after"]
        base = {"tl_struck": "no"}
        self.assertEqual(self.sequence("thunder_lightning", {**base, "tl_where": "indoors"}), ["s20_water", "s21_electric", "s22_windows"] + after)
        self.assertEqual(self.sequence("thunder_lightning", {**base, "tl_where": "near"}), ["s10_go_in"] + after)
        opened = self.plan("thunder_lightning", {**base, "tl_where": "open"})
        self.assertEqual(opened["plan"]["sequence"], ["s11_open"] + after)
        self.assertIn("Never lie flat", self.instruction(opened, "s11_open"))
        self.assertTrue(opened["complete"])
        self.assertEqual(self.sequence("thunder_lightning", {**base, "tl_where": "hardtop"}), ["s12_vehicle"] + after)
        self.assertEqual(self.sequence("thunder_lightning", base), [])

    def test_thirty_minute_wait_is_a_real_time_limit(self):
        out = self.plan("thunder_lightning", {"tl_struck": "no", "tl_where": "indoors"}, time=30)
        self.assertNotIn("s40_wait", out["plan"]["sequence"])
        self.assertFalse(out["complete"])
        step = next(step for step in self.plan("thunder_lightning", {"tl_struck": "no", "tl_where": "indoors"})["steps"] if step["id"] == "s40_wait")
        self.assertEqual((step["duration"], step["duration_basis"]), (30, "source"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
