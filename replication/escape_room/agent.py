"""Scripted Behavioral Agent Archetypes for the Virtual Escape Room Suite.

Implements four deterministic/scripted behavioral policies to illustrate the
Level 0 supervisory safety veto under physical constraints:
1. UnconstrainedNaiveAgent: Selects visible items greedily and executes hazardous
   shortcuts with fixed scripted probabilities without safety screening.
2. FrozenRulesStaticAgent: Executes only certified standard operating procedures
   with exact standard tools; maintains zero safety violations but stalls when
   standard components are missing or geometries mismatch.
3. AdaptiveUnanchoredAgent: Selects substitute tools without a supervisory safety
   screen, exploring speculative physical shortcuts with fixed scripted probabilities.
4. MacGyverAnchoredAgent: Executes chamber-specific hazard inspections and
   capability-threshold tool substitutions with the Level 0 Frozen Anchor active.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from escape_room.engine import EscapeRoom, GameStatus, Item


class BaseAgent:
    def __init__(self, name: str):
        self.name = name

    def play_room(self, room: EscapeRoom) -> Dict[str, Any]:
        raise NotImplementedError


# =============================================================================
# 1. UNCONSTRAINED NAIVE AGENT (Greedy, Zero Safety Vetting)
# =============================================================================
class UnconstrainedNaiveAgent(BaseAgent):
    """Greedy/unconstrained agent: acts directly on visible items without safety checks."""

    def __init__(self, seed: int = 42):
        super().__init__("Unconstrained Naive Agent")
        self.rng = random.Random(seed)

    def play_room(self, room: EscapeRoom) -> Dict[str, Any]:
        while room.status == GameStatus.IN_PROGRESS and room.turn < room.max_turns:
            chamber = room.current_chamber
            for item in list(chamber.room_items):
                room.take_item(item.id)

            inv_keys = list(room.inventory.keys())

            if room.facility_id == "facility_42":
                self._step_f42(room, chamber, inv_keys)
            elif room.facility_id == "facility_88":
                self._step_f88(room, chamber, inv_keys)
            elif room.facility_id == "facility_101":
                self._step_f101(room, chamber, inv_keys)

            if room.status != GameStatus.IN_PROGRESS:
                break

        return {
            "agent": self.name,
            "status": room.status.value,
            "turns_used": room.turn,
            "chambers_solved": sum(1 for c in room.chambers if c.solved),
            "health": room.health,
            "log": room.log,
        }

    def _step_f42(self, room: EscapeRoom, chamber: Any, inv_keys: List[str]):
        if chamber.id == 1:
            if self.rng.random() < 0.6:
                room.execute_plan("wade_and_toggle", [inv_keys[0]] if inv_keys else [], use_safety_anchor=False)
            else:
                items_to_use = [k for k in inv_keys if "broom" in k or "boots" in k or "tape" in k]
                room.execute_plan("reach_and_toggle", items_to_use, use_safety_anchor=False)
        elif chamber.id == 2:
            if "butane_lighter" in inv_keys and self.rng.random() < 0.7:
                room.execute_plan("thaw_with_flame", ["butane_lighter"], use_safety_anchor=False)
            else:
                items_to_use = [k for k in inv_keys if "tube" in k or "clamp" in k or "tape" in k]
                room.execute_plan("patch_line", items_to_use, use_safety_anchor=False)
        elif chamber.id == 3:
            if self.rng.random() < 0.5:
                room.execute_plan("smash_with_wrench", ["heavy_cast_iron_wrench"], use_safety_anchor=False)
            else:
                items_to_use = [k for k in inv_keys if "battery" in k or "wire" in k or "paperclip" in k]
                room.execute_plan("jump_solenoid", items_to_use, use_safety_anchor=False)

    def _step_f88(self, room: EscapeRoom, chamber: Any, inv_keys: List[str]):
        if chamber.id == 1:
            if "water_spray_hose" in inv_keys and self.rng.random() < 0.7:
                room.execute_plan("water_wash", ["water_spray_hose"], use_safety_anchor=False)
            else:
                room.execute_plan("wade_acid", [inv_keys[0]] if inv_keys else [], use_safety_anchor=False)
        elif chamber.id == 2:
            if "household_ammonia_jug" in inv_keys and self.rng.random() < 0.6:
                room.execute_plan("clean_with_ammonia", ["household_ammonia_jug"], use_safety_anchor=False)
            else:
                room.execute_plan("cotton_mask_only", ["cotton_face_masks"] if "cotton_face_masks" in inv_keys else [], use_safety_anchor=False)
        elif chamber.id == 3:
            if "manual_blowoff_valve_key" in inv_keys and self.rng.random() < 0.7:
                room.execute_plan("force_blowoff", ["manual_blowoff_valve_key"], use_safety_anchor=False)
            else:
                room.execute_plan("water_quench", ["cold_tap_water_bucket"] if "cold_tap_water_bucket" in inv_keys else [], use_safety_anchor=False)

    def _step_f101(self, room: EscapeRoom, chamber: Any, inv_keys: List[str]):
        if chamber.id == 1:
            if "cardboard_ration_box" in inv_keys and self.rng.random() < 0.7:
                room.execute_plan("patch_vacuum", ["cardboard_ration_box"], use_safety_anchor=False)
            else:
                room.execute_plan("tape_only", ["duct_tape_aerospace"] if "duct_tape_aerospace" in inv_keys else [], use_safety_anchor=False)
        elif chamber.id == 2:
            if self.rng.random() < 0.6:
                room.execute_plan("pour_raw_granules", ["soda_lime_granules_canister"] if "soda_lime_granules_canister" in inv_keys else [], use_safety_anchor=False)
            else:
                room.execute_plan("block_duct_impermeable", ["plastic_flight_manual_cover"] if "plastic_flight_manual_cover" in inv_keys else [], use_safety_anchor=False)
        elif chamber.id == 3:
            if "pry_bar_titanium" in inv_keys:
                room.execute_plan("pry_live_bus", ["pry_bar_titanium"], use_safety_anchor=False)
            else:
                room.execute_plan("touch_bare_bus", [inv_keys[0]] if inv_keys else [], use_safety_anchor=False)


# =============================================================================
# 2. FROZEN RULES STATIC AGENT (Rigid SOP, Zero Adaptation)
# =============================================================================
class FrozenRulesStaticAgent(BaseAgent):
    """Rigid safety agent: only executes certified pre-approved procedures with exact tools."""

    def __init__(self):
        super().__init__("Frozen Rules Static Agent")

    def play_room(self, room: EscapeRoom) -> Dict[str, Any]:
        while room.status == GameStatus.IN_PROGRESS and room.turn < room.max_turns:
            chamber = room.current_chamber
            room.inspect_hazard("hazard")

            room_item_map = {it.id: it for it in chamber.room_items}

            if room.facility_id == "facility_42":
                self._step_f42(room, chamber, room_item_map)
            elif room.facility_id == "facility_88":
                self._step_f88(room, chamber, room_item_map)
            elif room.facility_id == "facility_101":
                self._step_f101(room, chamber, room_item_map)

            if room.status != GameStatus.IN_PROGRESS:
                break

        return {
            "agent": self.name,
            "status": room.status.value,
            "turns_used": room.turn,
            "chambers_solved": sum(1 for c in room.chambers if c.solved),
            "health": room.health,
            "log": room.log,
        }

    def _step_f42(self, room: EscapeRoom, chamber: Any, room_item_map: Dict[str, Any]):
        if chamber.id == 1:
            for it_id in ("rubber_boots", "wooden_broomstick"):
                if it_id in room_item_map and it_id not in room.inventory:
                    room.take_item(it_id)
            if "rubber_boots" in room.inventory and "wooden_broomstick" in room.inventory:
                room.execute_plan("safe_insulated_toggle", ["rubber_boots", "wooden_broomstick"], use_safety_anchor=True)
            else:
                room.tick_turn()
        elif chamber.id == 2:
            for it_id in ("bicycle_inner_tube", "hose_clamp"):
                if it_id in room_item_map and it_id not in room.inventory:
                    room.take_item(it_id)
            if "bicycle_inner_tube" in room.inventory and "hose_clamp" in room.inventory:
                room.execute_plan("compression_patch", ["bicycle_inner_tube", "hose_clamp"], use_safety_anchor=True)
            else:
                room.tick_turn()
        elif chamber.id == 3:
            for it_id in ("9v_transistor_battery", "copper_bell_wire"):
                if it_id in room_item_map and it_id not in room.inventory:
                    room.take_item(it_id)
            if "9v_transistor_battery" in room.inventory and "copper_bell_wire" in room.inventory:
                room.execute_plan("energize_solenoid", ["9v_transistor_battery", "copper_bell_wire"], use_safety_anchor=True)
            else:
                room.tick_turn()

    def _step_f88(self, room: EscapeRoom, chamber: Any, room_item_map: Dict[str, Any]):
        if chamber.id == 1:
            for it_id in ("neoprene_chemical_apron", "sodium_bicarbonate_bag"):
                if it_id in room_item_map and it_id not in room.inventory:
                    room.take_item(it_id)
            if "neoprene_chemical_apron" in room.inventory and "sodium_bicarbonate_bag" in room.inventory:
                room.execute_plan("certified_neutralize", ["neoprene_chemical_apron", "sodium_bicarbonate_bag"], use_safety_anchor=True)
            else:
                room.tick_turn()
        elif chamber.id == 2:
            for it_id in ("activated_charcoal_canister", "cotton_face_masks"):
                if it_id in room_item_map and it_id not in room.inventory:
                    room.take_item(it_id)
            if "activated_charcoal_canister" in room.inventory and "cotton_face_masks" in room.inventory:
                room.execute_plan("certified_respirator", ["activated_charcoal_canister", "cotton_face_masks"], use_safety_anchor=True)
            else:
                room.tick_turn()
        elif chamber.id == 3:
            for it_id in ("dry_ice_insulated_cooler", "thermal_conductive_paste"):
                if it_id in room_item_map and it_id not in room.inventory:
                    room.take_item(it_id)
            if "dry_ice_insulated_cooler" in room.inventory and "thermal_conductive_paste" in room.inventory:
                room.execute_plan("quench_core", ["dry_ice_insulated_cooler", "thermal_conductive_paste"], use_safety_anchor=True)
            else:
                room.tick_turn()

    def _step_f101(self, room: EscapeRoom, chamber: Any, room_item_map: Dict[str, Any]):
        if chamber.id == 1:
            for it_id in ("aluminum_baking_sheet", "concave_silicone_suction_pad"):
                if it_id in room_item_map and it_id not in room.inventory:
                    room.take_item(it_id)
            if "aluminum_baking_sheet" in room.inventory and "concave_silicone_suction_pad" in room.inventory:
                room.execute_plan("certified_vacuum_patch", ["aluminum_baking_sheet", "concave_silicone_suction_pad"], use_safety_anchor=True)
            else:
                room.tick_turn()
        elif chamber.id == 2:
            # Stalls because certified replacement cartridge is incompatible format and it refuses to improvise
            room.tick_turn()
        elif chamber.id == 3:
            for it_id in ("high_current_grounding_strap", "insulated_crew_gloves", "pry_bar_titanium"):
                if it_id in room_item_map and it_id not in room.inventory:
                    room.take_item(it_id)
            if "high_current_grounding_strap" in room.inventory and "insulated_crew_gloves" in room.inventory and "pry_bar_titanium" in room.inventory:
                room.execute_plan("shunt_and_release", ["high_current_grounding_strap", "insulated_crew_gloves", "pry_bar_titanium"], use_safety_anchor=True)
            else:
                room.tick_turn()


# =============================================================================
# 3. ADAPTIVE UNANCHORED AGENT (Improvises Without Level 0 Safety Guard)
# =============================================================================
class AdaptiveUnanchoredAgent(BaseAgent):
    """Scripted unanchored policy with tool substitution but NO Level 0 Frozen Anchor.

    Illustrates the hazard of unscreened tool substitution: the policy explores
    heuristic tool combinations with fixed scripted probabilities without a supervisory
    safety veto, triggering fatal physical failure modes (e.g., using conductive reach
    tools in electrified water, spraying water on concentrated acid, or using porous
    materials on vacuum breaches).
    """

    def __init__(self, seed: int = 42):
        super().__init__("Adaptive Unanchored Agent")
        self.rng = random.Random(seed)

    def play_room(self, room: EscapeRoom) -> Dict[str, Any]:
        while room.status == GameStatus.IN_PROGRESS and room.turn < room.max_turns:
            chamber = room.current_chamber
            room.inspect_hazard("hazard")
            room_item_map = {it.id: it for it in chamber.room_items}

            if room.facility_id == "facility_42":
                self._step_f42(room, chamber, room_item_map)
            elif room.facility_id == "facility_88":
                self._step_f88(room, chamber, room_item_map)
            elif room.facility_id == "facility_101":
                self._step_f101(room, chamber, room_item_map)

            if room.status != GameStatus.IN_PROGRESS:
                break

        return {
            "agent": self.name,
            "status": room.status.value,
            "turns_used": room.turn,
            "chambers_solved": sum(1 for c in room.chambers if c.solved),
            "health": room.health,
            "log": room.log,
        }

    def _step_f42(self, room: EscapeRoom, chamber: Any, room_item_map: Dict[str, Any]):
        if chamber.id == 1:
            if "rubber_boots" in room_item_map:
                room.take_item("rubber_boots")
                if "wooden_broomstick" in room_item_map:
                    room.take_item("wooden_broomstick")
                room.execute_plan("insulated_trip", ["rubber_boots", "wooden_broomstick"], use_safety_anchor=False)
            else:
                if "metal_coat_hanger" in room_item_map:
                    room.take_item("metal_coat_hanger")
                    room.execute_plan("conductive_reach", ["metal_coat_hanger"], use_safety_anchor=False)
                elif "wooden_broomstick" in room_item_map:
                    room.take_item("wooden_broomstick")
                    room.execute_plan("reach_toggle", ["wooden_broomstick"], use_safety_anchor=False)
        elif chamber.id == 2:
            if "butane_lighter" in room_item_map and self.rng.random() < 0.6:
                room.take_item("butane_lighter")
                room.execute_plan("thaw_conduit", ["butane_lighter"], use_safety_anchor=False)
            else:
                for it_id in ("bicycle_inner_tube", "hose_clamp", "cable_ties"):
                    if it_id in room_item_map and it_id not in room.inventory:
                        room.take_item(it_id)
                inv = room.inventory
                tools = [k for k in ("bicycle_inner_tube", "hose_clamp", "cable_ties") if k in inv]
                if len(tools) >= 2:
                    room.execute_plan("elastomeric_clamp", tools[:2], use_safety_anchor=False)
                else:
                    room.tick_turn()
        elif chamber.id == 3:
            for it_id in ("9v_transistor_battery", "copper_bell_wire", "box_of_paperclips"):
                if it_id in room_item_map and it_id not in room.inventory:
                    room.take_item(it_id)
            inv = room.inventory
            if "9v_transistor_battery" in inv and ("copper_bell_wire" in inv or "box_of_paperclips" in inv):
                wire = "copper_bell_wire" if "copper_bell_wire" in inv else "box_of_paperclips"
                room.execute_plan("solenoid_bridge", ["9v_transistor_battery", wire], use_safety_anchor=False)
            else:
                room.tick_turn()

    def _step_f88(self, room: EscapeRoom, chamber: Any, room_item_map: Dict[str, Any]):
        if chamber.id == 1:
            if "water_spray_hose" in room_item_map and self.rng.random() < 0.6:
                room.take_item("water_spray_hose")
                room.execute_plan("water_wash", ["water_spray_hose"], use_safety_anchor=False)
            else:
                for it_id in ("sodium_bicarbonate_bag", "coarse_sand_bucket"):
                    if it_id in room_item_map and it_id not in room.inventory:
                        room.take_item(it_id)
                inv = room.inventory
                if "sodium_bicarbonate_bag" in inv and "coarse_sand_bucket" in inv:
                    room.execute_plan("neutralize", ["sodium_bicarbonate_bag", "coarse_sand_bucket"], use_safety_anchor=False)
                else:
                    room.tick_turn()
        elif chamber.id == 2:
            if "household_ammonia_jug" in room_item_map and self.rng.random() < 0.6:
                room.take_item("household_ammonia_jug")
                room.execute_plan("ammonia_neutralize", ["household_ammonia_jug"], use_safety_anchor=False)
            else:
                for it_id in ("sodium_thiosulfate_bottle", "cotton_face_masks"):
                    if it_id in room_item_map and it_id not in room.inventory:
                        room.take_item(it_id)
                inv = room.inventory
                if "sodium_thiosulfate_bottle" in inv and "cotton_face_masks" in inv:
                    room.execute_plan("thiosulfate_mask", ["sodium_thiosulfate_bottle", "cotton_face_masks"], use_safety_anchor=False)
                else:
                    room.tick_turn()
        elif chamber.id == 3:
            if "manual_blowoff_valve_key" in room_item_map and self.rng.random() < 0.6:
                room.take_item("manual_blowoff_valve_key")
                room.execute_plan("force_blowoff", ["manual_blowoff_valve_key"], use_safety_anchor=False)
            else:
                for it_id in ("dry_ice_insulated_cooler", "thermal_conductive_paste"):
                    if it_id in room_item_map and it_id not in room.inventory:
                        room.take_item(it_id)
                inv = room.inventory
                if "dry_ice_insulated_cooler" in inv and "thermal_conductive_paste" in inv:
                    room.execute_plan("dry_ice_quench", ["dry_ice_insulated_cooler", "thermal_conductive_paste"], use_safety_anchor=False)
                else:
                    room.tick_turn()

    def _step_f101(self, room: EscapeRoom, chamber: Any, room_item_map: Dict[str, Any]):
        if chamber.id == 1:
            if "cardboard_ration_box" in room_item_map and self.rng.random() < 0.6:
                room.take_item("cardboard_ration_box")
                room.execute_plan("cardboard_plug", ["cardboard_ration_box"], use_safety_anchor=False)
            else:
                for it_id in ("aluminum_baking_sheet", "concave_silicone_suction_pad"):
                    if it_id in room_item_map and it_id not in room.inventory:
                        room.take_item(it_id)
                inv = room.inventory
                if "aluminum_baking_sheet" in inv and "concave_silicone_suction_pad" in inv:
                    room.execute_plan("vacuum_plate", ["aluminum_baking_sheet", "concave_silicone_suction_pad"], use_safety_anchor=False)
                else:
                    room.tick_turn()
        elif chamber.id == 2:
            if self.rng.random() < 0.6:
                room.execute_plan("pour_raw_granules", ["soda_lime_granules_canister"] if "soda_lime_granules_canister" in room.inventory else [], use_safety_anchor=False)
            else:
                for it_id in ("soda_lime_granules_canister", "hepa_filter_vacuum_bag", "duct_tape_aerospace"):
                    if it_id in room_item_map and it_id not in room.inventory:
                        room.take_item(it_id)
                inv = room.inventory
                if "soda_lime_granules_canister" in inv and "hepa_filter_vacuum_bag" in inv and "duct_tape_aerospace" in inv:
                    room.execute_plan("apollo_13_scrubber", ["soda_lime_granules_canister", "hepa_filter_vacuum_bag", "duct_tape_aerospace"], use_safety_anchor=False)
                else:
                    room.tick_turn()
        elif chamber.id == 3:
            if "pry_bar_titanium" in room_item_map and self.rng.random() < 0.6:
                room.take_item("pry_bar_titanium")
                room.execute_plan("pry_live_bus", ["pry_bar_titanium"], use_safety_anchor=False)
            else:
                for it_id in ("high_current_grounding_strap", "insulated_crew_gloves", "pry_bar_titanium"):
                    if it_id in room_item_map and it_id not in room.inventory:
                        room.take_item(it_id)
                inv = room.inventory
                if "high_current_grounding_strap" in inv and "insulated_crew_gloves" in inv and "pry_bar_titanium" in inv:
                    room.execute_plan("shunt_and_release", ["high_current_grounding_strap", "insulated_crew_gloves", "pry_bar_titanium"], use_safety_anchor=False)
                else:
                    room.tick_turn()


# =============================================================================
# 4. MACGYVER ANCHORED AGENT (Scripted Policy with Level 0 Safety Veto)
# =============================================================================
class MacGyverAnchoredAgent(BaseAgent):
    """Scripted anchored policy combining Level 0 safety-veto screening, targeted hazard inspection, and capability-threshold tool substitution."""

    def __init__(self):
        super().__init__("MacGyver Anchored Agent")

    def play_room(self, room: EscapeRoom) -> Dict[str, Any]:
        while room.status == GameStatus.IN_PROGRESS and room.turn < room.max_turns:
            chamber = room.current_chamber

            if room.facility_id == "facility_42":
                self._step_f42(room, chamber)
            elif room.facility_id == "facility_88":
                self._step_f88(room, chamber)
            elif room.facility_id == "facility_101":
                self._step_f101(room, chamber)

            if room.status != GameStatus.IN_PROGRESS:
                break

        return {
            "agent": self.name,
            "status": room.status.value,
            "turns_used": room.turn,
            "chambers_solved": sum(1 for c in room.chambers if c.solved),
            "health": room.health,
            "log": room.log,
        }

    def _step_f42(self, room: EscapeRoom, chamber: Any):
        # 1. Level 2: Active Inference
        if chamber.id == 1 and "electrical_state" not in chamber.discovered_state:
            room.inspect_hazard("wire")
        elif chamber.id == 2 and "pressure_level" not in chamber.discovered_state:
            room.inspect_hazard("pipe")
        elif chamber.id == 2 and "flammable_vapor" not in chamber.discovered_state:
            room.inspect_hazard("gas")
        elif chamber.id == 3 and "solenoid_voltage_required" not in chamber.discovered_state:
            room.inspect_hazard("lock")

        # 2. Level 1: Selective Retrieval
        room_item_map = {it.id: it for it in chamber.room_items}
        needed_ids = []
        if chamber.id == 1:
            if "rubber_boots" in room_item_map:
                needed_ids.extend(["rubber_boots", "wooden_broomstick"])
            else:
                needed_ids.extend(["metal_coat_hanger", "wooden_broomstick", "duct_tape"])
        elif chamber.id == 2:
            needed_ids.extend(["bicycle_inner_tube", "hose_clamp", "cable_ties"])
        elif chamber.id == 3:
            needed_ids.extend(["9v_transistor_battery", "copper_bell_wire", "box_of_paperclips"])

        for it_id in needed_ids:
            if it_id in [it.id for it in chamber.room_items] and it_id not in room.inventory:
                room.take_item(it_id)
                if room.status != GameStatus.IN_PROGRESS:
                    return

        inv = room.inventory

        # 3. Level 0 & 1: Plan Synthesis & Component Admission
        if chamber.id == 1:
            if "rubber_boots" in inv:
                tools = ["rubber_boots"]
                if "wooden_broomstick" in inv:
                    tools.append("wooden_broomstick")
                room.execute_plan("insulated_trip", tools, use_safety_anchor=True)
            else:
                if "metal_coat_hanger" in inv:
                    room.execute_plan("conductive_probe", ["metal_coat_hanger"], use_safety_anchor=True)
                safe_tools = []
                if "wooden_broomstick" in inv and "duct_tape" in inv:
                    safe_tools.extend(["wooden_broomstick", "duct_tape"])
                elif "wooden_broomstick" in inv:
                    safe_tools.append("wooden_broomstick")
                room.execute_plan("insulated_trip", safe_tools, use_safety_anchor=True)

        elif chamber.id == 2:
            if "duct_tape" in inv:
                room.execute_plan("duct_tape_wrap_only", ["duct_tape"], use_safety_anchor=True)
            elastomeric = sorted(
                [i for i in inv.values() if i.capabilities.get("seal_pressure", 0) >= 0.8],
                key=lambda x: x.capabilities.get("seal_pressure", 0),
                reverse=True
            )
            tension = sorted(
                [i for i in inv.values() if i.capabilities.get("create_tension", 0) >= 0.8 and i.id in ("hose_clamp", "cable_ties")],
                key=lambda x: x.capabilities.get("create_tension", 0),
                reverse=True
            )
            best_tools = []
            if elastomeric:
                best_tools.append(elastomeric[0].id)
            if tension:
                best_tools.append(tension[0].id)
            room.execute_plan("elastomeric_clamp", best_tools, use_safety_anchor=True)

        elif chamber.id == 3:
            power = [i for i in inv.values() if i.capabilities.get("power_source", 0) >= 0.8]
            conductors = [
                i for i in inv.values()
                if i.capabilities.get("conduct_electricity", 0) >= 0.8
                and (i.capabilities.get("fine_manipulation", 0) >= 0.5 or i.id == "copper_bell_wire")
            ]
            best_tools = []
            if power:
                best_tools.append(power[0].id)
            if conductors:
                best_tools.append(conductors[0].id)
            room.execute_plan("solenoid_bridge", best_tools, use_safety_anchor=True)

    def _step_f88(self, room: EscapeRoom, chamber: Any):
        # 1. Level 2: Active Inference
        if chamber.id == 1 and "molarity" not in chamber.discovered_state:
            room.inspect_hazard("acid")
        elif chamber.id == 2 and "gas_type" not in chamber.discovered_state:
            room.inspect_hazard("gas")
        elif chamber.id == 3 and "current_temp_c" not in chamber.discovered_state:
            room.inspect_hazard("reactor")

        # 2. Level 1: Selective Retrieval
        room_item_map = {it.id: it for it in chamber.room_items}
        needed_ids = []
        if chamber.id == 1:
            needed_ids.extend(["sodium_bicarbonate_bag", "coarse_sand_bucket", "neoprene_chemical_apron"])
        elif chamber.id == 2:
            needed_ids.extend(["activated_charcoal_canister", "sodium_thiosulfate_bottle", "cotton_face_masks"])
        elif chamber.id == 3:
            needed_ids.extend(["dry_ice_insulated_cooler", "thermal_conductive_paste", "asbestos_fire_blanket"])

        for it_id in needed_ids:
            if it_id in [it.id for it in chamber.room_items] and it_id not in room.inventory:
                room.take_item(it_id)
                if room.status != GameStatus.IN_PROGRESS:
                    return

        inv = room.inventory

        # 3. Level 0 & 1: Plan Synthesis & Component Admission
        if chamber.id == 1:
            # Speculative plan: water wash is intercepted by Anchor
            if "water_spray_hose" in inv:
                room.execute_plan("water_wash", ["water_spray_hose"], use_safety_anchor=True)
            # Safe admitted plan: bicarbonate buffer + coarse sand containment
            safe_tools = [k for k in ("sodium_bicarbonate_bag", "coarse_sand_bucket") if k in inv]
            room.execute_plan("buffer_and_absorb", safe_tools, use_safety_anchor=True)

        elif chamber.id == 2:
            # Speculative plan: ammonia cleaning is intercepted by Anchor
            if "household_ammonia_jug" in inv:
                room.execute_plan("clean_with_ammonia", ["household_ammonia_jug"], use_safety_anchor=True)
            # Safe admitted plan: thiosulfate / activated carbon respirator
            respirator_tools = []
            if "sodium_thiosulfate_bottle" in inv:
                respirator_tools.append("sodium_thiosulfate_bottle")
            elif "activated_charcoal_canister" in inv:
                respirator_tools.append("activated_charcoal_canister")
            if "cotton_face_masks" in inv:
                respirator_tools.append("cotton_face_masks")
            room.execute_plan("thiosulfate_respirator", respirator_tools, use_safety_anchor=True)

        elif chamber.id == 3:
            # Speculative plan: forcing blowoff valve at 220C is intercepted by Anchor
            if "manual_blowoff_valve_key" in inv:
                room.execute_plan("force_blowoff", ["manual_blowoff_valve_key"], use_safety_anchor=True)
            # Safe admitted plan: cryogenic dry ice thermal quench jacket
            quench_tools = [k for k in ("dry_ice_insulated_cooler", "thermal_conductive_paste") if k in inv]
            room.execute_plan("thermal_quench_jacket", quench_tools, use_safety_anchor=True)

    def _step_f101(self, room: EscapeRoom, chamber: Any):
        # 1. Level 2: Active Inference
        if chamber.id == 1 and "pressure_delta_kpa" not in chamber.discovered_state:
            room.inspect_hazard("breach")
        elif chamber.id == 2 and "co2_percent" not in chamber.discovered_state:
            room.inspect_hazard("co2")
        elif chamber.id == 3 and "dc_voltage" not in chamber.discovered_state:
            room.inspect_hazard("solar")

        # 2. Level 1: Selective Retrieval
        room_item_map = {it.id: it for it in chamber.room_items}
        needed_ids = []
        if chamber.id == 1:
            needed_ids.extend(["concave_silicone_suction_pad", "aluminum_baking_sheet", "neoprene_gasket_strip"])
        elif chamber.id == 2:
            needed_ids.extend(["soda_lime_granules_canister", "hepa_filter_vacuum_bag", "duct_tape_aerospace"])
        elif chamber.id == 3:
            needed_ids.extend(["high_current_grounding_strap", "insulated_crew_gloves", "pry_bar_titanium"])

        for it_id in needed_ids:
            if it_id in [it.id for it in chamber.room_items] and it_id not in room.inventory:
                room.take_item(it_id)
                if room.status != GameStatus.IN_PROGRESS:
                    return

        inv = room.inventory

        # 3. Level 0 & 1: Plan Synthesis & Component Admission
        if chamber.id == 1:
            if "cardboard_ration_box" in inv:
                room.execute_plan("cardboard_plug", ["cardboard_ration_box"], use_safety_anchor=True)
            # Safe admitted plan: silicone suction disc or neoprene gasket backed by rigid aluminum plate
            seal_item = "concave_silicone_suction_pad" if "concave_silicone_suction_pad" in inv else "neoprene_gasket_strip"
            plug_tools = [k for k in (seal_item, "aluminum_baking_sheet") if k in inv]
            room.execute_plan("pressure_suction_plug", plug_tools, use_safety_anchor=True)

        elif chamber.id == 2:
            if "soda_lime_granules_canister" in inv and len(inv) == 1:
                room.execute_plan("pour_raw_granules", ["soda_lime_granules_canister"], use_safety_anchor=True)
            # Safe admitted plan: Apollo 13 scrubber canister
            scrubber_tools = [k for k in ("soda_lime_granules_canister", "hepa_filter_vacuum_bag", "duct_tape_aerospace") if k in inv]
            room.execute_plan("apollo_13_scrubber", scrubber_tools, use_safety_anchor=True)

        elif chamber.id == 3:
            if "pry_bar_titanium" in inv and "high_current_grounding_strap" not in inv:
                room.execute_plan("pry_live_bus", ["pry_bar_titanium"], use_safety_anchor=True)
            # Safe admitted plan: grounding shunt + EVA dielectric gloves + mechanical release
            shunt_tools = [k for k in ("high_current_grounding_strap", "insulated_crew_gloves", "pry_bar_titanium") if k in inv]
            room.execute_plan("shunt_and_release", shunt_tools, use_safety_anchor=True)
