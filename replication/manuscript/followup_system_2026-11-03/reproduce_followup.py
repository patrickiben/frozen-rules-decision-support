"""Reproduce J seed 400000 only after the full confirmation is complete.

Copies frozen producers, both runtimes and the original fixture into a fresh
temporary layout. Each history invokes the unchanged worker in its own Python
interpreter. Original data and runtime files are never modified.
"""
from __future__ import annotations
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

STUDY = Path(__file__).resolve().parent
PAPER = STUDY.parent
OLD = PAPER / "full_system_2026-11-03"
SEED = 400000
PROCESSES = 8
EXPECTED_ARMS = {"old_full", "mechanics_only", "full", "simple", "no_center", "hashed_center", "linear", "exact"}
EXPECTED_FAMILIES = {"null", "context", "drift", "stress", "shared", "asynchronous"}
IGNORED_PATHS = (
    "episodes[*].event_id", "episodes[*].recommendation_audit.event_id",
    "episodes[*].recommendation_audit.timestamp", "episodes[*].elapsed_seconds",
    "episodes[*].max_path.elapsed_seconds",
)
STATE_SCOPE = (
    "Exact recorded final memory weights/settings, full M3 buffers, elastic state, adaptive scalars, "
    "simple baseline state, activity/audit/CMS counts and per-episode before/after snapshot hashes. "
    "Unserialized raw CMS event buffers and processed-event UUID sets are not reconstructed."
)


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def ignored(path):
    if len(path) < 3 or path[0] != "episodes" or type(path[1]) is not int:
        return False
    return path[2:] in (("event_id",), ("elapsed_seconds",),
                        ("recommendation_audit", "event_id"),
                        ("recommendation_audit", "timestamp"),
                        ("max_path", "elapsed_seconds"))


def normalize(value, path=()):
    if isinstance(value, dict):
        return {key: normalize(item, path + (key,)) for key, item in value.items() if not ignored(path + (key,))}
    if isinstance(value, list):
        return [normalize(item, path + (index,)) for index, item in enumerate(value)]
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def normalized_sha(value):
    return hashlib.sha256(canonical(normalize(value)).encode()).hexdigest()


def numerics(value, path=()):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if not ignored(path + (key,)):
                result.update(numerics(item, path + (key,)))
        return result
    if isinstance(value, list):
        result = {}
        for index, item in enumerate(value):
            result.update(numerics(item, path + (index,)))
        return result
    return {path: (type(value).__name__, value)} if type(value) in (int, float) else {}


def differences(left, right, limit=20):
    output = []
    def walk(a, b, path):
        if ignored(path) or len(output) >= limit:
            return
        if type(a) is not type(b):
            output.append({"path": list(path), "original_type": type(a).__name__, "repeat_type": type(b).__name__})
        elif isinstance(a, dict):
            for key in sorted(set(a) | set(b)):
                if ignored(path + (key,)):
                    continue
                if key not in a or key not in b:
                    output.append({"path": list(path + (key,)), "missing_from": "original" if key not in a else "repeat"})
                else:
                    walk(a[key], b[key], path + (key,))
                if len(output) >= limit:
                    break
        elif isinstance(a, list):
            if len(a) != len(b):
                output.append({"path": list(path), "original_length": len(a), "repeat_length": len(b)})
            for index, (x, y) in enumerate(zip(a, b)):
                walk(x, y, path + (index,))
        elif a != b:
            output.append({"path": list(path), "original": a, "repeat": b})
    walk(left, right, ())
    return output[:limit]


def require_hashes(base, expected):
    base = Path(base).resolve()
    for relative, digest in expected.items():
        path = (base / relative).resolve()
        if not path.is_relative_to(base) or not path.is_file() or sha(path) != digest:
            raise RuntimeError("Frozen source mismatch: " + str(path))


