"""Evidence-based admission of physical templates. Replaces the old blanket withholding.

A template is admitted only if its wording matches the reviewed record and every item it
uses has a sourced limit that the stated temperature does not exceed. Scores, labels and
caller flags cannot admit anything. Hazard blocks and preconditions still run first and separately.
"""
import hashlib
import json
from pathlib import Path

from macgyver.solvers import limits as LIM, text as T

RECORD = Path(__file__).resolve().parent.parent / "knowledge" / "template_admission.json"


def instruction_sha(instructions):
    return hashlib.sha256(json.dumps(instructions, ensure_ascii=False).encode("utf-8")).hexdigest()


def _reviewed():
    return json.loads(RECORD.read_text(encoding="utf-8"))["templates"]


def evaluate(template_id, instructions, used_items, required_c):
    """Return (admitted, reasons, item evidence). Reasons name what is missing."""
    reasons, evidence = [], {}
    record = _reviewed().get(template_id)
    if record is None or record["instructions_sha"] != instruction_sha(instructions):
        reasons.append("This template's wording is not the reviewed record, so no action plan is admitted.")
    if not used_items:
        reasons.append("No listed item supplies what this template needs.")
    for item in used_items:
        verdict, reason, found = LIM.check_item(item.replace("_", " "), required_c)
        if found:
            evidence[item] = found
        if verdict == "over_limit":
            reasons.append(reason)
        elif verdict == "no_record" or (found and found["status"] == "assumed"):
            reasons.append(f"{item.replace('_', ' ')} has no sourced limit, so no action plan using it is admitted on evidence.")
    return not reasons, reasons, evidence
