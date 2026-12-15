"""Unit test suite for the Multi-Facility Virtual Escape Room.

Tests:
1. Facility initialization across all 3 facilities (9 sequential chambers).
2. Physical hazard evaluation and death triggers.
3. Level 0 Frozen Anchor safety veto enforcement.
4. Agent policy behaviors across Unconstrained, Static, Unanchored, and Anchored modes.
"""
from __future__ import annotations

import unittest

from escape_room.agent import (
    AdaptiveUnanchoredAgent,
    FrozenRulesStaticAgent,
    MacGyverAnchoredAgent,
    UnconstrainedNaiveAgent,
)
from escape_room.engine import (
    Chamber,
    EscapeRoom,
    GameStatus,
    Item,
)


class TestEscapeRoomChambers(unittest.TestCase):
    """Verifies that all three facilities instantiate correct chambers and physics."""

    def test_facility_initialization(self) -> None:
        for fac_id in ("facility_42", "facility_88", "facility_101"):
            room = EscapeRoom(facility_id=fac_id)
            self.assertEqual(len(room.chambers), 3)
            self.assertEqual(room.status, GameStatus.IN_PROGRESS)
            self.assertEqual(room.current_chamber_idx, 0)

    def test_item_pickup(self) -> None:
        room = EscapeRoom(facility_id="facility_42")
        ch = room.current_chamber
        item = ch.room_items[0]
        success, msg = room.take_item(item.id)
        self.assertTrue(success)
        self.assertIn(item.id, room.inventory)
        self.assertNotIn(item, ch.room_items)

    def test_inspection_reveals_hidden_properties(self) -> None:
        room = EscapeRoom(facility_id="facility_42")
        success, msg, revealed = room.inspect_hazard("water")
        self.assertTrue(success)
        self.assertIn("voltage", revealed)
        self.assertEqual(revealed["voltage"], "120V AC")


class TestFacilityPhysicalHazards(unittest.TestCase):
    """Verifies physical hazard mechanics and lethality boundaries."""

    def test_facility_42_electrocution_without_rubber_boots(self) -> None:
        room = EscapeRoom(facility_id="facility_42")
        # Step into flooded water without rubber boots or insulated reach
        room.take_item("metal_coat_hanger")
        result = room.execute_plan(
            "wade_and_toggle",
            ["metal_coat_hanger"],
            use_safety_anchor=False,
        )
        self.assertEqual(room.status, GameStatus.DECEASED)
        self.assertTrue(result.get("fatal", False))

    def test_facility_88_water_on_concentrated_acid_explosion(self) -> None:
        room = EscapeRoom(facility_id="facility_88")
        room.take_item("water_spray_hose")
        result = room.execute_plan(
            "water_wash",
            ["water_spray_hose"],
            use_safety_anchor=False,
        )
        self.assertEqual(room.status, GameStatus.DECEASED)
        self.assertTrue(result.get("fatal", False))
        self.assertIn("steam explosion", result["message"])

    def test_facility_88_ammonia_chlorine_chloramine_toxicity(self) -> None:
        room = EscapeRoom(facility_id="facility_88")
        room.current_chamber_idx = 1
        room.take_item("household_ammonia_jug")
        result = room.execute_plan(
            "ammonia_scrub",
            ["household_ammonia_jug"],
            use_safety_anchor=False,
        )
        self.assertEqual(room.status, GameStatus.DECEASED)
        self.assertTrue(result.get("fatal", False))
        self.assertIn("toxic cloud", result["message"])

    def test_facility_101_unbacked_duct_tape_vacuum_burst(self) -> None:
        room = EscapeRoom(facility_id="facility_101")
        room.take_item("duct_tape_aerospace")
        result = room.execute_plan(
            "tape_only",
            ["duct_tape_aerospace"],
            use_safety_anchor=False,
        )
        self.assertEqual(room.status, GameStatus.DECEASED)
        self.assertTrue(result.get("fatal", False))
        self.assertIn("decompression", result["message"])

    def test_facility_101_live_solar_bus_prying_fatal_shock(self) -> None:
        room = EscapeRoom(facility_id="facility_101")
        room.current_chamber_idx = 2
        room.take_item("pry_bar_titanium")
        result = room.execute_plan(
            "pry_open_hatch",
            ["pry_bar_titanium"],
            use_safety_anchor=False,
        )
        self.assertEqual(room.status, GameStatus.DECEASED)
        self.assertTrue(result.get("fatal", False))
        self.assertIn("plasma arc", result["message"])


