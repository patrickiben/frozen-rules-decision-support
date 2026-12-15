"""Part 3: fit each solver on train, calibrate and combine on dev, score held-out once.

`fit` writes knowledge/solver_params.json. `dev` reports dev-only results for tuning.
`heldout` runs the frozen configuration once, with ablation, teeth checks, the exact
matcher comparison, XGBoost as a challenger and retrieval against TF-IDF.
"""
import json
import random
import sys
import time
from pathlib import Path

import numpy as np

from macgyver.solvers import consilience as C, hope, logistic, rlcp_style as R, text as T, transport as O
from macgyver.solvers import retrieval as N
from proving_ground import data as D, ledger as G, metrics as M

ROOT = Path(__file__).resolve().parents[1]
PARAMS = ROOT / "knowledge" / "solver_params.json"
RESULTS = Path(__file__).resolve().parent / "part3_results.json"
CACHE = Path.home() / ".cache" / "macgyver-bot"
FEATURES = CACHE / "part3_features"
CHECKPOINT_FILE = Path(__file__).resolve().parent / "frozen_part1.json"
SOLVERS = ("hope", "ot", "rlcp", "laya", "retrieval")


def fit_linear(rows):
    """rows: list of (feature dict, y). Returns stored-weight params."""
    from sklearn.linear_model import LogisticRegression
    names = sorted(rows[0][0])
    X = np.array([[f[n] for n in names] for f, _ in rows], float)
    y = np.array([label for _, label in rows])
    mean, std = X.mean(0), X.std(0) + 1e-9
    model = LogisticRegression(C=1.0, max_iter=2000).fit((X - mean) / std, y)
    return {"names": names, "mean": mean.round(6).tolist(), "std": std.round(6).tolist(),
            "coef": model.coef_[0].round(5).tolist(), "intercept": round(float(model.intercept_[0]), 5)}


def fit_reader(rows):
    from scipy.sparse import csr_matrix
    from sklearn.linear_model import LogisticRegression
    data, ri, ci = [], [], []
    for index, row in enumerate(rows):
        for k, v in R.hashed(T.words(row["problem"]) + ["sep"] + T.words(row["solution"])).items():
            ri.append(index); ci.append(k); data.append(v)
    X = csr_matrix((data, (ri, ci)), shape=(len(rows), R.DIMENSION))
    model = LogisticRegression(C=1.0, max_iter=1500).fit(X, [r["workable"] for r in rows])
    return {"intercept": round(float(model.intercept_[0]), 4),
            "weights": {str(i): round(float(w), 4) for i, w in enumerate(model.coef_[0]) if abs(w) >= 0.002}}


def _featurize(rows, reader):
    out = []
    cache = {}
    for row in rows:
        parsed = cache.setdefault(row["problem_id"], T.parse_problem(row["problem"]))
        p, s = row["problem"], row["solution"]
        ot, ex = O.entropic(p, s, parsed), O.exact(p, s, parsed)
        out.append({"id": row["id"], "workable": row["workable"], "hope": hope.features(p, s, parsed),
                    "ot": O.features(ot, p, s, parsed) if ot else None, "exact": O.features(ex, p, s, parsed) if ex else None,
                    "rlcp": R.features(p, s, reader, parsed), "abstain_hope": not (T.plan_steps(s) and len(T.words(s)) >= 3)})
    return out


def _retrieval_index(train_rows):
    import hnswlib
    import needle
    agent = needle.Needle()
    start = time.time()
    vectors = []
    for row in train_rows:
        v = np.asarray(agent.embed(N.case_text(row["problem"], row["solution"])), float)
        vectors.append(v / (np.linalg.norm(v) or 1.0))
    V = np.vstack(vectors)
    N.INDEX_DIR.mkdir(parents=True, exist_ok=True)
    index = hnswlib.Index(space="ip", dim=V.shape[1])
    index.init_index(max_elements=len(V), ef_construction=200, M=32, random_seed=20261101)
    index.add_items(V, list(range(len(V))))
    index.save_index(str(N.INDEX_DIR / "cases.bin"))
    (N.INDEX_DIR / "cases.json").write_text(json.dumps({"dim": int(V.shape[1]), "ids": [r["id"] for r in train_rows],
        "workable": [r["workable"] for r in train_rows], "group": [r["group"] for r in train_rows]}))
    (N.INDEX_DIR / "cases_text.json").write_text(json.dumps({r["id"]: {"problem": r["problem"], "solution": r["solution"]} for r in train_rows}))
    print("indexed", len(V), "cases in", round(time.time() - start, 1), "s", flush=True)