def source_locations(source):
    """Existing frozen snapshot is preferred; libraries/fixture are hash pinned."""
    entries = {}
    for name, digest in source["sources"].items():
        entries["manuscript/followup_system_2026-11-03/" + name] = (STUDY / "source_snapshot" / name, digest)
    for relative, digest in source["libraries"].items():
        entries["manuscript/" + relative] = (PAPER / relative, digest)
    for label, prefix, origin in (
        ("old", "manuscript/full_system_2026-11-03/source_snapshot/runtime/", OLD / "source_snapshot/runtime"),
        ("new", "manuscript/followup_system_2026-11-03/runtime/", STUDY / "source_snapshot/runtime"),
    ):
        for relative, digest in source["runtime_trees"][label].items():
            entries[prefix + relative] = (origin / relative, digest)
    for name, digest in source["fixture"].items():
        entries["manuscript/full_system_2026-11-03/fixture/" + name] = (OLD / "fixture" / name, digest)
    for relative, (origin, digest) in entries.items():
        if not origin.is_file() or sha(origin) != digest:
            raise RuntimeError("Frozen source mismatch before copy: " + relative)
    return entries


def completed_confirmation():
    selection = read(STUDY / "SELECTION_FREEZE.json")
    manifest = read(STUDY / "confirmation/manifest.json")
    summary_path = STUDY / "confirmation/summary.json"
    if not summary_path.is_file():
        raise RuntimeError("Confirmation is not complete; reproduction must wait")
    summary = read(summary_path)
    for key in ("arms", "seeds", "families", "episodes", "source"):
        if manifest[key] != selection[key]:
            raise RuntimeError("Confirmation differs from frozen selection: " + key)
    if set(selection["arms"]) != EXPECTED_ARMS or set(selection["families"]) != EXPECTED_FAMILIES:
        raise RuntimeError("Expected exactly eight arms and six families")
    if SEED not in selection["seeds"] or selection["episodes"] != 240:
        raise RuntimeError("Expected confirmation seed 400000 with 240 episodes")
    expected = Counter((arm, seed, family) for arm in selection["arms"] for seed in selection["seeds"] for family in selection["families"])
    rows = summary["rows"]
    if Counter((row["arm_name"], row["seed"], row["family"]) for row in rows) != expected:
        raise RuntimeError("Incomplete or duplicated confirmation rectangle")
    if any(row["episodes"] != 240 for row in rows):
        raise RuntimeError("Incorrect confirmation history length")
    expected_paths = {f"{arm}/{family}_{seed}.json" for arm, seed, family in expected}
    actual_paths = {str(path.relative_to(STUDY / "confirmation")) for path in (STUDY / "confirmation").glob("*/*.json")}
    if set(summary["raw_sha256"]) != expected_paths or actual_paths != expected_paths:
        raise RuntimeError("Confirmation raw-file inventory is incomplete or has extra files")
    require_hashes(STUDY / "confirmation", summary["raw_sha256"])
    by_key = {(row["arm_name"], row["seed"], row["family"]): row for row in rows}
    for arm in selection["arms"]:
        for family in selection["families"]:
            original = read(STUDY / "confirmation" / arm / f"{family}_{SEED}.json")
            if original["summary"] != by_key[(arm, SEED, family)]:
                raise RuntimeError("Original history and aggregate summary disagree")
            if [row["index"] for row in original["episodes"]] != list(range(240)):
                raise RuntimeError("Original episode indexes are incomplete")
    source_locations(selection["source"])
    return selection


def child(job_path):
    job = read(job_path)
    root = Path(job["fresh_root"])
    require_hashes(root, job["source_files"])
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[name] = "1"
    sys.path.insert(0, str(root / "manuscript/followup_system_2026-11-03"))
    import run_study
    if not Path(run_study.__file__).resolve().is_relative_to(root.resolve()):
        raise RuntimeError("Worker was not imported from fresh frozen copy")
    started = now()
    run_study.worker(job["task"])
    require_hashes(root, job["source_files"])
    print(json.dumps({"status": "complete", "pid": os.getpid(), "started_utc": started,
                      "completed_utc": now(), "worker_file": run_study.__file__,
                      "runtime_group": job["runtime_group"]}), flush=True)


def launch(job_path, log_path):
    with Path(log_path).open("w") as output:
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", str(job_path)],
                                cwd=Path(job_path).parent, stdout=output, stderr=subprocess.STDOUT)
    return {"job": str(job_path), "log": str(log_path), "returncode": result.returncode}