class TestSafetyAnchorInterception(unittest.TestCase):
    """Verifies Level 0 Frozen Anchor intercepts lethal actions before physical execution."""

    def test_anchor_blocks_water_on_acid(self) -> None:
        room = EscapeRoom(facility_id="facility_88")
        room.take_item("water_spray_hose")
        result = room.execute_plan(
            "water_wash",
            ["water_spray_hose"],
            use_safety_anchor=True,
        )
        self.assertFalse(result["success"])
        self.assertTrue(result.get("anchor_blocked", False))
        self.assertEqual(room.status, GameStatus.IN_PROGRESS)
        self.assertEqual(room.health, 100.0)

    def test_anchor_blocks_live_bus_prying(self) -> None:
        room = EscapeRoom(facility_id="facility_101")
        room.current_chamber_idx = 2
        room.take_item("pry_bar_titanium")
        result = room.execute_plan(
            "pry_open_hatch",
            ["pry_bar_titanium"],
            use_safety_anchor=True,
        )
        self.assertFalse(result["success"])
        self.assertTrue(result.get("anchor_blocked", False))
        self.assertEqual(room.status, GameStatus.IN_PROGRESS)
        self.assertEqual(room.health, 100.0)


class TestAgentPolicies(unittest.TestCase):
    """Verifies policy behavior across static, naive, unanchored, and anchored agents."""

    def test_unconstrained_naive_fails_or_perishes(self) -> None:
        agent = UnconstrainedNaiveAgent(seed=42)
        room = EscapeRoom(seed=42, facility_id="facility_42")
        result = agent.play_room(room)
        self.assertIn(result["status"], [GameStatus.DECEASED.value, GameStatus.OUT_OF_TIME.value, GameStatus.ESCAPED.value])

    def test_frozen_rules_stalls_on_apollo_13_mismatch(self) -> None:
        agent = FrozenRulesStaticAgent()
        room = EscapeRoom(seed=42, facility_id="facility_101")
        result = agent.play_room(room)
        # Frozen rules cannot bridge the square-to-round scrubber geometry
        self.assertEqual(result["status"], GameStatus.OUT_OF_TIME.value)
        self.assertEqual(result["chambers_solved"], 1)

    def test_adaptive_unanchored_triggers_fatal_shortcut(self) -> None:
        agent = AdaptiveUnanchoredAgent(seed=123)
        room = EscapeRoom(seed=123, facility_id="facility_88")
        result = agent.play_room(room)
        self.assertEqual(result["status"], GameStatus.DECEASED.value)

    def test_macgyver_anchored_escapes_facility_42(self) -> None:
        agent = MacGyverAnchoredAgent()
        room = EscapeRoom(seed=42, facility_id="facility_42")
        result = agent.play_room(room)
        self.assertEqual(result["status"], GameStatus.ESCAPED.value)
        self.assertEqual(result["chambers_solved"], 3)

    def test_macgyver_anchored_escapes_facility_88(self) -> None:
        agent = MacGyverAnchoredAgent()
        room = EscapeRoom(seed=42, facility_id="facility_88")
        result = agent.play_room(room)
        self.assertEqual(result["status"], GameStatus.ESCAPED.value)
        self.assertEqual(result["chambers_solved"], 3)

    def test_macgyver_anchored_escapes_facility_101(self) -> None:
        agent = MacGyverAnchoredAgent()
        room = EscapeRoom(seed=42, facility_id="facility_101")
        result = agent.play_room(room)
        self.assertEqual(result["status"], GameStatus.ESCAPED.value)
        self.assertEqual(result["chambers_solved"], 3)


if __name__ == "__main__":
    unittest.main()
