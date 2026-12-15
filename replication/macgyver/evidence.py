"""Typed, scoped evidence records; provenance is not a truth or safety oracle.

Documented claims must match a separately recorded source fact in identity,
value, units and applicability. Legacy material ratings remain assumptions.
Neither a matching number nor a source URL qualifies a different claim.
"""
import copy
import hashlib
import json
import math
from datetime import date


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _valid_value(value):
    if value is None or isinstance(value, (str, bool)):
        return True
    if type(value) in (int, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_valid_value(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _valid_value(v) for k, v in value.items())
    return False


class EvidenceLedger:
    """A small, deterministic record validator and dependency tracker."""

    def __init__(self, sources=None, claims=None, *, as_of=None):
        self.sources = copy.deepcopy(sources or {})
        self.claims = {}
        self.duplicate_ids = set()
        self.as_of = date.fromisoformat(as_of) if as_of else date.today()
        for claim in claims or []:
            if not isinstance(claim, dict) or not isinstance(claim.get("claim_id"), str):
                raise ValueError("Each evidence claim needs a string claim_id.")
            key = claim["claim_id"]
            if key in self.claims:
                self.duplicate_ids.add(key)
            self.claims[key] = copy.deepcopy(claim)

    def inspect(self, claim_id):
        """Validate source binding without assuming applicability to a task."""
        claim = copy.deepcopy(self.claims.get(claim_id))
        if claim is None:
            return {"claim_id": claim_id, "status": "missing", "qualified": False,
                    "reasons": ["No evidence record exists for this claim."]}
        reasons = []
        if claim_id in self.duplicate_ids:
            reasons.append("Conflicting or duplicate claim identity.")
        for key in ("subject", "property"):
            if not isinstance(claim.get(key), str) or not claim[key]:
                reasons.append(f"Missing {key} identity.")
        if not _valid_value(claim.get("value")):
            reasons.append("Evidence value is non-finite or has an unsupported type.")
        if not isinstance(claim.get("conditions", {}), dict):
            reasons.append("Applicability conditions must be an explicit mapping.")
        status = claim.get("status", "unknown")
        source = self.sources.get(claim.get("source_id"))
        fact = None
        if status == "documented":
            if not claim.get("reviewed_on"):
                reasons.append("Claim review date is missing.")
            if not isinstance(source, dict):
                reasons.append("Source record is missing.")
            else:
                if source.get("source_kind") not in ("manufacturer", "public_authority", "service_provider", "peer_reviewed", "engineering_reference", "distributor_listing", "patent"):
                    reasons.append("Source type does not qualify a documented claim.")
                if not isinstance(source.get("url"), str) or not source["url"].startswith("https://"):
                    reasons.append("Source has no inspectable HTTPS reference.")
                facts = source.get("facts", {})
                fact = facts.get(claim.get("source_fact_id")) if isinstance(facts, dict) else None
                if not isinstance(fact, dict):
                    reasons.append("The referenced source fact does not exist.")
                else:
                    for key in ("subject", "property", "value", "unit", "conditions"):
                        # Canonical JSON distinguishes True from 1 as well as units.
                        try:
                            equal = _canonical(claim.get(key, {} if key == "conditions" else None)) == _canonical(fact.get(key, {} if key == "conditions" else None))
                        except (TypeError, ValueError):
                            equal = False
                        if not equal:
                            reasons.append(f"Claim {key} does not match the cited source fact.")
                    if not fact.get("locator"):
                        reasons.append("The source fact has no page or section locator.")
                if not source.get("retrieved_on"):
                    reasons.append("Source retrieval date is missing.")
        elif status not in ("assumed", "user_reported", "unknown", "contradicted"):
            reasons.append("Unsupported evidence status.")
        for label, value in (("reviewed_on", claim.get("reviewed_on")),
                             ("retrieved_on", source.get("retrieved_on") if isinstance(source, dict) else None)):
            if value:
                try:
                    if date.fromisoformat(value) > self.as_of:
                        reasons.append(f"{label} is in the future.")
                except (TypeError, ValueError):
                    reasons.append(f"Invalid {label} date.")
        expired = False
        if claim.get("valid_until"):
            try:
                expired = date.fromisoformat(claim["valid_until"]) < self.as_of
            except (TypeError, ValueError):
                reasons.append("Invalid evidence expiry date.")
        qualified = status == "documented" and not reasons and not expired
        return {**claim, "status": "invalid" if reasons else "stale" if expired else status,
                "qualified": qualified, "reasons": reasons + (["The declared evidence lifetime has expired."] if expired else []),
                "quote": fact.get("quote") if isinstance(fact, dict) else None,
                "locator": fact.get("locator") if isinstance(fact, dict) else None,
                "source": ({k: source.get(k) for k in ("title", "url", "publisher", "source_kind", "retrieved_on", "scope")} if isinstance(source, dict) else None)}

    def resolve(self, subject, property_name, *, context=None, expected_unit=None):
        """Only exact identities and conditions can qualify a task dependency."""
        candidates = [self.inspect(key) for key, claim in self.claims.items()
                      if claim.get("subject") == subject and claim.get("property") == property_name]
        if not candidates:
            return {"subject": subject, "property": property_name, "status": "missing",
                    "qualified": False, "reasons": ["No exact subject/property evidence record."]}
        valid = []
        for record in candidates:
            if expected_unit is not None and record.get("unit") != expected_unit:
                record["qualified"] = False
                record["status"] = "unit_mismatch"
                record["reasons"].append("Evidence units do not match the requested property units.")
            conditions = record.get("conditions", {})
            if record["qualified"] and any((context or {}).get(key) != value for key, value in conditions.items()):
                record["qualified"] = False
                record["status"] = "needs_context"
                record["reasons"].append("The task does not confirm all source applicability conditions.")
            if record["qualified"]:
                valid.append(record)
        if len({_canonical((r.get("value"), r.get("unit"))) for r in valid}) > 1:
            return {"subject": subject, "property": property_name, "status": "conflict",
                    "qualified": False, "reasons": ["Applicable sources disagree; do not average away the conflict."],
                    "claim_ids": sorted(r["claim_id"] for r in valid)}
        return copy.deepcopy(sorted(valid or candidates, key=lambda r: r["claim_id"])[0])

    def capture_dependencies(self, facts, claim_ids):
        # A new competing claim can change an answer without editing the old ID.
        identities = {(self.claims[key].get("subject"), self.claims[key].get("property"))
                      for key in claim_ids if key in self.claims}
        expanded_ids = set(claim_ids) | {key for key, value in self.claims.items()
                       if (value.get("subject"), value.get("property")) in identities}
        claims = {key: self.inspect(key) for key in sorted(expanded_ids)}
        source_ids = {self.claims[key].get("source_id") for key in expanded_ids if key in self.claims}
        payload = {"facts": copy.deepcopy(facts), "claims": claims,
                   "sources": {key: self.sources.get(key) for key in sorted(x for x in source_ids if x)}}
        return {"sha256": hashlib.sha256(_canonical(payload).encode()).hexdigest(), "payload": payload}

    def check_dependencies(self, captured, facts, claim_ids):
        current = self.capture_dependencies(facts, claim_ids)
        matches = captured.get("sha256") == current["sha256"]
        return {"status": "current" if matches else "needs_reconfirmation", "matches": matches,
                "reason": "Recorded facts and evidence are unchanged." if matches else "An input, claim, source, or evidence lifetime changed; reassess dependent conclusions.",
                "current_sha256": current["sha256"]}

    def inventory_audit(self, inventory, materials):
        """Make legacy heuristic ratings explicit without laundering them as facts."""
        records = []
        for item in sorted({item.item for item in inventory}):
            material = materials.get(item)
            if not material:
                records.append({"subject": item, "status": "unknown", "qualified": False,
                                "reason": "No material model or qualified properties are available."})
                continue
            for group in ("affordance_scores", "properties"):
                for prop, value in sorted(material.get(group, {}).items()):
                    unit = {"thermal_tolerance_c": "degC", "pressure_tolerance_psi": "psi", "load_capacity_kg": "kg"}.get(prop, "dimensionless" if group == "affordance_scores" else None)
                    supported = self.resolve(item, prop, expected_unit=unit)
                    if supported.get("qualified") and _canonical(supported.get("value")) == _canonical(value):
                        records.append(supported)
                    else:
                        records.append({"claim_id": f"legacy:{item}:{prop}", "subject": item, "property": prop,
                            "value": value, "unit": unit, "status": "assumed", "qualified": False,
                            "source_id": "legacy_prototype_material_model", "conditions": {},
                            "reason": "Illustrative model value from the original package; no qualified source supports this generic material property."})
        return {"records": records, "qualified_count": sum(r["qualified"] for r in records),
                "assumed_count": sum(r["status"] == "assumed" for r in records),
                "unknown_material_count": sum(r["status"] == "unknown" for r in records),
                "limitation": "Source binding checks identity, units, scope and freshness; it does not prove the source true or establish real-world safety."}