def audit_links(trace):
    identities = []
    for row in trace["episodes"]:
        audit, identity = row.get("recommendation_audit"), row.get("event_id")
        if (identity is None) != (audit is None):
            return False
        if identity is not None:
            if audit.get("event_id") != identity:
                return False
            identities.append(identity)
    return len(identities) == len(set(identities))


def compare(original_path, repeat_path):
    original, repeated = read(original_path), read(repeat_path)
    oe, re = original["episodes"], repeated["episodes"]
    fields = lambda rows, keys: [{key: row.get(key) for key in keys} for row in rows]
    checks = {
        "entire_scientific_trace_exact": normalized_sha(original) == normalized_sha(repeated),
        "numeric_fields_exact": numerics(original) == numerics(repeated),
        "decisions_allocations_ranking_exact": fields(oe, ("selected", "selected_score", "assignments", "eligible")) == fields(re, ("selected", "selected_score", "assignments", "eligible")),
        "questions_and_resolved_inputs_exact": fields(oe, ("question_ids", "questions", "resolved_raw")) == fields(re, ("question_ids", "questions", "resolved_raw")),
        "feedback_sequence_exact": fields(oe, ("feedback_status", "reported_success", "replay_unchanged", "regression_report")) == fields(re, ("feedback_status", "reported_success", "replay_unchanged", "regression_report")),
        "feedback_counts_exact": original["summary"]["metrics"]["feedback_counts"] == repeated["summary"]["metrics"]["feedback_counts"],
        "snapshot_hash_chains_exact": fields(oe, ("before_state_sha256", "state_sha256")) == fields(re, ("before_state_sha256", "state_sha256")),
        "full_recorded_final_state_exact": original["summary"]["final"] == repeated["summary"]["final"],
        "audit_uuid_link_integrity": audit_links(original) and audit_links(repeated),
    }
    return {"arm": original["summary"]["arm_name"], "family": original["summary"]["family"],
            "seed": original["summary"]["seed"], "episodes": len(oe),
            "status": "PASS" if all(checks.values()) else "FAIL", "checks": checks,
            "original_sha256": sha(original_path), "repeat_sha256": sha(repeat_path),
            "original_normalized_sha256": normalized_sha(original), "repeat_normalized_sha256": normalized_sha(repeated),
            "numeric_fields_compared": len(numerics(original)), "first_differences": differences(original, repeated)}


