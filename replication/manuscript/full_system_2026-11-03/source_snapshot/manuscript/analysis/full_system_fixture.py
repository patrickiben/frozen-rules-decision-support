"""Explicit symbolic task fixtures for the pinned, unchanged pipeline.

No physical success claim is attached to these configured demands or domains.
The production admission function, material limits and anchor are not bypassed.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path

TEMPLATE_IDS = (
    "temporary_hose_wrap", "duct_tape_only_patch", "improvised_insulation",
)
DEFAULT_DOMAINS = ("fluid_leak", "mechanical_binding", "cold_exposure")
KB_FILES = (
    "aliases.json", "materials.json", "templates.json", "safety_rules.json",
    "queries.json", "substitutions.json", "evidence_sources.json",
    "evidence_claims.json", "reflex_kb.json",
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def write_fixture(runtime_root, target_dir, *, domains=DEFAULT_DOMAINS,
                  demands=None, benign_question_ranges=False):
    """Write a declared KB copy; return a manifest containing every changed field.

    demands is {reviewed_template_id: {existing_affordance: positive_mass}}.
    Material capabilities/properties, instructions, risk tags and preconditions
    are copied verbatim. The optional benign ranges narrow only the hypothetical
    pressure/temperature answer sets; actual safety checks are unchanged.
    """
    root, target = Path(runtime_root).resolve(), Path(target_dir).resolve()
    source = root / "knowledge"
    if target == source or source in target.parents:
        raise ValueError("Fixture must be outside the runtime knowledge directory")
    domains = tuple(domains)
    if not domains or len(set(domains)) != len(domains) or any(
        not isinstance(d, str) or not d or d.strip().lower().replace(" ", "_") != d
        for d in domains
    ):
        raise ValueError("Domains must be unique normalized names")
    demands = copy.deepcopy(demands or {})
    if set(demands) - set(TEMPLATE_IDS):
        raise ValueError("Only the three reviewed template IDs may be configured")
    original = json.loads((source / "templates.json").read_text())
    templates = copy.deepcopy(original)
    by_id = {row["template_id"]: row for row in templates}
    if not set(TEMPLATE_IDS) <= set(by_id):
        raise ValueError("Pinned template inventory is not the expected one")
    changes = []
    for template_id in TEMPLATE_IDS:
        row = by_id[template_id]
        changes.append({"file": "templates.json", "record": template_id,
                        "field": "problem_classes", "before": row["problem_classes"],
                        "after": list(domains)})
        row["problem_classes"] = list(domains)
        if template_id in demands:
            configured = demands[template_id]
            if not isinstance(configured, dict) or not configured:
                raise ValueError("Demand maps must be nonempty")
            if set(configured) - set(row["required_affordances"]):
                raise ValueError("Do not invent a new affordance in this fixture")
            if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0
                   for v in configured.values()):
                raise ValueError("Demand masses must be positive and finite")
            # Keep every existing demand, including every critical demand.
            if set(configured) != set(row["required_affordances"]):
                raise ValueError("All original demands must remain present")
            changes.append({"file": "templates.json", "record": template_id,
                            "field": "required_affordances",
                            "before": row["required_affordances"],
                            "after": configured})
            row["required_affordances"] = configured
    reviewed = json.loads((source / "template_admission.json").read_text())["templates"]
    for template_id in TEMPLATE_IDS:
        digest = _sha(json.dumps(by_id[template_id]["instructions"],
                                 ensure_ascii=False).encode())
        if reviewed[template_id]["instructions_sha"] != digest:
            raise ValueError("Instructions do not match the pinned admission record")

    queries = json.loads((source / "queries.json").read_text())
    for query in queries:
        field = query["variable_path"].split(".")[1]
        if field not in ("fluid_type", "pressure_level", "temperature_level"):
            continue
        applies = list(dict.fromkeys(query["applies_to"] + list(domains)))
        changes.append({"file": "queries.json", "record": query["query_id"],
                        "field": "applies_to", "before": query["applies_to"],
                        "after": applies})
        query["applies_to"] = applies
        if benign_question_ranges and field in ("pressure_level", "temperature_level"):
            values = ["none", "dripping"] if field == "pressure_level" else ["cold", "warm"]
            changes.append({"file": "queries.json", "record": query["query_id"],
                            "field": "answer_options", "before": query["answer_options"],
                            "after": values})
            query["answer_options"] = values

    target.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for name in KB_FILES:
        path = source / name
        if not path.exists():
            continue
        before = path.read_bytes()
        after = _json_bytes(templates) if name == "templates.json" else (
            _json_bytes(queries) if name == "queries.json" else before)
        (target / name).write_bytes(after)
        hashes[name] = {"source_sha256": _sha(before), "fixture_sha256": _sha(after)}
    materials = json.loads((target / "materials.json").read_text())
    external = {}
    for name in ("template_admission.json", "material_limits.json", "item_limits.json",
                 "evidence_sources.json"):
        if (source / name).exists():
            external[name] = _sha((source / name).read_bytes())
    manifest = {
        "schema_version": 1, "runtime_root": str(root), "kb_dir": str(target),
        "scope": "Symbolic configured tasks; no physical success validation.",
        "template_ids": list(TEMPLATE_IDS), "domains": list(domains),
        "benign_question_ranges": bool(benign_question_ranges),
        "changes": changes, "files": hashes,
        "global_admission_dependencies": external,
        "template_details": {name: by_id[name] for name in TEMPLATE_IDS},
        "material_details": materials,
        "unchanged": ["anchor", "admission function", "admitted instruction hashes",
                      "material records and limits", "template preconditions",
                      "critical-demand flags", "risk tags", "abort conditions",
                      "runtime algorithms"],
    }
    (target / "fixture_manifest.json").write_bytes(_json_bytes(manifest))
    return manifest


def raw_case(domain, inventory, *, unknown_fields=(), skill="general", ambient_c=20.0):
    """A visible input helper; it receives no hidden outcomes or item effectiveness."""
    values = {
        "problem_class": domain, "problem_text": "Symbolic computational task.",
        "inventory": copy.deepcopy(inventory), "user_skill_level": skill,
        "fluid_type": "water", "pressure_level": "none",
        "temperature_level": "cold", "electrical_state": "de_energized",
        "ambient_temp_c": ambient_c, "asked_queries": [],
    }
    for field in unknown_fields:
        if field not in ("fluid_type", "pressure_level", "temperature_level", "electrical_state"):
            raise ValueError("Unknown field is not supported by the pinned parser")
        values[field] = "unknown"
    return values
