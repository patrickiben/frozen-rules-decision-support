"""Part 1: evaluate frozen configurations on held-out once, log, and write the scoreboard.

`dev` scores a fine-tuned checkpoint on dev for choosing the configuration.
`heldout` scores every frozen method once and refuses a repeat through the ledger.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

from proving_ground import baselines as B, data as D, ledger as G, laya_runner as L, metrics as M

TASKS = ("solvability", "grading", "piqa")
ROOT = Path(__file__).resolve().parent
FROZEN = ROOT / "frozen_part1.json"
RESULTS = ROOT / "part1_results.json"


def _y(task, rows):
    return np.array([r["workable"] if task == "grading" else r["label"] for r in rows], float)


def score_dev(name):
    agent = L.load(L.CACHE / f"laya_finetuned_{name}")
    out = {}
    for task in TASKS:
        rows, p = L.task_scores(agent, task, "dev")
        G.save_scores(f"laya_ft_{name}", task, "dev", [r["id"] for r in rows], p)
        y = _y(task, rows)
        out[task] = {"acc": M.accuracy(p, y), "brier": M.brier(p, y), "ece": M.ece(p, y)}
        if task == "grading":
            bench = [(r, s) for r, s in zip(rows, p) if r["source"] == "bench"]
            out[task]["ndcg3"] = float(np.mean(list(M.ndcg_per_problem([b[0] for b in bench], [b[1] for b in bench]).values())))
        G.log_run(f"laya_ft_{name}", task, "dev", {"checkpoint": name}, out[task])
    return out


def _calibrated(method, task, ids, raw, config):
    dev = G.load_scores(method, task, "dev")
    rows = B._rows(task, "dev")
    params = M.platt_fit([dev[r["id"]] for r in rows], _y(task, rows))
    return M.platt_apply(params, raw)


def evaluate_method(method, task, rows, p_raw, config, groups):
    y = _y(task, rows)
    p_cal = _calibrated(method, task, [r["id"] for r in rows], p_raw, config) if method not in ("majority", "random") else np.asarray(p_raw)
    correct = ((p_cal >= 0.5) == y.astype(bool)).astype(float)
    mean, low, high = M.boot_ci(correct, groups)
    metrics = {"n": len(rows), "n_groups": len(set(groups)), "coverage": 1.0, "accuracy": mean, "accuracy_ci": [low, high],
               "brier": M.brier(p_cal, y), "ece": M.ece(p_cal, y), "accuracy_raw": M.accuracy(p_raw, y),
               "brier_raw": M.brier(p_raw, y), "ece_raw": M.ece(p_raw, y)}
    return metrics, correct, p_cal


def heldout(checkpoint):
    frozen = json.loads(FROZEN.read_text())
    results = {"frozen": frozen, "tasks": {}}
    agents = {"laya_oob": L.load(), f"laya_ft": L.load(L.CACHE / f"laya_finetuned_{checkpoint}")}
    rng = np.random.default_rng(D.SEED)
    for task in TASKS:
        rows = B._rows(task, "heldout")
        ids = [r["id"] for r in rows]
        groups = [r["group"] for r in rows]
        y_train = np.array(B._labels(task, B._rows(task, "train")), float)
        base_rate = float(y_train.mean())
        scores = {"majority": np.full(len(rows), base_rate), "random": rng.random(len(rows))}
        c, model, enc = B.fit_lexical(task)
        scores["lexical"] = model.predict_proba(enc(rows))[:, 1]
        for key, agent in agents.items():
            _, p = L.task_scores(agent, task, "heldout")
            scores[key] = np.asarray(p, float)
        per, correct = {}, {}
        for method, p in scores.items():
            name = {"laya_ft": f"laya_ft_{checkpoint}"}.get(method, method)
            config = {"frozen": frozen, "method": name}
            metrics, ok, cal = evaluate_method(name, task, rows, p, config, groups)
            if task == "grading":
                bench = [(r, s) for r, s in zip(rows, cal) if r["source"] == "bench"]
                per_problem = M.ndcg_per_problem([b[0] for b in bench], [b[1] + (1e-9 * i if method == "majority" else 0) for i, b in enumerate(bench)])
                metrics["ndcg3"] = float(np.mean(list(per_problem.values())))
                pids = sorted(per_problem)
                mean, low, high = M.boot_ci([per_problem[k] for k in pids], pids)
                metrics["ndcg3_ci"] = [low, high]
                metrics.setdefault("_ndcg", {pid: per_problem[pid] for pid in pids})
            G.save_scores(name, task, "heldout", ids, p)
            per[method] = metrics
            correct[method] = ok
            G.log_run(name, task, "heldout", config, {k: v for k, v in metrics.items() if not k.startswith("_")})
        comparisons = {}
        for other in ("majority", "lexical", "laya_oob", "random"):
            comparisons[f"laya_ft-{other}"] = M.paired_boot(correct["laya_ft"], correct[other], groups)
        comparisons["laya_oob-majority"] = M.paired_boot(correct["laya_oob"], correct["majority"], groups)
        if task == "grading":
            ft, lex = per["laya_ft"]["_ndcg"], per["lexical"]["_ndcg"]
            pids = sorted(ft)
            comparisons["ndcg3:laya_ft-lexical"] = M.paired_boot([ft[k] for k in pids], [lex[k] for k in pids], pids)
            comparisons["ndcg3:laya_ft-majority(order as given)"] = M.paired_boot([ft[k] for k in pids], [per["majority"]["_ndcg"][k] for k in pids], pids)
        for row in per.values():
            row.pop("_ndcg", None)
        results["tasks"][task] = {"methods": per, "comparisons": comparisons, "base_rate_train": base_rate}
    names, ps = [], []
    for task, block in results["tasks"].items():
        for key, value in block["comparisons"].items():
            names.append((task, key))
            ps.append(value["p"])
    for (task, key), adjusted in zip(names, M.holm(ps)):
        results["tasks"][task]["comparisons"][key]["p_holm"] = adjusted
    results["comparison_count"] = len(ps)
    results["core"] = {"dev": B.core_coverage("dev"), "heldout": B.core_coverage("heldout")}
    RESULTS.write_text(json.dumps(results, indent=1, sort_keys=True))
    return results


if __name__ == "__main__":
    if sys.argv[1] == "dev":
        print(json.dumps(score_dev(sys.argv[2]), indent=1))
    else:
        print(json.dumps(heldout(sys.argv[2])["tasks"], indent=1)[:3000])
