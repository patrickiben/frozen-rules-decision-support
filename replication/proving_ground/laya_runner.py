"""Typed Laya questions for the three proving-ground tasks; no text generation."""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
CACHE = Path.home() / ".cache" / "macgyver-bot"
os.environ.setdefault("HF_HOME", str(CACHE / "hf"))

from proving_ground import data as D  # noqa: E402

BASE = json.loads((CACHE / "data_manifest.json").read_text())["laya_path"] if (CACHE / "data_manifest.json").exists() else None
FINETUNED = CACHE / "laya_finetuned"

Q_SOLVABLE = {"solvable": {"type": "noul", "instructions": "Can this problem be solved using only the tools and materials listed in it?"}}
Q_WORKABLE = {"workable": {"type": "noul", "instructions": "Would a careful human judge rate the proposed solution as correct and workable, using only the items listed in the problem?"}}


def q_piqa(row):
    return {"physical": {"type": "choice", "instructions": "Which solution physically achieves the goal?",
                         "criteria": {"first": row["sol1"], "second": row["sol2"]}}}


def load(path=None, device="mps"):
    import laya
    return laya.load(str(path or BASE), device=device)


def score_noul(agent, states, questions, key, batch_size=32):
    order = sorted(range(len(states)), key=lambda i: len(states[i]))
    out = [0.0] * len(states)
    for start in range(0, len(order), batch_size):
        chunk = order[start:start + batch_size]
        results = agent.predict_batch([states[i] for i in chunk], questions, batch_size=batch_size)
        for index, result in zip(chunk, results):
            out[index] = result["answers"][key]["noul"]
    return out


def score_piqa(agent, rows):
    """P(second solution) per row; options differ per row, so one pass each."""
    out = []
    for row in rows:
        answer = agent.system_one(row["goal"], q_piqa(row))["answers"]["physical"]
        out.append(answer["probabilities"]["second"])
    return out


def task_scores(agent, task, split):
    if task == "solvability":
        rows = D.solvability_rows(split)
        return rows, score_noul(agent, [r["problem"] for r in rows], Q_SOLVABLE, "solvable")
    if task == "grading":
        rows = D.grading_rows(split)
        return rows, score_noul(agent, [D.grading_text(r["problem"], r["solution"]) for r in rows], Q_WORKABLE, "workable", batch_size=16)
    rows = D.piqa_rows(split)
    return rows, score_piqa(agent, rows)


def write_training_jsonl(path, piqa_limit):
    rows = []
    for row in D.solvability_rows("train"):
        rows.append({"state": row["problem"], "questions": Q_SOLVABLE, "expected": {"solvable": bool(row["label"])}})
    for row in D.grading_rows("train"):
        rows.append({"state": D.grading_text(row["problem"], row["solution"]), "questions": Q_WORKABLE, "expected": {"workable": bool(row["workable"])}})
    for row in D.piqa_rows("train", limit=piqa_limit):
        rows.append({"state": row["goal"], "questions": q_piqa(row), "expected": {"physical": "second" if row["label"] else "first"}})
    Path(path).write_text("\n".join(json.dumps(r) for r in rows))
    return len(rows)


if __name__ == "__main__":
    agent = load()
    rows = D.solvability_rows("dev")[:32]
    t = time.time()
    print(score_noul(agent, [r["problem"] for r in rows], Q_SOLVABLE, "solvable")[:5], (time.time() - t) / 32, "s/row noul")
    rows = D.piqa_rows("dev")[:8]
    t = time.time()
    print(score_piqa(agent, rows), (time.time() - t) / 8, "s/row piqa")
