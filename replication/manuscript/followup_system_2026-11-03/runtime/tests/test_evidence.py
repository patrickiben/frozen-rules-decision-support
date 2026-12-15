"""Adversarial provenance cases: equal numbers are not interchangeable claims."""
import copy
import unittest

from macgyver.evidence import EvidenceLedger
from macgyver.schemas import InventoryItem


def fixture():
    fact = {"subject": "named_product", "property": "bond_wait", "value": 24,
            "unit": "hours", "conditions": {"surface": "smooth", "location": "indoor"},
            "locator": "Application instructions"}
    sources = {"maker": {"title": "Synthetic test fixture", "publisher": "Fixture",
                "url": "https://example.test/instructions", "source_kind": "manufacturer",
                "retrieved_on": "2026-10-31", "scope": "Named product only", "facts": {"wait": fact}}}
    claim = {k: copy.deepcopy(v) for k, v in fact.items() if k != "locator"}
    claim.update({"claim_id": "wait_claim", "source_id": "maker", "source_fact_id": "wait",
                  "status": "documented", "reviewed_on": "2026-10-31"})
    return sources, [claim]


class EvidenceTests(unittest.TestCase):
    def test_exact_scoped_claim_and_input_immutability(self):
        sources, claims = fixture()
        original = copy.deepcopy((sources, claims))
        ledger = EvidenceLedger(sources, claims, as_of="2026-10-31")
        result = ledger.resolve("named_product", "bond_wait", expected_unit="hours",
                                context={"surface": "smooth", "location": "indoor"})
        self.assertTrue(result["qualified"])
        result["conditions"]["surface"] = "fabric"
        self.assertEqual((sources, claims), original)
        self.assertEqual(ledger.inspect("wait_claim")["conditions"]["surface"], "smooth")

    def test_same_number_wrong_units_identity_or_meaning_rejected(self):
        for field, value in (("unit", "seconds"), ("subject", "generic_tape"),
                             ("property", "load_capacity"), ("value", 25),
                             ("conditions", {})):
            sources, claims = fixture()
            claims[0][field] = value
            result = EvidenceLedger(sources, claims, as_of="2026-10-31").inspect("wait_claim")
            self.assertFalse(result["qualified"], field)
            self.assertEqual(result["status"], "invalid", field)

    def test_missing_source_fact_or_locator_never_qualifies(self):
        for mutation in ("missing_source", "missing_fact", "missing_locator", "malformed_facts", "missing_review"):
            sources, claims = fixture()
            if mutation == "missing_source": sources.clear()
            elif mutation == "missing_fact": sources["maker"]["facts"].clear()
            elif mutation == "missing_locator": sources["maker"]["facts"]["wait"].pop("locator")
            elif mutation == "malformed_facts": sources["maker"]["facts"] = []
            else: claims[0].pop("reviewed_on")
            self.assertFalse(EvidenceLedger(sources, claims, as_of="2026-10-31").inspect("wait_claim")["qualified"], mutation)

    def test_missing_or_incompatible_context_is_not_approved(self):
        sources, claims = fixture()
        ledger = EvidenceLedger(sources, claims, as_of="2026-10-31")
        for context in ({}, {"surface": "smooth"}, {"surface": "fabric", "location": "indoor"}):
            record = ledger.resolve("named_product", "bond_wait", context=context)
            self.assertEqual(record["status"], "needs_context")
            self.assertFalse(record["qualified"])
        self.assertFalse(ledger.resolve("named_product", "bond_wait", context={"surface": "smooth", "location": "indoor"}, expected_unit="seconds")["qualified"])

    def test_expiry_future_dates_and_nan_fail(self):
        for mutation in ("expired", "future", "nan"):
            sources, claims = fixture()
            if mutation == "expired": claims[0]["valid_until"] = "2026-10-30"
            elif mutation == "future": claims[0]["reviewed_on"] = "2026-11-01"
            else: claims[0]["value"] = float("nan")
            self.assertFalse(EvidenceLedger(sources, claims, as_of="2026-10-31").inspect("wait_claim")["qualified"], mutation)

    def test_conflicting_claims_are_not_averaged(self):
        sources, claims = fixture()
        sources["other"] = copy.deepcopy(sources["maker"])
        sources["other"]["facts"]["wait"]["value"] = 48
        second = {**claims[0], "claim_id": "second", "source_id": "other", "value": 48}
        result = EvidenceLedger(sources, claims+[second], as_of="2026-10-31").resolve(
            "named_product", "bond_wait", context={"surface": "smooth", "location": "indoor"})
        self.assertEqual(result["status"], "conflict")
        self.assertFalse(result["qualified"])

    def test_duplicate_id_cannot_override_claim(self):
        sources, claims = fixture()
        self.assertFalse(EvidenceLedger(sources, claims+copy.deepcopy(claims), as_of="2026-10-31").inspect("wait_claim")["qualified"])

    def test_changed_observation_source_or_expiry_invalidates_dependency(self):
        sources, claims = fixture()
        ledger = EvidenceLedger(sources, claims, as_of="2026-10-31")
        observed = {"surface": "smooth", "inventory": ["named_product"]}
        captured = ledger.capture_dependencies(observed, ["wait_claim"])
        self.assertTrue(ledger.check_dependencies(captured, observed, ["wait_claim"])["matches"])
        self.assertFalse(ledger.check_dependencies(captured, {**observed, "surface": "fabric"}, ["wait_claim"])["matches"])
        sources["maker"]["scope"] = "A revised product family"
        changed = EvidenceLedger(sources, claims, as_of="2026-10-31")
        self.assertEqual(changed.check_dependencies(captured, observed, ["wait_claim"])["status"], "needs_reconfirmation")

    def test_legacy_generic_limits_remain_assumptions(self):
        ledger = EvidenceLedger()
        audit = ledger.inventory_audit([InventoryItem("duct_tape"), InventoryItem("unknown_item")],
                    {"duct_tape": {"properties": {"load_capacity_kg": 5}, "affordance_scores": {"wrap": .6}}})
        self.assertEqual(audit["qualified_count"], 0)
        self.assertEqual(audit["assumed_count"], 2)
        self.assertEqual(audit["unknown_material_count"], 1)


if __name__ == "__main__":
    unittest.main()
