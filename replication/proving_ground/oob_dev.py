"""Out-of-the-box Laya on dev, no training."""
from proving_ground import laya_runner as L, ledger as G, metrics as M

agent = L.load()
for task in ("solvability", "grading", "piqa"):
    rows, p = L.task_scores(agent, task, "dev")
    G.save_scores("laya_oob", task, "dev", [r["id"] for r in rows], p)
    y = [r["workable"] if task == "grading" else r["label"] for r in rows]
    print(task, "acc", round(M.accuracy(p, y), 4), "brier", round(M.brier(p, y), 4), "ece", round(M.ece(p, y), 4), "mean_p", sum(p) / len(p), flush=True)