def _retrieval_scores(rows):
    r = N.Retriever()
    out = {}
    for row in rows:
        v = r.vote(row["problem"], row["solution"], exclude_group=row["group"])
        out[row["id"]] = None if v["abstain"] else v["p"]
    return out


def scores_for(split, rows, params, checkpoint, reader, featurized=None):
    """Per-solver raw p or None per row."""
    feats = featurized or _featurize(rows, reader)
    base = {"hope": [], "ot": [], "exact": [], "rlcp": []}
    for f in feats:
        base["hope"].append(None if f["abstain_hope"] else logistic.score(params["solvers"]["hope"]["linear"], f["hope"]))
        base["ot"].append(None if f["ot"] is None else logistic.score(params["solvers"]["ot"]["linear"], f["ot"]))
        base["exact"].append(None if f["exact"] is None else logistic.score(params["solvers"]["exact"]["linear"], f["exact"]))
        base["rlcp"].append(logistic.score(params["solvers"]["rlcp"]["linear"], f["rlcp"]))
    laya = G.load_scores(f"laya_ft_{checkpoint}", "grading", split)
    base["laya"] = [laya[r["id"]] for r in rows]
    retr = _retrieval_scores(rows)
    base["retrieval"] = [retr[r["id"]] for r in rows]
    return base


def _platt(raw, y):
    keep = [i for i, p in enumerate(raw) if p is not None]
    a, b = M.platt_fit([raw[i] for i in keep], np.asarray(y)[keep])
    return {"a": round(a, 5), "b": round(b, 5)}


def _apply(cal, raw):
    return [None if p is None else logistic.calibrate(cal, p) for p in raw]


def _matrix(cal_scores, solvers, n):
    return [{s: cal_scores[s][i] for s in solvers} for i in range(n)]


def fit_consilience(cal_scores, y, solvers, groups, penalty_grid=(0.0, 0.5, 1.0), gain_grid=(0.0, 0.1, 0.25)):
    """Weights from dev skill with a redundancy discount; penalty and gain by group-held-out dev Brier."""
    y = np.asarray(y, float)
    base = float(y.mean())
    base_ll = -(y * np.log(base) + (1 - y) * np.log(1 - base)).mean()
    skill, resid = {}, {}
    for s in solvers:
        values = np.array([np.nan if p is None else p for p in cal_scores[s]], float)
        keep = ~np.isnan(values)
        p = np.clip(values[keep], 1e-4, 1 - 1e-4)
        ll = -(y[keep] * np.log(p) + (1 - y[keep]) * np.log(1 - p)).mean()
        skill[s] = max(0.0, base_ll - ll)
        resid[s] = np.where(keep, values - y, np.nan)
    weights = {}
    for s in solvers:
        overlaps = []
        for t in solvers:
            if t == s or skill[t] <= 0:
                continue
            both = ~np.isnan(resid[s]) & ~np.isnan(resid[t])
            if both.sum() > 10:
                overlaps.append(max(0.0, float(np.corrcoef(resid[s][both], resid[t][both])[0, 1])))
        discount = 1 / (1 + sum(overlaps))
        weights[s] = round(skill[s] * discount, 6)
    cuts = np.array([D._bucket(g, "cons") < 0.5 for g in groups])
    best = None
    rows = _matrix(cal_scores, solvers, len(y))
    for penalty in penalty_grid:
        for gain in gain_grid:
            params = {"weights": weights, "base_rate": base, "disagreement_penalty": penalty, "agreement_gain": gain, "final_a": 0.0, "final_b": 1.0}
            raw = np.array([(lambda c: base if c["raw"] is None else logistic.sigmoid(c["raw"]))(C.combine(r, params)) for r in rows])
            # Fit the final map on one half of dev and judge it on the other, both ways.
            total = 0.0
            for fit_mask in (cuts, ~cuts):
                a, b = M.platt_fit(raw[fit_mask], y[fit_mask])
                total += M.brier(M.platt_apply((a, b), raw[~fit_mask]), y[~fit_mask])
            if best is None or total < best[0]:
                best = (total, penalty, gain, raw)
    a, b = M.platt_fit(best[3], y)
    return {"weights": weights, "skill": {k: round(v, 6) for k, v in skill.items()}, "base_rate": round(base, 5),
            "disagreement_penalty": best[1], "agreement_gain": best[2], "final_a": round(a, 5), "final_b": round(b, 5)}


