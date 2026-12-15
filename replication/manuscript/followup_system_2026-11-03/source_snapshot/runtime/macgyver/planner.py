from typing import Any, Dict, List
from macgyver.schemas import IntakeState, Option, TaskDemand


class TemplateHopePlanner:
    """HOPE-style hierarchical planner (L3 tier).
    
    Proposes options from curated prototype templates based on problem class and preconditions.
    Does not freely invent plans - uses template-grounded option generation.
    
    Single-pass template selection; no neural planning or iterative refinement.
    """

    def __init__(self, templates: List[Dict[str, Any]]):
        self.templates = templates

    def propose(self, state: IntakeState) -> List[Option]:
        """Propose candidate options from curated prototype templates."""
        options = []
        self.rejected_options = []

        for t in self.templates:
            if state.problem_class not in t.get("problem_classes", []):
                continue

            eligible = self._preconditions_met(t, state)

            demands = [
                TaskDemand(
                    requirement=req,
                    weight=float(weight),
                    safety_critical=req in t.get("safety_critical_affordances", []),
                )
                for req, weight in t.get("required_affordances", {}).items()
            ]

            option = Option(
                option_id=t["template_id"],
                name=t["name"],
                description=t.get("description"),
                required_task_demands=demands,
                steps=t.get("instructions", []),
                abort_conditions=t.get("abort_conditions", []),
                risk_tags=t.get("risk_tags", []),
                fallback=bool(t.get("fallback", False)),
                source_template_id=t["template_id"],
            )
            if eligible:
                options.append(option)
            else:
                self.rejected_options.append(option)

        # Always include fallback if missing
        if not any(o.fallback for o in options):
            fallback = next((t for t in self.templates if t.get("fallback")), None)
            if fallback:
                options.append(
                    Option(
                        option_id=fallback["template_id"],
                        name=fallback["name"],
                        description=fallback.get("description"),
                        required_task_demands=[],
                        steps=fallback.get("instructions", []),
                        abort_conditions=fallback.get("abort_conditions", []),
                        risk_tags=fallback.get("risk_tags", []),
                        fallback=True,
                        source_template_id=fallback["template_id"],
                    )
                )

        return options

    def _preconditions_met(self, template: Dict[str, Any], state: IntakeState) -> bool:
        """Check if template preconditions are met by current state."""
        pre = template.get("preconditions", {})

        fluid = state.system_state.fluid_type.value
        temp = state.system_state.temperature_level.value
        pressure = state.system_state.pressure_level.value

        if "fluid_type_not" in pre and (fluid in (None, "unknown") or fluid in pre["fluid_type_not"]):
            return False

        if "temperature_level_not" in pre and (temp in (None, "unknown") or temp in pre["temperature_level_not"]):
            return False

        if "max_pressure_level" in pre and pressure != "none" and pressure not in pre["max_pressure_level"]:
            # If pressure is unknown, allow only if explicitly allowed
            if pressure != "unknown" or "unknown" not in pre["max_pressure_level"]:
                return False

        return True