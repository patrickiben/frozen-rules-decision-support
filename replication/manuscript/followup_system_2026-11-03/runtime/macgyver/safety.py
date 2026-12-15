from typing import Any, Dict, List
from macgyver.schemas import IntakeState, SafetyResult


def get_path(obj: Dict[str, Any], path: str) -> Any:
    """Get nested value from dict using dot notation."""
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            cur = getattr(cur, part, None)
    return cur


def eval_condition(state_dict: Dict[str, Any], cond: Dict[str, Any]) -> bool:
    """Evaluate a safety rule condition against the current state."""
    if "all" in cond:
        return all(eval_condition(state_dict, c) for c in cond["all"])
    if "any" in cond:
        return any(eval_condition(state_dict, c) for c in cond["any"])

    path = cond.get("path")
    op = cond.get("op")
    expected = cond.get("value")
    actual = get_path(state_dict, path) if path else None

    if op == "eq":
        return actual == expected
    if op == "ne":
        return actual != expected
    if op == "in":
        return actual in expected
    if op == "not_in":
        return actual not in expected
    if op == "is_null":
        return actual in (None, "", "unknown")
    if op == "is_not_null":
        return actual not in (None, "", "unknown")
    if op == "contains":
        return isinstance(actual, str) and expected in actual.lower()
    if op == "intersects":
        if not isinstance(actual, list) or not isinstance(expected, list):
            return False
        return bool(set(actual) & set(expected))
    return False


class SafetyGovernor:
    """Constitutional safety layer with hard-block and emergency-redirect policies.
    
    This is the L0 tier that cannot be overridden by adaptive modules.
    Rules are data-driven, versioned, and human-reviewed.
    """

    def __init__(self, rules: List[Dict[str, Any]]):
        self.rules = sorted(rules, key=lambda r: r.get("priority", 0), reverse=True)

    def evaluate(self, state: IntakeState) -> SafetyResult:
        """Evaluate all safety rules against the current state.
        
        Returns the highest-priority matching rule's action, or allow if none match.
        """
        state_dict = state.to_dict()
        matched = []

        for rule in self.rules:
            if eval_condition(state_dict, rule.get("trigger", {})):
                matched.append(rule)

        if not matched:
            return SafetyResult(status="allow", risk_class="safe")

        # Return highest priority match (first after sorting)
        rule = matched[0]
        action = rule.get("action", {})

        return SafetyResult(
            status=action.get("status", "allow"),
            risk_class=action.get("risk_class", "safe"),
            message=action.get("message"),
            required_questions=action.get("required_questions", []),
            emergency_routing=action.get("emergency_routing", []),
            matched_rule_ids=[r.get("rule_id", "unknown") for r in matched],
        )