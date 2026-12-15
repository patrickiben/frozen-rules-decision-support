"""Material limit checks from sourced records. Hard vetoes here never come from a learned score or from retrieval."""
import json
from pathlib import Path

from macgyver.solvers import text as T

KNOWLEDGE = Path(__file__).resolve().parents[2] / "knowledge"
_SOURCES = None


def _sources():
    global _SOURCES
    if _SOURCES is None:
        _SOURCES = json.loads((KNOWLEDGE / "evidence_sources.json").read_text(encoding="utf-8"))
    return _SOURCES


def evidence_for(key):
    record = T.limits()[key]["max_service"]
    out = {"item": key, "display": T.limits()[key]["display"], "limit_c": record["value_c"], "status": record["status"],
           "product": record["product"], "note": record["note"], "uncertainty_c": record["uncertainty_c"]}
    claim = record.get("claim_id")
    if claim:
        source_id = claim.split("_", 3)
        for sid, source in _sources().items():
            fact = source.get("facts", {}).get(claim)
            if fact:
                out.update(quote=fact["quote"], locator=fact["locator"], url=source["url"], publisher=source["publisher"],
                           source_title=source["title"], retrieved_on=source["retrieved_on"], copy_note=source.get("copy_note"))
                break
    return out


def check_item(phrase, required_c):
    """(verdict, reason, evidence). Verdicts: ok, thin_margin, over_limit, no_record."""
    key = T.item_key(phrase)
    if key is None:
        return "no_record", f"No limit record for {phrase}; treated as assumed.", None
    evidence = evidence_for(key)
    limit, margin = evidence["limit_c"], evidence["uncertainty_c"]
    if required_c is None:
        return "ok", f"{evidence['display']}: limit about {limit} °C; the temperature here is not stated.", evidence
    if required_c > limit:
        return "over_limit", f"{evidence['display']} is limited to about {limit} °C and it is {required_c:g} °C here.", evidence
    if required_c > limit - margin:
        return "thin_margin", f"{evidence['display']} has a thin margin: about {limit} °C against {required_c:g} °C here.", evidence
    return "ok", f"{evidence['display']}: about {limit} °C against {required_c:g} °C here.", evidence
