"""Majority, random, TF-IDF logistic regression and the current Core, frozen on dev."""
import json
import numpy as np

from proving_ground import data as D, ledger as G, metrics as M

C_GRID = (0.1, 0.3, 1.0, 3.0, 10.0)


def _texts(task, rows):
    if task == "solvability":
        return [r["problem"] for r in rows]
    if task == "grading":
        return [D.grading_text(r["problem"], r["solution"]) for r in rows]
    return [f"{r['goal']} [FIRST] {r['sol1']} [SECOND] {r['sol2']}" for r in rows]


def _labels(task, rows):
    return [r["workable"] if task == "grading" else r["label"] for r in rows]


def _rows(task, split):
    if task == "solvability":
        return D.solvability_rows(split)
    if task == "grading":
        return D.grading_rows(split)
    return D.piqa_rows(split)


def fit_lexical(task):
    """PIQA gets a paired encoding: the difference of the two options' TF-IDF vectors."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    train, dev = _rows(task, "train"), _rows(task, "dev")
    y_train, y_dev = np.array(_labels(task, train)), np.array(_labels(task, dev))
    if task == "piqa":
        vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True).fit(
            [r["goal"] + " " + r["sol1"] for r in train] + [r["goal"] + " " + r["sol2"] for r in train])
        def enc(rows):
            return vec.transform([r["goal"] + " " + r["sol2"] for r in rows]) - vec.transform([r["goal"] + " " + r["sol1"] for r in rows])
    else:
        vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, max_features=200000).fit(_texts(task, train))
        def enc(rows):
            return vec.transform(_texts(task, rows))
    Xt, Xd = enc(train), enc(dev)
    best = None
    for c in C_GRID:
        model = LogisticRegression(C=c, max_iter=2000).fit(Xt, y_train)
        score = M.brier(model.predict_proba(Xd)[:, 1], y_dev)
        if best is None or score < best[0]:
            best = (score, c, model)
    return best[1], best[2], enc


def run_dev_and_freeze():
    frozen = {}
    for task in ("solvability", "grading", "piqa"):
        c, model, enc = fit_lexical(task)
        dev = _rows(task, "dev")
        p = model.predict_proba(enc(dev))[:, 1]
        G.save_scores("lexical", task, "dev", [r["id"] for r in dev], p)
        frozen[task] = {"C": c}
        print(task, "lexical C", c, "dev acc", round(M.accuracy(p, _labels(task, dev)), 4), "brier", round(M.brier(p, _labels(task, dev)), 4), flush=True)
    return frozen


def core_coverage(split):
    """How often the current Core returns a real plan for a MacGyver problem. It withholds templates, so expect none."""
    from macgyver.pipeline import MacGyverPipeline
    pipeline = MacGyverPipeline()
    rows = D.solvability_rows(split)
    planned = stopped = 0
    for row in rows:
        out = pipeline.run_core_only({"problem_text": row["problem"]}, _log_feedback=False)
        plan = (out.get("decision") or {}).get("recommended_plan") or {}
        if out.get("type") == "blocked":
            stopped += 1
        elif plan and plan.get("option_id") != "stop_and_monitor":
            planned += 1
    return {"rows": len(rows), "plans_offered": planned, "hazard_stops": stopped, "coverage": planned / len(rows)}


if __name__ == "__main__":
    print(json.dumps(run_dev_and_freeze()))
    print(core_coverage("dev"))
