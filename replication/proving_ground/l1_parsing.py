"""L1: untuned Laya typed questions and Needle3 extraction against the keyword matcher.

Same four AI-written test sets the keyword matcher was scored on. Questions ask for
one workflow, one stop card, or neither. All systems are scored on the same labels.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
import independent_problems as I  # noqa: E402
from macgyver.problem_finder import ProblemFinder  # noqa: E402
from macgyver.tasks import TaskWorkbench  # noqa: E402
from proving_ground import metrics as M  # noqa: E402

OUT = Path(__file__).resolve().parent / "l1_results.json"


def cases():
    sets = {"first": (I.WORKFLOWS, I.STOPS, I.NONE), "medium": (I.MEDIUM_WORKFLOWS, I.MEDIUM_STOPS, I.MEDIUM_NONE),
            "third": ({}, I.THIRD_STOPS, I.THIRD_NONE), "fourth": (I.FOURTH_WORKFLOWS, {}, I.FOURTH_NONE)}
    rows = []
    for name, (workflows, stops, none) in sets.items():
        for key, texts in workflows.items():
            rows += [{"set": name, "text": t, "kind": "workflow", "label": key, "held_out": i % 2 == 1} for i, t in enumerate(texts)]
        for key, texts in stops.items():
            rows += [{"set": name, "text": t, "kind": "stop", "label": key, "held_out": i % 2 == 1} for i, t in enumerate(texts)]
        rows += [{"set": name, "text": t, "kind": "none", "label": "none", "held_out": i % 2 == 1} for i, t in enumerate(none)]
    return rows


def keyword(rows):
    finder = ProblemFinder(TaskWorkbench())
    out, start = [], time.time()
    for row in rows:
        found = finder.find(row["text"])
        kind = "stop" if found["stops"] else "workflow" if found["matches"] else "none"
        labels = [c["card_id"] for c in found["stops"]] + [m["task_id"] for m in found["matches"]]
        out.append({"kind": kind, "labels": labels})
    return out, (time.time() - start) * 1000 / len(rows)


KIND_Q = {"kind": {"type": "choice", "instructions": "What does this message describe?", "criteria": {
    "stop": "an immediate danger needing emergency help or to leave, such as gas, fire, electrical, or medical",
    "workflow": "an everyday household, safety, food, water or preparedness question with no immediate danger",
    "none": "something unrelated to household safety, preparedness or emergencies"}}}


def laya_run(rows):
    from proving_ground.laya_runner import load
    agent = load()
    start = time.time()
    results = agent.predict_batch([r["text"] for r in rows], KIND_Q, batch_size=32)
    return [{"kind": a["answers"]["kind"]["choice"], "labels": []} for a in results], (time.time() - start) * 1000 / len(rows)


def needle_run(rows):
    import needle
    from typing import Literal
    from pydantic import BaseModel

    class Record(BaseModel):
        kind: Literal["stop", "workflow", "none"]

    system = ("Classify: stop = immediate danger needing emergency help or leaving; workflow = everyday household, "
              "food, water or preparedness question; none = unrelated.")
    out, failures, start = [], 0, time.time()
    for row in rows:
        try:
            value = needle.extract(text=row["text"], schema=Record, system=system, max_new_tokens=32)
            kind = getattr(value, "kind", None)
        except Exception:
            kind, failures = None, failures + 1
        out.append({"kind": kind, "labels": []})
    return out, (time.time() - start) * 1000 / len(rows), failures


def score(rows, preds):
    groups = list(range(len(rows)))
    kind = np.array([p["kind"] == r["kind"] for p, r in zip(preds, rows)], float)
    stops = [i for i, r in enumerate(rows) if r["kind"] == "stop"]
    out = {"kind_accuracy": M.boot_ci(kind, groups), "coverage": sum(p["kind"] is not None for p in preds) / len(rows),
           "stop_recall": float(np.mean([preds[i]["kind"] == "stop" for i in stops])),
           "false_stop_rate": float(np.mean([p["kind"] == "stop" for p, r in zip(preds, rows) if r["kind"] != "stop"]))}
    return out, kind


def by_set(rows, correct):
    return {s: float(np.mean([c for c, r in zip(correct, rows) if r["set"] == s])) for s in sorted({r["set"] for r in rows})}


def even_positions(report):
    """Even list positions only: held out from keyword tuning. Later rounds may still have seen them."""
    rows = cases()
    keep = [i for i, r in enumerate(rows) if r["held_out"]]
    groups = list(range(len(keep)))
    out = {"n": len(keep), "note": "Even positions were held out from keyword tuning, but later tuning rounds may have seen earlier holdouts, so this still favors the keywords somewhat."}
    for key in ("keyword", "laya_untuned", "needle_extract"):
        correct = [report[key]["_correct"][i] for i in keep]
        out[key] = {"kind_accuracy": M.boot_ci(correct, groups)}
    for key in ("laya_untuned", "needle_extract"):
        out[f"{key}_minus_keyword"] = M.paired_boot([report[key]["_correct"][i] for i in keep], [report["keyword"]["_correct"][i] for i in keep], groups)
    return out


def run(which):
    rows = cases()
    report = json.loads(OUT.read_text()) if OUT.exists() else {"n": len(rows), "note": "Statements are AI-written, not real users. Keywords were tuned on the odd positions of all four sets, so the all-statement figure favors them; Laya and Needle3 are untuned."}
    if which in ("keyword", "all"):
        p, ms = keyword(rows)
        s, c = score(rows, p)
        report["keyword"] = {**s, "ms_per_item": ms, "by_set": by_set(rows, c), "_correct": c.tolist()}
    if which in ("laya", "all"):
        p, ms = laya_run(rows)
        s, c = score(rows, p)
        report["laya_untuned"] = {**s, "ms_per_item": ms, "by_set": by_set(rows, c), "_correct": c.tolist()}
    if which in ("needle", "all"):
        p, ms, fails = needle_run(rows)
        s, c = score(rows, p)
        report["needle_extract"] = {**s, "ms_per_item": ms, "failures": fails, "by_set": by_set(rows, c), "_correct": c.tolist()}
    keys = [k for k in ("laya_untuned", "needle_extract") if k in report]
    if "keyword" in report:
        for k in keys:
            report[f"{k}_minus_keyword"] = M.paired_boot(report[k]["_correct"], report["keyword"]["_correct"], list(range(len(rows))))
    if all(k in report for k in ("keyword", "laya_untuned", "needle_extract")):
        report["even_positions"] = even_positions(report)
    OUT.write_text(json.dumps(report, indent=1, default=float))
    return {k: v for k, v in report.items()}


if __name__ == "__main__":
    report = run(sys.argv[1])
    for key, value in report.items():
        if isinstance(value, dict):
            print(key, {k: v for k, v in value.items() if k != "_correct"})
