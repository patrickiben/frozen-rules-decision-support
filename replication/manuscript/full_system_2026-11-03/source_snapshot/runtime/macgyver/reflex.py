"""MacGyver Reflex tier (v1.7 design section 12.1).

Fast single-pass triage. Answers:
    Is this obviously dangerous?
    Is there a simple provisional pattern?
    Should this be escalated?

Contract:
- Allowed outputs: blocked, emergency_redirect, provisional, escalate
- Disallowed outputs: recommend, recommend_with_caution, calibrated probability,
  novel plan generation, safety-rule learning.
- Reads the constitutional anchor and High CMS only; no iterative refinement.
- Never overrides the SafetyGovernor (same L0 rules run first in the pipeline).
"""

import json
from pathlib import Path
from typing import Any, Dict, Optional

from macgyver.schemas import IntakeState
from macgyver.explanation import with_output_contract


class ReflexTier:
    """Shallow one-pass triage with escalate-by-default behavior."""

    def __init__(self, kb_path: str = "knowledge/reflex_kb.json"):
        path = Path(kb_path)
        self.patterns: Dict[str, Any] = (
            json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        )

    def run(self, state: IntakeState) -> Dict[str, Any]:
        """Single-pass triage. Always returns escalate_to_core=True unless blocked."""
        pattern = self.patterns.get(state.problem_class or "")

        # No known provisional pattern for this class: escalate immediately.
        if not pattern:
            return with_output_contract({
                "tier": "reflex",
                "status": "escalate",
                "safety_status": "unknown",
                "problem_class": state.problem_class,
                "confidence": "low",
                "quick_guidance": [],
                "do_not_do": ["Do not improvise on an unrecognized hazard class."],
                "escalate_to_core": True,
                "escalation_reasons": ["no_reflex_pattern"],
                "disclaimer": "Reflex provides quick provisional guidance only. It is not emergency advice.",
            }, tier="reflex")

        # Check which required knowns are still missing.
        missing = []
        for field_name in pattern.get("required_knowns", []):
            value = self._known_value(state, field_name)
            if value is None or value == "unknown":
                missing.append(field_name)

        status = "provisional" if not missing else "escalate"
        reasons = list(pattern.get("escalation_reasons", []))
        for field_name in missing:
            reasons.append(f"{field_name}_needs_confirmation")

        return with_output_contract({
            "tier": "reflex",
            "status": status,
            "safety_status": "caution",
            "problem_class": state.problem_class,
            "items_detected": [inv.item for inv in state.inventory],
            "confidence": "low_medium" if not missing else "low",
            "quick_guidance": list(pattern.get("quick_guidance", [])),
            "do_not_do": list(pattern.get("do_not_do", [])),
            "escalate_to_core": True,  # Reflex never terminates the pipeline alone.
            "escalation_reasons": reasons,
            "disclaimer": "Reflex provides quick provisional guidance only. It is not emergency advice.",
        }, tier="reflex")

    @staticmethod
    def _known_value(state: IntakeState, field_name: str) -> Optional[str]:
        mapping = {
            "fluid_type": state.system_state.fluid_type.value,
            "pressure_level": state.system_state.pressure_level.value,
            "temperature_level": state.system_state.temperature_level.value,
            "electrical_state": state.system_state.electrical_state.value,
        }
        return mapping.get(field_name)
