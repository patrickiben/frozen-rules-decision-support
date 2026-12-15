"""Recommendation and outcome audit records, in memory unless explicitly enabled."""
import copy
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from macgyver.persistence import atomic_write, state_lock
from macgyver.meta import context_from_state


class FeedbackCollector:
    def __init__(self, path: Optional[str] = None, app_version: str = "1.14.0-dev1"):
        self.path = Path(path) if path else None
        self.app_version = app_version
        self.records = []
        self._read()

    def _read(self):
        if self.path is None or not self.path.exists():
            return
        records = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                value = json.loads(line)
                if isinstance(value, dict):
                    records.append(value)
            except (ValueError, TypeError):
                continue
        self.records = records

    def _append(self, record):
        updated = self.records + [record]
        if self.path is not None:
            atomic_write(self.path, "".join(json.dumps(r, allow_nan=False) + "\n" for r in updated))
        self.records = updated

    def find_recommendation(self, event_id):
        self._read()
        return next((copy.deepcopy(r) for r in self.records if r.get("event_id") == event_id and "type" not in r), None)

    def find_outcome(self, event_id):
        self._read()
        return next((copy.deepcopy(r) for r in self.records if r.get("type") == "outcome" and r.get("parent_event_id") == event_id), None)

    def scenario_hash(self, state):
        return hashlib.sha256(json.dumps(state.to_dict(), sort_keys=True).encode()).hexdigest()[:16]

    def log_recommendation(self, state, decision, kb_version):
        event_id = str(uuid.uuid4())
        audit = copy.deepcopy(getattr(decision, "_learning_audit", {}))
        record = {"event_id": event_id, "timestamp": datetime.now(timezone.utc).isoformat(),
            "app_version": self.app_version, "kb_version": kb_version,
            "scenario_hash": self.scenario_hash(state),
            # Retain structured scenario fields; free-text notes are not required for learning.
            "intake": {"problem_class": state.problem_class, "user_skill_level": state.user_skill_level},
            "context_schema_version": 1,
            "context": copy.deepcopy(context_from_state(state)),
            "decision_status": decision.status,
            "recommended_plan_id": decision.recommended_plan.option_id if decision.recommended_plan else None,
            "feasibility_score": decision.feasibility_score, "confidence": decision.confidence,
            "risk_class": decision.risk_class,
            **audit}
        with state_lock(self.path.parent if self.path else None):
            self._read()
            self._append(record)
        return event_id

    def log_outcome(self, event_id, user_attempted, outcome, duration_minutes=None,
                    failure_mode=None, safety_incident=False, user_notes=None):
        """At most one audit outcome per event, independent of learning rollback."""
        with state_lock(self.path.parent if self.path else None):
            self._read()
            if any(r.get("type") == "outcome" and r.get("parent_event_id") == event_id for r in self.records):
                return "already_logged"
            if not any(r.get("event_id") == event_id for r in self.records):
                return "unknown_event"
            record = {"type": "outcome", "parent_event_id": event_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "user_attempted": bool(user_attempted), "outcome": outcome,
                "duration_minutes": duration_minutes, "failure_mode": failure_mode,
                "safety_incident": bool(safety_incident) or outcome == "dangerous_failure",
                "user_notes": user_notes}
            self._append(record)
            return "logged"