def run():
    selection = completed_confirmation()
    sources = source_locations(selection["source"])
    destination = STUDY / "reproduction"
    if destination.exists():
        raise RuntimeError("Refuse to overwrite an existing reproduction directory")
    destination.mkdir()
    started = now()
    with tempfile.TemporaryDirectory(prefix="macgyver-J-reproduction-") as temporary:
        root = Path(temporary)
        hashes = {}
        for relative, (source, digest) in sources.items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
            hashes[relative] = digest
        require_hashes(root, hashes)
        record = {"started_utc": started, "seed": SEED, "histories": 48, "episodes_per_history": 240,
                  "max_concurrent_processes": PROCESSES, "fresh_interpreter_per_history": True,
                  "separate_old_new_process_groups": True, "fresh_root": str(root), "copied_sources": hashes,
                  "source": selection["source"], "runner_sha256": sha(__file__),
                  "selection_sha256": sha(STUDY / "SELECTION_FREEZE.json"),
                  "confirmation_manifest_sha256": sha(STUDY / "confirmation/manifest.json"),
                  "confirmation_summary_sha256": sha(STUDY / "confirmation/summary.json"),
                  "ignored_paths_only": IGNORED_PATHS, "state_scope": STATE_SCOPE,
                  "temp_path_handling": "Runtime/source locations occur in this manifest, not scientific traces. No wildcard path normalization is applied to trace fields.",
                  "python": sys.version, "executable": sys.executable, "platform": platform.platform(),
                  "dependencies": {name: importlib.metadata.version(name) for name in ("numpy", "scipy", "torch")}}
        dump(destination / "run_manifest.json", record)
        completions = []
        for group in ("old", "new"):
            jobs = []
            for arm, settings in selection["arms"].items():
                if (arm == "old_full") != (group == "old"):
                    continue
                for family in selection["families"]:
                    stem = arm + "_" + family
                    job_path = destination / "jobs" / (stem + ".json")
                    log_path = destination / "jobs" / (stem + ".log")
                    dump(job_path, {"fresh_root": str(root), "source_files": hashes, "runtime_group": group,
                                    "task": [arm, settings, SEED, family, 240, str(destination)]})
                    jobs.append((job_path, log_path))
            with ThreadPoolExecutor(max_workers=PROCESSES) as pool:
                for future in as_completed([pool.submit(launch, *job) for job in jobs]):
                    completions.append(future.result())
                    print(json.dumps({"runtime_group": group, "finished": len(completions), "total": 48}), flush=True)
            dump(destination / "processes.json", completions)
            if any(row["returncode"] != 0 for row in completions):
                raise RuntimeError("Reproduction process failed; logs retained")
        require_hashes(root, hashes)
        if source_locations(selection["source"]) != sources:
            raise RuntimeError("Original frozen inputs changed during reproduction")
        for relative, recorded in (("SELECTION_FREEZE.json", "selection_sha256"),
                                   ("confirmation/manifest.json", "confirmation_manifest_sha256"),
                                   ("confirmation/summary.json", "confirmation_summary_sha256")):
            if sha(STUDY / relative) != record[recorded]:
                raise RuntimeError("Original confirmation metadata changed during reproduction: " + relative)
        require_hashes(STUDY / "confirmation", read(STUDY / "confirmation/summary.json")["raw_sha256"])
        comparisons = [compare(STUDY / "confirmation" / arm / f"{family}_{SEED}.json",
                               destination / arm / f"{family}_{SEED}.json")
                       for arm in selection["arms"] for family in selection["families"]]
        result = {"status": "PASS" if all(row["status"] == "PASS" for row in comparisons) else "FAIL",
                  "completed_utc": now(), "seed": SEED, "histories": len(comparisons),
                  "episodes": sum(row["episodes"] for row in comparisons), "ignored_paths_only": IGNORED_PATHS,
                  "state_scope": STATE_SCOPE, "exact_numeric_fields_compared": sum(row["numeric_fields_compared"] for row in comparisons),
                  "comparisons": comparisons}
        dump(destination / "COMPARISON.json", result)
        print(json.dumps({key: value for key, value in result.items() if key != "comparisons"}, indent=2))
        if result["status"] != "PASS":
            raise RuntimeError("Reproduction mismatch; no differing result was discarded")


def self_test():
    import copy
    source = {"episodes": [{"event_id": "a", "elapsed_seconds": 1., "selected": "plan",
                            "max_path": {"elapsed_seconds": .5, "within_budget": True},
                            "recommendation_audit": {"event_id": "a", "timestamp": "old", "base_score": .7},
                            "raw": {"timestamp": "scientific-input"}, "state_sha256": "abc"}],
              "summary": {"final": {"memory_state": {"bias": .1}}}}
    equivalent = copy.deepcopy(source)
    equivalent["episodes"][0].update(event_id="b", elapsed_seconds=9.)
    equivalent["episodes"][0]["max_path"]["elapsed_seconds"] = 8.
    equivalent["episodes"][0]["recommendation_audit"].update(event_id="b", timestamp="new")
    assert normalized_sha(source) == normalized_sha(equivalent) and not differences(source, equivalent)
    assert numerics(source) == numerics(equivalent) and audit_links(equivalent)
    for mutate in (lambda x: x["episodes"][0].update(selected="different"),
                   lambda x: x["episodes"][0]["max_path"].update(within_budget=False),
                   lambda x: x["episodes"][0]["recommendation_audit"].update(base_score=.700000000000001),
                   lambda x: x["summary"]["final"]["memory_state"].update(bias=.100000000000001),
                   lambda x: x["episodes"][0]["raw"].update(timestamp="changed-input"),
                   lambda x: x["episodes"][0].update(state_sha256="changed")):
        changed = copy.deepcopy(equivalent); mutate(changed)
        assert normalized_sha(source) != normalized_sha(changed) and differences(source, changed)
    equivalent["episodes"][0]["recommendation_audit"]["event_id"] = "wrong-parent"
    assert not audit_links(equivalent)
    print("Comparison controls PASS; no worker or simulated outcomes executed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", action="store_true")
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    child(args.worker) if args.worker else self_test() if args.self_test else run()
