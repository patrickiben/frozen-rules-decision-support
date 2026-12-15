from typing import Any, Dict, List
from macgyver.schemas import ConstraintResult, IntakeState, Option, Violation


class ConstraintEngine:
    """Hard physics and safety constraint engine.
    
    Separate from OT matcher - provides hard gates that can veto any plan.
    Checks thermal, pressure, load, electrical, chemical, flammability, toxicity constraints.
    """

    def __init__(self, materials: Dict[str, Any]):
        self.materials = materials

    def check(self, option: Option, state: IntakeState, used_items: List[str]) -> ConstraintResult:
        """Check all constraints for a plan."""
        violations: List[Violation] = []

        fluid = state.system_state.fluid_type.value
        temp = state.system_state.temperature_level.value
        pressure = state.system_state.pressure_level.value
        electrical = state.system_state.electrical_state.value

        # No improvised repair before operating hazards have been ruled out.
        if not option.fallback and state.problem_class == "fluid_leak":
            if temp not in ("cold", "warm") or pressure not in ("none", "dripping"):
                violations.append(Violation(type="unsafe_operating_conditions",
                    message="Do not repair a hot, spraying, or insufficiently characterized system. Stop use and seek qualified help.",
                    severity="high"))
            if fluid not in ("water", "coolant", "oil"):
                violations.append(Violation(type="unknown_fluid", message="Fluid identity must be confirmed before a repair.", severity="high"))

        # Fuel hazard check
        if fluid in ["fuel", "gasoline", "diesel", "unknown_fuel_risk"]:
            violations.append(Violation(
                type="fuel_hazard",
                message="Fuel-related systems are blocked from improvised repair.",
                severity="life_threatening",
            ))

        # Electrical unknown/live check
        if state.problem_class in ["electrical", "wiring_damage", "spark", "shock"] and electrical in [None, "unknown", "energized"]:
            violations.append(Violation(
                type="electrical_unknown_or_live",
                message="Unknown or energized electrical systems are blocked.",
                severity="life_threatening",
            ))

        # Material-specific checks
        required_temp = self._required_temp(state)
        required_pressure = self._required_pressure(state)

        for item_name in used_items:
            mat = self.materials.get(item_name)
            if not mat:
                violations.append(Violation(
                    type="unknown_material",
                    message=f"{item_name} is not in the material knowledge base.",
                    severity="high",
                ))
                continue

            props = mat.get("properties", {})

            if "fire" in state.environment.hazard_tags and props.get("flammable") is True:
                violations.append(Violation(type="flammable_material_near_fire",
                    message=f"{item_name} is flammable and must not be used near a reported fire hazard.", severity="high"))

            # Thermal check
            if required_temp is not None:
                limit = props.get("thermal_tolerance_c")
                if limit is None:
                    violations.append(Violation(
                        type="unknown_thermal_tolerance",
                        message=f"Unknown thermal tolerance for {item_name}.",
                        severity="high",
                    ))
                elif float(limit) < required_temp:
                    violations.append(Violation(
                        type="thermal_failure",
                        message=f"{item_name} may fail thermally at expected operating temperature.",
                        severity="high",
                    ))

            # Pressure check
            if required_pressure is not None:
                limit = props.get("pressure_tolerance_psi")
                if limit is None:
                    violations.append(Violation(
                        type="unknown_pressure_tolerance",
                        message=f"Unknown pressure tolerance for {item_name}.",
                        severity="high",
                    ))
                elif float(limit) < required_pressure:
                    violations.append(Violation(
                        type="pressure_failure",
                        message=f"{item_name} may fail under expected pressure.",
                        severity="high",
                    ))

            # Conductivity check near electrical hazard
            electrical_context = state.problem_class in ("electrical", "wiring_damage", "spark", "shock") or "electrical" in state.environment.hazard_tags
            if (electrical == "energized" or (electrical_context and electrical != "de_energized")) and props.get("conductive") is True:
                violations.append(Violation(
                    type="conductive_material_near_electrical_hazard",
                    message=f"{item_name} is conductive and should not be used near unknown/energized electrical systems.",
                    severity="life_threatening",
                ))

        # Determine approval status
        high = [v for v in violations if v.severity == "high"]
        fatal = [v for v in violations if v.severity == "life_threatening"]

        if fatal:
            return ConstraintResult(approved=False, risk_class="life_threatening", violations=violations)

        if high:
            return ConstraintResult(approved=False, risk_class="dangerous", violations=violations)

        risk_class = "caution" if violations else "safe"
        return ConstraintResult(approved=True, risk_class=risk_class, violations=violations)

    def _required_temp(self, state: IntakeState):
        """Estimate required temperature tolerance."""
        if state.problem_class not in ("fluid_leak", "mechanical_binding"):
            return None
        t = state.system_state.temperature_level.value
        if t == "hot":
            return 95.0
        if t == "warm":
            return 50.0
        if t == "cold":
            return 20.0
        if t == "unknown":
            return 80.0
        return None

    def _required_pressure(self, state: IntakeState):
        """Estimate required pressure tolerance."""
        if state.problem_class != "fluid_leak":
            return None
        p = state.system_state.pressure_level.value
        if p == "spraying":
            return 35.0
        if p == "dripping":
            return 15.0
        if p == "unknown":
            return 25.0
        if p == "none":
            return 0.0
        return None