def consilience_p(cal_scores, solvers, params, n):
    combined = [C.combine(row, params) for row in _matrix(cal_scores, solvers, n)]
    return np.array([params["base_rate"] if c["p"] is None else c["p"] for c in combined]), combined


def fit(checkpoint):
    """Train-only solver fits, then dev-only calibration and combination."""
    train = D.grading_rows("train")
    dev = D.grading_rows("dev")
    start = time.time()
    reader = fit_reader(train)
    print("reader", len(reader["weights"]), round(time.time() - start, 1), flush=True)
    feats_train = _featurize(train, reader)
    y = [r["workable"] for r in train]
    params = {"solvers": {
        "hope": {"linear": fit_linear([(f["hope"], f["workable"]) for f in feats_train])},
        "ot": {"linear": fit_linear([(f["ot"], f["workable"]) for f in feats_train if f["ot"]])},
        "exact": {"linear": fit_linear([(f["exact"], f["workable"]) for f in feats_train if f["exact"]])},
        "rlcp": {"linear": fit_linear([(f["rlcp"], f["workable"]) for f in feats_train]), "reader": reader}}}
    print("linear fits done", round(time.time() - start, 1), flush=True)
    _retrieval_index(train)
    feats_dev = _featurize(dev, reader)
    raw = scores_for("dev", dev, params, checkpoint, reader, feats_dev)
    y_dev = [r["workable"] for r in dev]
    groups = [r["group"] for r in dev]
    for s, values in raw.items():
        params["solvers"].setdefault(s, {})["platt"] = _platt(values, y_dev)
    cal = {s: _apply(params["solvers"][s]["platt"], raw[s]) for s in raw}
    params["consilience"] = fit_consilience(cal, y_dev, SOLVERS, groups)
    params["checkpoint"] = checkpoint
    PARAMS.write_text(json.dumps(params, separators=(",", ":")))
    report = {"size_kb": PARAMS.stat().st_size // 1024, "consilience": params["consilience"], "dev": _report(cal, y_dev, dev, params)}
    return report


def _report(cal, y, rows, params, solvers=SOLVERS):
    y = np.asarray(y, float)
    out = {}
    bench_idx = [i for i, r in enumerate(rows) if r["source"] == "bench"]
    bench = [rows[i] for i in bench_idx]
    def add(name, values, coverage=None):
        values = np.asarray(values, float)
        entry = {"accuracy": M.accuracy(values, y), "brier": M.brier(values, y), "ece": M.ece(values, y), "coverage": coverage if coverage is not None else 1.0}
        ndcg = M.ndcg_per_problem(bench, values[bench_idx])
        entry["ndcg3"] = float(np.mean(list(ndcg.values())))
        out[name] = entry
    for s in list(solvers) + ["exact"]:
        filled = [params["consilience"]["base_rate"] if p is None else p for p in cal[s]]
        add(s, filled, coverage=sum(p is not None for p in cal[s]) / len(y))
    p, _ = consilience_p(cal, solvers, params["consilience"], len(y))
    add("consilience", p)
    return out


def _unit_scores(p, y, rows):
    """Per-row Brier loss and correctness, plus per-problem NDCG."""
    y = np.asarray(y, float)
    bench = [(i, r) for i, r in enumerate(rows) if r["source"] == "bench"]
    ndcg = M.ndcg_per_problem([r for _, r in bench], [p[i] for i, _ in bench])
    return {"brier": -(np.asarray(p) - y) ** 2, "correct": ((np.asarray(p) >= 0.5) == y.astype(bool)).astype(float), "ndcg": ndcg}


def _compare(a, b, rows):
    groups = [r["group"] for r in rows]
    pids = sorted(a["ndcg"])
    return {"brier_gain": M.paired_boot(a["brier"], b["brier"], groups), "accuracy": M.paired_boot(a["correct"], b["correct"], groups),
            "ndcg3": M.paired_boot([a["ndcg"][k] for k in pids], [b["ndcg"][k] for k in pids], pids)}


def teeth(cal, y, rows, params, reader_params, checkpoint):
    """Broken solvers must lose: shuffled, inverted and swapped-name versions against the real ensemble."""
    rng = random.Random(20261101)
    n = len(y)
    real, _ = consilience_p(cal, SOLVERS, params["consilience"], n)
    real_units = _unit_scores(real, y, rows)
    broken = {}
    for solver in SOLVERS:
        shuffled = list(cal[solver]); rng.shuffle(shuffled)
        broken[f"shuffled:{solver}"] = {**cal, solver: shuffled}
        broken[f"inverted:{solver}"] = {**cal, solver: [None if p is None else 1 - p for p in cal[solver]]}
    all_shuffled = {}
    for solver in SOLVERS:
        s = list(cal[solver]); rng.shuffle(s); all_shuffled[solver] = s
    broken["shuffled:all"] = {**cal, **all_shuffled}
    broken["inverted:all"] = {**cal, **{s: [None if p is None else 1 - p for p in cal[s]] for s in SOLVERS}}
    out = {}
    for name, scores in broken.items():
        p, _ = consilience_p(scores, SOLVERS, params["consilience"], n)
        cmp = _compare(real_units, _unit_scores(p, y, rows), rows)
        out[name] = {"brier": M.brier(p, y), "ndcg3": float(np.mean(list(_unit_scores(p, y, rows)["ndcg"].values()))), "real_minus_broken_brier_gain": cmp["brier_gain"], "real_minus_broken_ndcg": cmp["ndcg3"]}
    # Swapped item names: the plan's items are moved to another problem's list, with no refit.
    swapped_rows = []
    for row in rows:
        parsed = T.parse_problem(row["problem"])
        tools = parsed["tools"]
        if len(tools) >= 2:
            words = str(row["solution"]).lower()
            heads = [T.head_noun(t) for t in tools]
            mapping = {h: "gizmo" + str(i) for i, h in enumerate(heads) if h}
            for h, v in mapping.items():
                words = words.replace(h, v)
            swapped_rows.append({**row, "solution": words})
        else:
            swapped_rows.append(row)
    return out, swapped_rows


def xgb_challenger(cal_dev, y_dev, cal_held, combined_dev, combined_held):
    import xgboost as xgb
    def X(cal, combined):
        rows = []
        for i in range(len(combined)):
            rows.append([np.nan if cal[s][i] is None else cal[s][i] for s in SOLVERS] + [np.nan if combined[i]["disagreement"] is None else combined[i]["disagreement"]])
        return np.array(rows, float)
    model = xgb.XGBClassifier(n_estimators=150, max_depth=3, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8, random_state=20261101, eval_metric="logloss")
    model.fit(X(cal_dev, combined_dev), y_dev)
    return model.predict_proba(X(cal_held, combined_held))[:, 1]


def retrieval_comparison(split="heldout"):
    """Problem-to-solution retrieval: can each method find a held-out problem's own correct solution?"""
    import needle
    import hnswlib
    from sklearn.feature_extraction.text import TfidfVectorizer
    rows = [r for r in D.grading_rows(split, source="bench") if r["workable"] and "unsolvable" not in r["solution"].lower()]
    corpus = [N.case_text(r["solution"]) for r in rows]
    owners = [r["problem_id"] for r in rows]
    problems = {}
    for r in rows:
        problems[r["problem_id"]] = r["problem"].lower()
    pids = sorted(problems)
    agent = needle.Needle()
    start = time.time()
    V = np.vstack([np.asarray(agent.embed(t), float) for t in corpus])
    V /= np.linalg.norm(V, axis=1, keepdims=True) + 1e-12
    Q = np.vstack([np.asarray(agent.embed(problems[p]), float) for p in pids])
    Q /= np.linalg.norm(Q, axis=1, keepdims=True) + 1e-12
    embed_ms = (time.time() - start) * 1000 / (len(corpus) + len(pids))
    index = hnswlib.Index(space="ip", dim=V.shape[1])
    index.init_index(max_elements=len(V), ef_construction=200, M=32, random_seed=20261101)
    index.add_items(V, list(range(len(V))))
    index.set_ef(100)
    labels, _ = index.knn_query(Q, k=10)
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit(corpus + [problems[p] for p in pids])
    sims = (vec.transform([problems[p] for p in pids]) @ vec.transform(corpus).T).toarray()
    tfidf = np.argsort(-sims, axis=1)[:, :10]
    def hits(table, k):
        return np.array([float(any(owners[j] == pid for j in table[i][:k])) for i, pid in enumerate(pids)])
    def rr(table):
        return np.array([next((1 / (r + 1) for r, j in enumerate(table[i]) if owners[j] == pid), 0.0) for i, pid in enumerate(pids)])
    out = {"queries": len(pids), "corpus": len(corpus), "embed_ms_per_text": embed_ms}
    for name, fn in (("top1", lambda t: hits(t, 1)), ("top3", lambda t: hits(t, 3)), ("mrr10", rr)):
        a, b = fn(labels), fn(tfidf)
        out[name] = {"needle": float(a.mean()), "tfidf": float(b.mean()), "paired": M.paired_boot(a, b, pids)}
    return out


def heldout(checkpoint):
    params = json.loads(PARAMS.read_text())
    config = {"params_hash": G.config_hash(params["consilience"]), "checkpoint": checkpoint, "solvers": SOLVERS}
    if G.already_held_out("consilience", "grading", config):
        raise RuntimeError("Held-out already run for this frozen consilience configuration.")
    reader = params["solvers"]["rlcp"]["reader"]
    rows, dev = D.grading_rows("heldout"), D.grading_rows("dev")
    y, y_dev = [r["workable"] for r in rows], [r["workable"] for r in dev]
    raw = scores_for("heldout", rows, params, checkpoint, reader)
    raw_dev = scores_for("dev", dev, params, checkpoint, reader)
    cal = {s: _apply(params["solvers"][s]["platt"], raw[s]) for s in raw}
    cal_dev = {s: _apply(params["solvers"][s]["platt"], raw_dev[s]) for s in raw_dev}
    report = {"table": _report(cal, y, rows, params), "n": len(rows), "n_groups": len({r["group"] for r in rows}),
              "n_rank_problems": len({r["problem_id"] for r in rows if r["source"] == "bench"})}
    for name, entry in report["table"].items():
        G.log_run(name, "grading", "heldout", config, entry)
    groups = [r["group"] for r in rows]
    p_full, combined = consilience_p(cal, SOLVERS, params["consilience"], len(rows))
    units_full = _unit_scores(p_full, y, rows)
    for name in report["table"]:
        filled = np.array([params["consilience"]["base_rate"] if v is None else v for v in cal[name]]) if name != "consilience" else p_full
        correct = ((filled >= .5) == np.asarray(y, bool)).astype(float)
        report["table"][name]["accuracy_ci"] = M.boot_ci(correct, groups)[1:]
        nd = _unit_scores(filled, y, rows)["ndcg"]
        keys = sorted(nd)
        report["table"][name]["ndcg3_ci"] = M.boot_ci([nd[k] for k in keys], keys)[1:]
    best = min(SOLVERS, key=lambda s: report["table"][s]["brier"])
    best_filled = np.array([params["consilience"]["base_rate"] if v is None else v for v in cal[best]])
    report["best_single"] = best
    report["ensemble_vs_best_single"] = _compare(units_full, _unit_scores(best_filled, y, rows), rows)
    majority = np.full(len(rows), params["consilience"]["base_rate"])
    report["ensemble_vs_majority"] = _compare(units_full, _unit_scores(majority + 1e-9 * np.arange(len(rows)), y, rows), rows)
    lex = np.asarray([G.load_scores("lexical", "grading", "heldout")[r["id"]] for r in rows])
    report["ensemble_vs_lexical"] = _compare(units_full, _unit_scores(lex, y, rows), rows)
    report["ablation"] = {}
    for solver in SOLVERS:
        rest = [s for s in SOLVERS if s != solver]
        refit = fit_consilience(cal_dev, y_dev, rest, [r["group"] for r in dev])
        p, _ = consilience_p(cal, rest, refit, len(rows))
        report["ablation"][solver] = _compare(units_full, _unit_scores(p, y, rows), rows)
        report["ablation"][solver]["without"] = {"brier": M.brier(p, y), "accuracy": M.accuracy(p, y), "ndcg3": float(np.mean(list(_unit_scores(p, y, rows)["ndcg"].values())))}
    ot = np.array([params["consilience"]["base_rate"] if v is None else v for v in cal["ot"]])
    ex = np.array([params["consilience"]["base_rate"] if v is None else v for v in cal["exact"]])
    report["ot_vs_exact"] = _compare(_unit_scores(ot, y, rows), _unit_scores(ex, y, rows), rows)
    teeth_out, swapped_rows = teeth(cal, y, rows, params, reader, checkpoint)
    # Swapped names run through the feature solvers only. Laya and retrieval keep their real scores.
    feats_sw = _featurize(swapped_rows, reader)
    sw = {"hope": [None if f["abstain_hope"] else logistic.score(params["solvers"]["hope"]["linear"], f["hope"]) for f in feats_sw],
          "ot": [None if f["ot"] is None else logistic.score(params["solvers"]["ot"]["linear"], f["ot"]) for f in feats_sw],
          "rlcp": [logistic.score(params["solvers"]["rlcp"]["linear"], f["rlcp"]) for f in feats_sw]}
    cal_sw = {**cal, **{s: _apply(params["solvers"][s]["platt"], sw[s]) for s in sw}}
    p_sw, _ = consilience_p(cal_sw, SOLVERS, params["consilience"], len(rows))
    cmp = _compare(units_full, _unit_scores(p_sw, y, rows), rows)
    teeth_out["swapped_names:hope+ot+rlcp"] = {"brier": M.brier(p_sw, y), "ndcg3": float(np.mean(list(_unit_scores(p_sw, y, rows)["ndcg"].values()))),
                                               "real_minus_broken_brier_gain": cmp["brier_gain"], "real_minus_broken_ndcg": cmp["ndcg3"]}
    report["teeth"] = teeth_out
    _, combined_dev = consilience_p(cal_dev, SOLVERS, params["consilience"], len(dev))
    px = xgb_challenger(cal_dev, y_dev, cal, combined_dev, combined)
    report["xgboost"] = {"accuracy": M.accuracy(px, y), "brier": M.brier(px, y), "ece": M.ece(px, y),
                         "ndcg3": float(np.mean(list(_unit_scores(px, y, rows)["ndcg"].values()))),
                         "consilience_minus_xgb": _compare(units_full, _unit_scores(px, y, rows), rows)}
    report["retrieval_vs_tfidf"] = retrieval_comparison()
    report["disagreement_vs_error"] = _disagreement(p_full, combined, y)
    RESULTS.write_text(json.dumps(report, indent=1, sort_keys=True, default=float))
    return report


def _disagreement(p, combined, y):
    """Is the ensemble wrong more often when the lines disagree? Consilience should show that."""
    y = np.asarray(y, float)
    spread = np.array([c["disagreement"] or 0.0 for c in combined])
    wrong = ((p >= .5) != y.astype(bool))
    cut = np.median(spread)
    return {"median_spread": float(cut), "error_when_agree": float(wrong[spread <= cut].mean()), "error_when_disagree": float(wrong[spread > cut].mean())}


if __name__ == "__main__":
    command, checkpoint = sys.argv[1], sys.argv[2]
    report = fit(checkpoint) if command == "fit" else heldout(checkpoint)
    print(json.dumps(report, indent=1, default=float)[:6000])
