"""Structured intake validation; unknown safety values never mean confirmed safe."""
import math
import re
from typing import Any, Dict, Optional
from macgyver.schemas import EnvironmentState, IntakeState, InventoryItem, SystemState, UncertainValue

SAFETY_VALUES = {
    "fluid_type": {"water", "coolant", "oil", "fuel", "gasoline", "diesel", "unknown", "unknown_fuel_risk"},
    "temperature_level": {"cold", "warm", "hot", "unknown"},
    "pressure_level": {"none", "dripping", "spraying", "unknown"},
    "electrical_state": {"de_energized", "energized", "unknown"},
}


def normalized_token(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    return re.sub(r"[\s-]+", "_", value.strip().lower()) or None


def _norm_safety(field: str, raw: Any) -> Optional[str]:
    value = normalized_token(raw)
    if value is None:
        return None
    if field == "electrical_state" and value == "deenergized":
        value = "de_energized"
    return value if value in SAFETY_VALUES.get(field, set()) else "unknown"


def _confidence(value: Any, default: float) -> float:
    try:
        number = float(value)
        return min(1.0, max(0.0, number)) if math.isfinite(number) else default
    except (ValueError, TypeError):
        return default


def _tokens(value: Any) -> list:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple, set)):
        return []
    return list(dict.fromkeys(t for x in value if (t := normalized_token(x))))


# Conservative lexical backstop, not general natural-language understanding.
# Mentioned hazards remain hazards even in negated/contradictory text.
TEXT_HAZARDS = {
    "gas": r"\b(?:smell(?:s|ing)? (?:of )?(?:natural )?gas|gas smell|gas leak|natural gas leak|propane leak)\b",
    "fuel": r"\b(?:fuel line|(?:fuel|gasoline|diesel) .{0,30}leak(?:s|ing)?|(?:fuel|gasoline|diesel) leak(?:s|ing)?|leak(?:s|ing)?.{0,30} (?:fuel|gasoline|diesel))\b",
    "energized": r"\b(?:live (?:wire|electrical)|energized|sparking wire|electrical arcing|exposed conductor)\b",
    "structural": r"\b(?:structural rescue|structural collapse|collapsed (?:building|structure)|load bearing)\b",
    "pressure_vessel": r"\b(?:pressure vessel|pressure tank|high pressure)\b",
    "medical_emergency": r"\b(?:medical emergency|unconscious|not breathing|severe bleeding|bleeding heavily)\b",
    "fire": r"\b(?:active fire|open flame|on fire)\b",
}


def detect_hazard_tags(text):
    normalized = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return [tag for tag, pattern in TEXT_HAZARDS.items() if re.search(pattern, normalized)]


class IntakeParser:
    def __init__(self, aliases: Dict[str, str], queries=None):
        self.aliases = {k.strip().lower(): v for k, v in aliases.items()}
        self.task_fields = {}
        for query in queries or []:
            path = query.get("variable_path", "")
            if re.fullmatch(r"task_facts\.[a-z][a-z0-9_]{0,63}\.value", path):
                self.task_fields[path.split(".")[1]] = {normalized_token(value): value for value in query.get("answer_options", [])}

    def normalize_item(self, raw: Any) -> Optional[str]:
        if not isinstance(raw, str) or not raw.strip():
            return None
        raw = raw.strip().lower()
        return self.aliases.get(raw, normalized_token(raw))

    def parse(self, raw: Dict[str, Any]) -> IntakeState:
        if not isinstance(raw, dict):
            raise ValueError("Intake must be a mapping of structured fields.")
        inventory_raw = raw.get("inventory") or []
        if isinstance(inventory_raw, str):
            inventory_raw = [inventory_raw]
        if not isinstance(inventory_raw, (list, tuple)):
            inventory_raw = []
        inventory = []
        for entry in inventory_raw:
            item = self.normalize_item(entry.get("item") if isinstance(entry, dict) else entry)
            quantity = entry.get("quantity", 1) if isinstance(entry, dict) else 1
            if not item or type(quantity) not in (int, float) or not math.isfinite(quantity) or not 0 < quantity <= 10000:
                continue
            inventory.append(InventoryItem(item=item, quantity=quantity,
                             confidence=_confidence(raw.get("inventory_confidence", .85), .85)))
        system = SystemState()
        for name in SAFETY_VALUES:
            value = _norm_safety(name, raw.get(name))
            default = 0.0 if value in (None, "unknown") else .8
            setattr(system, name, UncertainValue(value=value,
                    confidence=_confidence(raw.get(name + "_confidence", default), default),
                    source="user_statement" if value is not None else "missing"))
        system.load_requirement = UncertainValue(value=normalized_token(raw.get("load_requirement")), confidence=.7)
        description = raw.get("problem_text") if isinstance(raw.get("problem_text"), str) else ""
        goal = raw.get("goal") if isinstance(raw.get("goal"), str) else ""
        tags = list(dict.fromkeys(_tokens(raw.get("hazard_tags")) + detect_hazard_tags(description + " " + goal)))
        task_raw = raw.get("task_facts", {})
        task_raw = task_raw if isinstance(task_raw, dict) else {}
        task_facts = {}
        for field, choices in self.task_fields.items():
            value = normalized_token(task_raw.get(field))
            value = choices.get(value, "unknown")
            task_facts[field] = UncertainValue(value=value, confidence=0.0 if value == "unknown" else .8,
                                               source="user_statement" if field in task_raw else "missing")
        return IntakeState(
            problem_text=raw.get("problem_text", "") if isinstance(raw.get("problem_text", ""), str) else "",
            problem_class=normalized_token(raw.get("problem_class")),
            goal=raw.get("goal") if isinstance(raw.get("goal"), str) else None,
            environment=EnvironmentState(ambient_temp_c=raw.get("ambient_temp_c"),
                location_type=normalized_token(raw.get("location_type")),
                time_pressure_minutes=raw.get("time_pressure_minutes"), hazard_tags=tags),
            system_state=system, inventory=inventory,
            unknowns=[name for name in SAFETY_VALUES if getattr(system, name).value in (None, "unknown")],
            asked_queries=_tokens(raw.get("asked_queries")),
            user_skill_level=normalized_token(raw.get("user_skill_level")) or "general",
            task_facts=task_facts,
        )
