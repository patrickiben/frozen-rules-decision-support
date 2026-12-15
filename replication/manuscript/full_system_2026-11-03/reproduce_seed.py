"""Repeat one frozen confirmation seed from a fresh git export.

Run only after confirmation/summary.json is complete. Each history invokes the
unchanged frozen worker in a new Python interpreter; at most eight run at once.
This script neither edits the frozen analysis nor regenerates the fixture.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile
import time

STUDY = Path(__file__).resolve().parent
MANUSCRIPT = STUDY.parent
REPOSITORY = MANUSCRIPT.parent
ANALYSIS = MANUSCRIPT / "analysis"
REVISION = "d9362b7"
SEED = 200000
PROCESSES = 8
IGNORED_KEYS = frozenset(("event_id", "elapsed_seconds"))
STATE_SCOPE = (
    "Exact equality of all recorded state: adaptive scalars, elastic biases/history, "
    "module/CMS/audit counts and the recorded before/after snapshot hashes. "
    "The frozen worker did not serialize raw memory weights or full M3/CMS buffers; "
    "this check cannot establish equality of those unrecorded internals."
)


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def read_json(path):
    return json.loads(Path(path).read_text())


def normalized(value):
    if isinstance(value, dict):
        return {k: normalized(v) for k, v in value.items() if k not in IGNORED_KEYS}
    if isinstance(value, list):
        return [normalized(v) for v in value]
    return value


def normalized_sha(value):
    return hashlib.sha256(json.dumps(normalized(value), sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def numeric_fields(value, prefix="$"):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key not in IGNORED_KEYS:
                result.update(numeric_fields(item, prefix + "." + key))
        return result
    if isinstance(value, list):
        result = {}
        for index, item in enumerate(value):
            result.update(numeric_fields(item, prefix + "[" + str(index) + "]"))
        return result
    return {prefix: value} if type(value) in (int, float) else {}


def differences(a, b, prefix="$", limit=20):
    """First exact differences after removing only the two declared fields."""
    a, b = normalized(a), normalized(b)
    result = []
    def walk(left, right, path):
        if len(result) >= limit:
            return
        if type(left) is not type(right):
            result.append({"path": path, "original": left, "repeat": right})
        elif isinstance(left, dict):
            for key in sorted(set(left) | set(right)):
                if key not in left or key not in right:
                    result.append({"path": path + "." + key, "missing": "original" if key not in left else "repeat"})
                else:
                    walk(left[key], right[key], path + "." + key)
                if len(result) >= limit:
                    return
        elif isinstance(left, list):
            if len(left) != len(right):
                result.append({"path": path, "original_length": len(left), "repeat_length": len(right)})
            for index, (x, y) in enumerate(zip(left, right)):
                walk(x, y, path + "[" + str(index) + "]")
                if len(result) >= limit:
                    return
        elif left != right:
            result.append({"path": path, "original": left, "repeat": right})
    walk(a, b, prefix)
    return result


def require_hashes(base, expected, label):
    actual = {}
    for relative, expected_hash in expected.items():
        path = (base / relative).resolve()
        if not path.is_relative_to(base.resolve()) or not path.is_file():
            raise RuntimeError(label + " missing or outside expected directory: " + relative)
        actual[relative] = sha(path)
        if actual[relative] != expected_hash:
            raise RuntimeError(label + " bytes changed: " + relative)
    return actual


def verify_inputs(manifest):
    source = manifest["source"]
    analysis = require_hashes(MANUSCRIPT, source["analysis"], "Frozen analysis/protocol")
    fixture = STUDY / "fixture"
    observed_names = {p.name for p in fixture.glob("*.json")}
    if observed_names != set(source["fixture_files"]):
        raise RuntimeError("Fixture file inventory changed")
    fixture_hashes = require_hashes(fixture, source["fixture_files"], "Original fixture")
    checkpoint = Path.home() / ".cache/macgyver-bot/hope/hope_adam.pt"
    if sha(checkpoint) != source["checkpoint_sha256"]:
        raise RuntimeError("Frozen checkpoint bytes changed")
    if sys.version != source["python"]:
        raise RuntimeError("Use the confirmation Python interpreter; version differs")
    return {"analysis": analysis, "fixture_files": fixture_hashes,
            "checkpoint_sha256": sha(checkpoint)}


def verify_runtime(runtime, manifest):
    expected = manifest["source"]["runtime_files"]
    observed = {
        str(p.relative_to(runtime)): sha(p)
        for directory in ("macgyver", "config", "knowledge")
        for p in sorted((runtime / directory).rglob("*"))
        if p.is_file() and "__pycache__" not in str(p)
    }
    if observed != expected:
        raise RuntimeError("Fresh git archive does not match the frozen runtime bytes")
    digest = hashlib.sha256(json.dumps(observed, sort_keys=True).encode()).hexdigest()
    if digest != manifest["source"]["runtime_digest"]:
        raise RuntimeError("Fresh runtime digest differs")
    return digest


def require_completed_confirmation():
    manifest = read_json(STUDY / "confirmation/run_manifest.json")
    selection = read_json(STUDY / "SELECTION_FREEZE.json")
    summary_path = STUDY / "confirmation/summary.json"
    if not summary_path.is_file():
        raise RuntimeError("Confirmation summary is not complete; do not start reproduction")
    summary = read_json(summary_path)
    if selection["arms"] != manifest["arms"] or selection["source"] != manifest["source"]:
        raise RuntimeError("Selection freeze and confirmation manifest disagree")
    expected = {(name, seed, family) for name in manifest["arms"]
                for seed in manifest["seeds"] for family in manifest["families"]}
    rows = summary["rows"]
    observed = [(r["arm_name"], r["seed"], r["family"]) for r in rows]
    if len(observed) != len(expected) or set(observed) != expected:
        raise RuntimeError("Confirmation rectangle is incomplete or duplicated")
    if any(r["episodes"] != manifest["episodes"] for r in rows):
        raise RuntimeError("Confirmation history length is inconsistent")
    if SEED not in manifest["seeds"] or len(manifest["arms"]) != 7 or len(manifest["families"]) != 4:
        raise RuntimeError("Expected seven arms and four families for seed 200000")
    for name in manifest["arms"]:
        for family in manifest["families"]:
            path = STUDY / "confirmation" / name / (family + "_" + str(SEED) + ".json")
            if not path.is_file():
                raise RuntimeError("Original comparison trace is missing: " + str(path))
    return manifest


def child(job_path):
    """A fresh interpreter loads the unchanged worker only after job verification."""
    job = read_json(job_path)
    source = job["analysis_hashes"]
    require_hashes(MANUSCRIPT, source, "Frozen child analysis/protocol")
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[name] = "1"
    sys.path.insert(0, str(ANALYSIS))
    module = importlib.import_module("exp_i_system")
    started = now()
    module.worker(job["task"])
    print(json.dumps({"status": "complete", "pid": os.getpid(), "started_utc": started,
                      "completed_utc": now(), "worker_file": module.__file__}), flush=True)


def launch(job_path, log_path):
    with Path(log_path).open("w") as log:
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", str(job_path)],
                                cwd=REPOSITORY, stdout=log, stderr=subprocess.STDOUT)
    return {"job": str(job_path), "log": str(log_path), "returncode": result.returncode}


def compare_history(original_path, repeat_path):
    original, repeated = read_json(original_path), read_json(repeat_path)
    oe, re = original["episodes"], repeated["episodes"]
    select = lambda rows, keys: [{k: row.get(k) for k in keys} for row in rows]
    checks = {
        "entire_normalized_trace_exact": normalized(original) == normalized(repeated),
        "numerical_fields_exact": numeric_fields(original) == numeric_fields(repeated),
        "decisions_and_allocations_exact": select(oe, ("selected", "selected_score", "assignments", "eligible", "output_type")) ==
                                          select(re, ("selected", "selected_score", "assignments", "eligible", "output_type")),
        "questions_and_resolved_inputs_exact": select(oe, ("question_ids", "questions", "resolved_raw")) ==
                                              select(re, ("question_ids", "questions", "resolved_raw")),
        "feedback_sequence_exact": select(oe, ("feedback_status", "reported_success", "replay_unchanged", "regression_report")) ==
                                   select(re, ("feedback_status", "reported_success", "replay_unchanged", "regression_report")),
        "feedback_counts_exact": original["summary"]["metrics"]["feedback_counts"] ==
                                 repeated["summary"]["metrics"]["feedback_counts"],
        "recorded_snapshot_hash_chain_exact": select(oe, ("before_state_sha256", "after_state_sha256")) ==
                                              select(re, ("before_state_sha256", "after_state_sha256")),
        "final_recorded_snapshot_exact": original["summary"]["final"] == repeated["summary"]["final"],
    }
    return {
        "arm": original["summary"]["arm_name"], "family": original["summary"]["family"],
        "seed": original["summary"]["seed"], "episodes": len(oe),
        "status": "PASS" if all(checks.values()) else "FAIL", "checks": checks,
        "original_sha256": sha(original_path), "repeat_sha256": sha(repeat_path),
        "original_normalized_sha256": normalized_sha(original),
        "repeat_normalized_sha256": normalized_sha(repeated),
        "numeric_fields_compared": len(numeric_fields(original)),
        "first_differences": differences(original, repeated),
    }


def run():
    manifest = require_completed_confirmation()
    verified = verify_inputs(manifest)
    destination = STUDY / "reproduction"
    if destination.exists():
        raise RuntimeError("Refuse to overwrite an existing reproduction directory")
    destination.mkdir()
    started = now()
    commit = subprocess.check_output(["git", "rev-parse", REVISION + "^{commit}"], cwd=REPOSITORY, text=True).strip()
    with tempfile.TemporaryDirectory(prefix="macgyver-reproduction-") as temporary:
        runtime, archive = Path(temporary) / "runtime", Path(temporary) / "runtime.tar"
        runtime.mkdir()
        with archive.open("wb") as output:
            subprocess.run(["git", "archive", "--format=tar", commit, "macgyver", "config", "knowledge"],
                           cwd=REPOSITORY, stdout=output, check=True)
        with tarfile.open(archive) as source:
            source.extractall(runtime, filter="data")
        digest = verify_runtime(runtime, manifest)
        record = {
            "started_utc": started, "seed": SEED, "histories": 28,
            "episodes_per_history": manifest["episodes"], "max_concurrent_processes": PROCESSES,
            "fresh_interpreter_per_history": True, "git_commit": commit,
            "archive_sha256": sha(archive), "runtime_digest": digest,
            "fresh_runtime_path": str(runtime), "original_fixture": str(STUDY / "fixture"),
            "verified_inputs": verified, "runner_sha256": sha(__file__),
            "original_confirmation_manifest_sha256": sha(STUDY / "confirmation/run_manifest.json"),
            "original_confirmation_summary_sha256": sha(STUDY / "confirmation/summary.json"),
            "ignored_fields_only": sorted(IGNORED_KEYS), "state_comparison_scope": STATE_SCOPE,
            "python": sys.version, "platform": platform.platform(),
            "dependencies": {name: importlib.metadata.version(name) for name in ("numpy", "scipy", "torch")},
        }
        write_json(destination / "run_manifest.json", record)
        jobs = []
        for name, settings in manifest["arms"].items():
            for family in manifest["families"]:
                stem = name + "_" + family
                task = [name, settings, SEED, family, manifest["episodes"], str(runtime),
                        str(STUDY / "fixture"), str(destination)]
                job_path = destination / "jobs" / (stem + ".json")
                log_path = destination / "jobs" / (stem + ".log")
                write_json(job_path, {"task": task, "analysis_hashes": manifest["source"]["analysis"]})
                jobs.append((job_path, log_path))
        completions = []
        with ThreadPoolExecutor(max_workers=PROCESSES) as pool:
            futures = [pool.submit(launch, *job) for job in jobs]
            for future in as_completed(futures):
                completions.append(future.result())
                print(json.dumps({"finished_histories": len(completions), "total": len(jobs)}), flush=True)
        write_json(destination / "processes.json", completions)
        if any(row["returncode"] != 0 for row in completions):
            raise RuntimeError("At least one repeat worker failed; see reproduction/jobs logs")
        verify_runtime(runtime, manifest)
        if verify_inputs(manifest) != verified:
            raise RuntimeError("Frozen inputs changed while reproducing")
        comparisons = []
        for name in manifest["arms"]:
            for family in manifest["families"]:
                leaf = Path(name) / (family + "_" + str(SEED) + ".json")
                comparisons.append(compare_history(STUDY / "confirmation" / leaf, destination / leaf))
        result = {
            "status": "PASS" if all(r["status"] == "PASS" for r in comparisons) else "FAIL",
            "completed_utc": now(), "seed": SEED, "histories": len(comparisons),
            "episodes": sum(r["episodes"] for r in comparisons),
            "ignored_fields_only": sorted(IGNORED_KEYS), "state_comparison_scope": STATE_SCOPE,
            "exact_numeric_fields_compared": sum(r["numeric_fields_compared"] for r in comparisons),
            "comparisons": comparisons,
        }
        write_json(destination / "COMPARISON.json", result)
        print(json.dumps({k: v for k, v in result.items() if k != "comparisons"}, indent=2))
        if result["status"] != "PASS":
            raise RuntimeError("Reproduction mismatch; no mismatch has been discarded")


def self_test():
    a = {"episodes": [{"event_id": "old", "elapsed_seconds": 1., "selected": "a", "value": .1}]}
    b = {"episodes": [{"event_id": "new", "elapsed_seconds": 9., "selected": "a", "value": .1}]}
    assert normalized(a) == normalized(b) and not differences(a, b)
    b["episodes"][0]["value"] = .100000000000001
    assert normalized(a) != normalized(b) and differences(a, b)
    assert numeric_fields(a) != numeric_fields(b)
    b["episodes"][0]["value"] = .1
    b["episodes"][0]["selected"] = "b"
    assert normalized(a) != normalized(b) and differences(a, b)
    print("Comparison self-test PASS; no worker or outcome experiment executed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", action="store_true")
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        child(args.worker)
    elif args.self_test:
        self_test()
    else:
        run()
