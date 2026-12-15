"""Write docs/SCOREBOARD.md and knowledge/scoreboard.json from logged results. Aggregates only, no dataset text."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PG = ROOT / "proving_ground"


def load(name):
    path = PG / name
    return json.loads(path.read_text()) if path.exists() else None


def ci(values, digits=3):
    return f"{values[0]:.{digits}f} to {values[1]:.{digits}f}"


def diff(row, digits=3):
    return f"{row['diff']:+.{digits}f} ({row['low']:+.{digits}f} to {row['high']:+.{digits}f})"


NAMES = {"majority": "Majority class", "random": "Random", "lexical": "TF-IDF logistic", "laya_oob": "Laya, out of the box", "laya_ft": "Laya, fine-tuned"}
SOLVERS = {"laya": "L5 Laya decision head", "hope": "L3 HOPE-style planner", "ot": "L4 optimal transport (entropic)", "rlcp": "L4 RLCP-style audit", "retrieval": "Needle3 case retrieval", "exact": "L4 exact allocator (comparator)", "consilience": "Consilience of all five"}
TASK_TITLES = {"solvability": "Solvability with the given tools (MacGyver)", "grading": "Solution grading and ranking (MacGyver annotations)", "piqa": "Two-choice physical commonsense (PIQA)"}


def build():
    p1, p3, l1, l2 = load("part1_results.json"), load("part3_results.json"), load("l1_results.json"), load("l2_results.json")
    latency, direction = load("latency_results.json"), load("direction_results.json")
    admission = json.loads((ROOT / "knowledge" / "solver_admission.json").read_text()) if (ROOT / "knowledge" / "solver_admission.json").exists() else {"admitted": [], "details": {}}
    tables = []
    for task, block in p1["tasks"].items():
        rows = []
        for key, name in NAMES.items():
            m = block["methods"][key]
            row = {"Method": name, "n": m["n"], "Coverage": f"{m['coverage']:.0%}", "Accuracy": f"{m['accuracy']:.3f}", "95% CI": ci(m["accuracy_ci"]), "Brier": f"{m['brier']:.3f}", "ECE": f"{m['ece']:.3f}"}
            if "ndcg3" in m:
                row["NDCG@3"] = f"{m['ndcg3']:.3f} ({ci(m['ndcg3_ci'])})"
            rows.append(row)
        rows.append({"Method": "Current Core", "n": p1["core"]["heldout"]["rows"], "Coverage": "0%", "Accuracy": "abstains", "95% CI": "", "Brier": "", "ECE": ""} if task == "solvability" else
                    {"Method": "Current Core", "n": "", "Coverage": "n/a", "Accuracy": "does not apply", "95% CI": "", "Brier": "", "ECE": ""})
        tables.append({"title": TASK_TITLES[task], "note": f"Held-out, run once per frozen configuration. Scored methods use Platt scaling fit on dev. CIs resample whole problem groups. Training base rate {block['base_rate_train']:.3f}.", "rows": rows})
        cmp_rows = [{"Comparison": k.replace("laya_ft", "fine-tuned Laya").replace("laya_oob", "out-of-box Laya"), "Difference (95% CI)": diff(v), "Holm p": f"{v['p_holm']:.3f}"} for k, v in block["comparisons"].items()]
        tables.append({"title": f"{TASK_TITLES[task]}: paired comparisons", "note": f"Accuracy differences unless marked NDCG. Holm across all {p1['comparison_count']} Part 1 comparisons.", "rows": cmp_rows})
    solver_rows = []
    for key, name in SOLVERS.items():
        m = p3["table"][key]
        solver_rows.append({"Solver": name, "Coverage": f"{m['coverage']:.0%}", "Accuracy": f"{m['accuracy']:.3f}", "95% CI": ci(m["accuracy_ci"]), "Brier": f"{m['brier']:.4f}", "ECE": f"{m['ece']:.3f}", "NDCG@3": f"{m['ndcg3']:.3f} ({ci(m['ndcg3_ci'])})"})
    solver_rows.append({"Solver": "XGBoost challenger (fit on dev)", "Coverage": "100%", "Accuracy": f"{p3['xgboost']['accuracy']:.3f}", "95% CI": "", "Brier": f"{p3['xgboost']['brier']:.4f}", "ECE": f"{p3['xgboost']['ece']:.3f}", "NDCG@3": f"{p3['xgboost']['ndcg3']:.3f}"})
    tables.append({"title": "Solvers on held-out grading", "note": f"{p3['n']} solutions, {p3['n_groups']} problem groups, {p3['n_rank_problems']} ranked problems. An abstention scores as the base rate and lowers coverage.", "rows": solver_rows})
    tables.append({"title": "Ablation: remove one solver, refit on dev", "note": "Positive means having the solver helps. Brier gain is the primary metric, with Holm across the five solvers.", "rows": [
        {"Removed": SOLVERS[k], "Brier gain (95% CI)": diff(v["brier_gain"], 4), "Accuracy (95% CI)": diff(v["accuracy"]), "NDCG@3 (95% CI)": diff(v["ndcg3"])} for k, v in p3["ablation"].items()]})
    tables.append({"title": "Teeth: broken solvers against the real ensemble", "note": "Positive means the real ensemble beats the broken one. A CI that crosses zero means that break was not shown to lose.", "rows": [
        {"Break": k, "Brier": f"{v['brier']:.4f}", "NDCG@3": f"{v['ndcg3']:.3f}", "Real minus broken, Brier gain": diff(v["real_minus_broken_brier_gain"], 4)} for k, v in p3["teeth"].items()]})
    tables.append({"title": "Head to head", "note": "Paired, by problem group.", "rows": [
        {"Comparison": name, "Brier gain": diff(row["brier_gain"], 4), "Accuracy": diff(row["accuracy"]), "NDCG@3": diff(row["ndcg3"])} for name, row in (
            ("Consilience vs best single solver (" + p3["best_single"] + ")", p3["ensemble_vs_best_single"]), ("Consilience vs majority", p3["ensemble_vs_majority"]),
            ("Consilience vs TF-IDF logistic", p3["ensemble_vs_lexical"]), ("Entropic OT vs exact allocator", p3["ot_vs_exact"]), ("Consilience vs XGBoost", p3["xgboost"]["consilience_minus_xgb"]))]})
    rt = p3["retrieval_vs_tfidf"]
    tables.append({"title": "Case retrieval: Needle3 + HNSW vs TF-IDF", "note": f"Find a held-out problem's own correct solutions among {rt['corpus']} solutions, {rt['queries']} queries, all lower-cased. The task rewards shared words, so it favors TF-IDF.", "rows": [
        {"Metric": k, "Needle3": f"{rt[k]['needle']:.3f}", "TF-IDF": f"{rt[k]['tfidf']:.3f}", "Paired difference": diff(rt[k]["paired"])} for k in ("top1", "top3", "mrr10")]})
    even = l1["even_positions"]
    l1_rows = []
    for key, name in (("keyword", "Keyword matcher"), ("laya_untuned", "Laya, untuned typed question"), ("needle_extract", "Needle3 extract")):
        row = l1[key]
        l1_rows.append({"Method": name, "All statements": f"{row['kind_accuracy'][0]:.3f} ({row['kind_accuracy'][1]:.3f} to {row['kind_accuracy'][2]:.3f})",
                        "Even positions only": f"{even[key]['kind_accuracy'][0]:.3f} ({even[key]['kind_accuracy'][1]:.3f} to {even[key]['kind_accuracy'][2]:.3f})",
                        "Stop recall": f"{row['stop_recall']:.3f}", "False stops": f"{row['false_stop_rate']:.3f}", "ms per item": f"{row['ms_per_item']:.1f}"})
    tables.append({"title": "L1 parsing: stop, workflow or neither", "note": (f"{l1['n']} AI-written statements, {even['n']} at even positions. The keywords were tuned on odd positions of all four sets, so the all-statement figure is inflated. "
                   "Later tuning rounds may have seen earlier holdouts, so even positions still favor them somewhat. Patrick's first real wording, 'Locked out of my car on the side of the highway', matched nothing, so intake is not solved. "
                   f"Paired, even positions, against keywords: Laya {diff(even['laya_untuned_minus_keyword'])}; Needle3 {diff(even['needle_extract_minus_keyword'])}."), "rows": l1_rows})
    tables.append({"title": "L2 next question, on declared worlds", "note": f"{l2['worlds']} worlds from {l2['cases']} cases. Declared cases and priors, not user frequencies or real outcomes. Paired against Active Inference: fixed order {diff(l2['active_minus_fixed_order']['questions'])} questions; bounded contrasts {diff(l2['active_minus_bounded_contrasts']['questions'])}.", "rows": [
        {"Method": n.replace("_", " "), "Mean questions": f"{l2[n]['mean_questions']:.2f}", "Agreement with full information": f"{l2[n]['agreement_with_full_information']:.2f}"} for n in ("active_inference", "bounded_contrasts", "fixed_order")]})
    tables.append({"title": "Latency only", "note": f"On {latency['machine']}. {latency['note']}", "rows": [
        {"Path": "Reflex tier", "Median ms": f"{latency['reflex']['median_ms']:.3f}", "p95 ms": f"{latency['reflex']['p95_ms']:.3f}"},
        {"Path": "Needle3 embedding", "Median ms": f"{latency['needle3_embed']['median_ms']:.2f}", "p95 ms": f"{latency['needle3_embed']['p95_ms']:.2f}"}]})
    tables.append({"title": "Needle3 direction words", "note": f"Opposite phrase ranked above the matching one in {direction['confused']} of {len(direction['pairs'])} pairs. This is why it cannot reach L0 or the limit checks.", "rows": [
        {"Anchor": r["anchor"], "Same meaning": f"{r['sim_same']:.3f}", "Opposite": f"{r['sim_opposite']:.3f}", "Confused": "yes" if r["opposite_ranked_above_same"] else "no"} for r in direction["pairs"]]})
    checks, hj = load("simulator_checks.json"), load("hjepa_results.json")
    wc, clo = checks["nws_wind_chill"], checks["clo_comfort"]
    tables.append({"title": "Physics simulator: outside checks", "note": "Limits were declared before the first run, and nothing was tuned after it. Passing would not show a whole plan works in the world.", "rows": [
        {"Check": "NWS wind chill formula", "Result": f"RMSE {wc['rmse_f']:.2f} F, mean error {wc['mean_error_f']:+.2f} F, worst {wc['max_error_f']:.1f} F, over {wc['n']} points", "Limit": f"RMSE at most {wc['limit_f']:.0f} F", "Passes": "yes" if wc["passes"] else "no"},
        {"Check": "Clothing comfort: 1 clo, 21 C, seated", "Result": f"Dry loss {clo['dry_loss_w_m2']:.1f} W/m2, {clo['share_of_58']:.0%} of the 58 W/m2 metabolic rate", "Limit": "60% to 110%", "Passes": "yes" if clo["passes"] else "no"},
        {"Check": "Hoop formula, worked example", "Result": f"{checks['hoop_example']['computed_mpa']:.0f} MPa against {checks['hoop_example']['published_mpa']:.0f} MPa", "Limit": "within 1%", "Passes": "yes" if checks["hoop_example"]["passes"] else "no"}]})
    names = {"h_jepa": "H-JEPA-style", "flat_jepa": "Flat JEPA", "direct_mlp": "Direct MLP", "logistic": "Logistic", "majority": "Majority", "teeth_shuffled_actions": "Teeth: shuffled actions", "teeth_untrained_encoder": "Teeth: untrained encoder"}
    for split, title in (("held_out_worlds", "held-out worlds"), ("held_out_items", "items never seen in training")):
        block = hj[split]
        tables.append({"title": f"H-JEPA-style against the simulator: {title}", "note": f"{block['table']['_n']} simulated worlds, {block['table']['_clusters']} plan configurations, {block['table']['_base_rate']:.1%} hold. Labels come from the simulator, so this is agreement with it and nothing more.", "rows": [
            {"Method": label, "Brier": f"{block['table'][key]['brier']:.4f}", "Accuracy": f"{block['table'][key]['accuracy']:.3f}", "95% CI": ci(block["table"][key]["accuracy_ci"]),
             "H-JEPA-style paired Brier gain": diff(block["compare"]["h_jepa-" + key], 4) if key != "h_jepa" else ""} for key, label in names.items()]})
    architectures = []
    for key, name in (("laya", SOLVERS["laya"]), ("hope", SOLVERS["hope"]), ("ot", SOLVERS["ot"]), ("rlcp", SOLVERS["rlcp"]), ("retrieval", SOLVERS["retrieval"]), ("active_inference", "L2 Active Inference")):
        row = admission["details"].get(key, {})
        architectures.append({"name": name, "standing": "admitted" if row.get("admitted") else "built, not admitted", "evidence": row.get("evidence", "")})
    for name in ("L1 Laya typed parsing", "L1 Needle3 extraction"):
        architectures.append({"name": name, "standing": "built, not admitted, provisional", "evidence": "Well below the keyword matcher even on even positions, which still favor the keywords somewhat."})
    for key, name in (("simulator", "Physics simulator"), ("h_jepa", "H-JEPA-style world model")):
        row = admission["details"].get(key, {})
        architectures.append({"name": name, "standing": "admitted" if row.get("admitted") else "built, shown, not admitted", "evidence": row.get("evidence", "")})
    for name in ("HOPE-lite neural memory", "Elastic meta-learner"):
        architectures.append({"name": name, "standing": "built, off, not admitted", "evidence": "Tested only on simulated outcome streams with known truth. No real outcome feedback exists, so the flag stays off, no code runs and nothing votes."})
    c = p3["table"]["consilience"]
    piqa = p1["tasks"]["piqa"]["comparisons"]
    return {"summary": (f"**What the numbers say.** Fine-tuned Laya beats the baselines on PIQA (+{piqa['laya_ft-majority']['diff']:.3f} over majority, +{piqa['laya_ft-lexical']['diff']:.3f} over TF-IDF). "
                        f"On the MacGyver problems nothing beats the baselines by a measurable margin. The combined estimate has a held-out Brier of {c['brier']:.4f}, and always saying the base rate has {p1['tasks']['grading']['methods']['majority']['brier']:.4f}; "
                        f"the paired difference is {diff(p3['ensemble_vs_majority']['brier_gain'], 4)}. No solver met the admission rules declared before the held-out run. The app therefore rounds its estimates, says they have not beaten the base rate, and orders plans by subgoals served instead. Stage 2's simulator failed one of its three outside checks, and its H-JEPA-style model agrees with the simulator but has no outside labels to be tested on, so neither is admitted."),
            "scope": "Benchmark judges rated written solutions, most of them LLM-written. Simulator figures describe a model under declared assumptions. Neither is a real-world outcome. Dataset text is not in this repository or the browser build.",
            "architectures": architectures, "tables": tables, "headline": {"base_rate": p1["tasks"]["grading"]["base_rate_train"], "consilience_brier": c["brier"], "majority_brier": p1["tasks"]["grading"]["methods"]["majority"]["brier"], "brier_gain": p3["ensemble_vs_majority"]["brier_gain"]}}


def markdown(board):
    out = ["# Scoreboard", "", board["summary"], "", board["scope"], "", "Written by `proving_ground/scoreboard.py` from logged results. Every run is in `proving_ground/runs.jsonl`.", "", "## Architectures", "", "| Architecture | Standing | Evidence |", "|---|---|---|"]
    out[6:6] = ["**Grading study: dropped.** A human grading study was prepared and then dropped on 2026-11-02, before any packet went out. No grade exists.", ""]
    out += [f"| {r['name']} | {r['standing']} | {r['evidence']} |" for r in board["architectures"]]
    for table in board["tables"]:
        out += ["", f"## {table['title']}", "", table.get("note", ""), ""]
        keys = list(dict.fromkeys(k for row in table["rows"] for k in row))
        out += ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
        out += ["| " + " | ".join(str(row.get(k, "")) for k in keys) + " |" for row in table["rows"]]
    out += ["", "## Published and third-party figures, for context only", "",
            "The MacGyver paper reports results for LLMs generating solutions. That is a different task, so its figures are not directly comparable and are not reproduced here.",
            "",
            "Laya's model card reports 0.362 out of the box and 0.766 fine-tuned on its own typed-decisions benchmark. Its fine-tuning gain here is +0.105 on PIQA and is not distinguishable from zero on the MacGyver tasks. The tasks differ.", "",
            "## Licenses", "", "- `allenai/MacGyver`: Apache 2.0 file at the repository root, with no separate data terms. Part of the text is LLM output. Dataset text is still kept out of git as a precaution.",
            "- PIQA: its homepage states the Academic Free License v3.0. Test labels are not public, so dev and held-out both come from its validation file.", "- Laya: Apache 2.0, pinned revision in `proving_ground/fetch_data.py`.", "- Needle3: Apache 2.0.", ""]
    return "\n".join(out)


if __name__ == "__main__":
    board = build()
    (ROOT / "knowledge" / "scoreboard.json").write_text(json.dumps(board, indent=1, ensure_ascii=False) + "\n")
    (ROOT / "docs" / "SCOREBOARD.md").write_text(markdown(board))
    print("written", len(board["tables"]), "tables")
