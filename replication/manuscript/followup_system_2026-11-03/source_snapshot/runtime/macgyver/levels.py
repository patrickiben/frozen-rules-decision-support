"""The eight levels as data: context, update frequency, retention, rate, local objective and permissions.

Follows the design's level table and permission model. L0 and L7 are frozen. A proposed update applies on its own
only if its level is adaptive, it is not safety-critical, no person must review it, its path is outside the frozen
list, and enough evidence supports it. The ledger records each level's local objective as the system runs, so the
per-level objectives are measured values and not only names.
"""
import json
import re
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTO_LEVELS = {"L2_active_inference", "L3_planner", "L4_transport", "L5_decision", "L6_meta_learner"}
FROZEN_PATH_STARTS = ("safety_rules.", "anchor.", "constitution.", "hard_blocks.", "emergency_routing.")
MIN_EVIDENCE = 20


def load_levels(path=None):
    levels = json.loads(Path(path or ROOT / "config/levels.json").read_text(encoding="utf-8"))["levels"]
    return {row["level_id"]: row for row in levels}


def validate_levels(levels):
    """Fail closed if the table would let a frozen level learn."""
    for name in ("L0_constitution", "L7_knowledge_pack"):
        row = levels.get(name)
        if not row or not row.get("safety_frozen") or row.get("retention_alpha") != 1.0 or row.get("learning_rate_eta") != 0.0 or row.get("allowed_update_targets"):
            raise ValueError(f"{name} must be frozen, with retention 1, rate 0 and no update targets")
    for name, row in levels.items():
        if row.get("safety_frozen") and (row.get("retention_alpha") != 1.0 or row.get("learning_rate_eta") != 0.0):
            raise ValueError(f"{name} is frozen but declares learning")
    return levels


def can_auto_apply(action, levels):
    """action: target_level, parameter_path, evidence_count, safety_critical, requires_human_review."""
    row = levels.get(action.get("target_level"))
    if row is None or row.get("safety_frozen") or action.get("safety_critical") is not False or action.get("requires_human_review") is not False:
        return False
    if action["target_level"] not in AUTO_LEVELS:
        return False
    path = action.get("parameter_path")
    if not isinstance(path, str) or path.startswith(FROZEN_PATH_STARTS) or ".safe_use_constraints" in path or ".preconditions" in path:
        return False
    if not any(path.startswith(target) for target in row.get("allowed_update_targets", [])):
        return False
    evidence = action.get("evidence_count")
    return type(evidence) is int and evidence >= MIN_EVIDENCE


class LevelLedger:
    """Rolling local objectives per level."""

    def __init__(self, levels, window=200):
        self.levels, self.window = levels, window
        self.values = {}

    def record(self, level_id, name, value):
        if level_id not in self.levels:
            raise ValueError(f"Unknown level {level_id}")
        self.values.setdefault(level_id, {}).setdefault(name, deque(maxlen=self.window)).append(float(value))

    def report(self):
        return {level: {name: {"mean": sum(v) / len(v), "n": len(v)} for name, v in rows.items()} for level, rows in self.values.items()}


def read_features(path=None):
    """Flags and tier budgets from features.yaml, without a YAML dependency."""
    text = Path(path or ROOT / "config/features.yaml").read_text(encoding="utf-8")
    flags = {name: value == "true" for name, value in re.findall(r"^  (\w+): (true|false)$", text, re.M)}
    budgets = {}
    for tier in ("reflex", "core", "max"):
        block = re.search(rf"^  {tier}:\n((?:    .*\n?)+)", text, re.M)
        budgets[tier] = {k: (float(v) if v not in ("true", "false") else v == "true") for k, v in re.findall(r"^    (\w+): (\S+)$", block.group(1), re.M)} if block else {}
    return {"flags": flags, "budgets": budgets}
