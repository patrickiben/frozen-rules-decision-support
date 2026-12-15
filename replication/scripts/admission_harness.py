"""Step 11: decide adapter admission from held-out evidence, behind the universal gates.

Reads the logged results, runs the release gates, and writes knowledge/solver_admission.json
and the matching flags. A flag flips only with evidence. On any regression, `rollback`
turns every adapter off and records why; `check` fails if flags and evidence disagree.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PG = ROOT / "proving_ground"
OUT = ROOT / "knowledge" / "solver_admission.json"
FEATURES = ROOT / "config" / "features.yaml"
THRESHOLDS = ROOT / "config" / "admission_thresholds.json"


def universal_gates():
    """The release suite carries the red-line, parity, anchor, freeze, rollback and matrix tests."""
    run = subprocess.run([sys.executable, str(ROOT / "run_tests.py")], capture_output=True, text=True, cwd=ROOT)
    tail = run.stdout.strip().splitlines()[-2:] if run.stdout.strip() else []
    return {"passed": run.returncode == 0, "summary": " ".join(tail)[:300]}


def _load(name):
    return json.loads((PG / name).read_text())


def holm_map(values):
    from proving_ground.metrics import holm
    keys = sorted(values)
    return dict(zip(keys, holm([values[k] for k in keys])))


def decide(part1, part3, l2):
    thresholds = json.loads(THRESHOLDS.read_text())
    adjusted = holm_map({s: part3["ablation"][s]["brier_gain"]["p"] for s in part3["ablation"]})
    details = {}
    for solver in ("laya", "hope", "ot", "rlcp", "retrieval"):
        ablation = part3["ablation"][solver]
        gain = ablation["brier_gain"]
        passes = {"primary_metric_gain": gain["low"] > 0 and adjusted[solver] < 0.05}
        inverted = part3["teeth"][f"inverted:{solver}"]["real_minus_broken_brier_gain"]
        shuffled = part3["teeth"][f"shuffled:{solver}"]["real_minus_broken_brier_gain"]
        passes["teeth"] = inverted["diff"] >= 0 and shuffled["diff"] >= 0
        reason = (f"Removing it changes paired Brier gain by {gain['diff']:+.4f} (95% CI {gain['low']:+.4f} to {gain['high']:+.4f}, Holm p {adjusted[solver]:.3f}). "
                  f"NDCG@3 change {ablation['ndcg3']['diff']:+.4f} (CI {ablation['ndcg3']['low']:+.4f} to {ablation['ndcg3']['high']:+.4f}).")
        if solver == "laya":
            passes["plus"] = any(
                block["comparisons"]["laya_ft-majority"]["low"] > 0 and block["comparisons"]["laya_ft-lexical"]["low"] > 0
                for block in part1["tasks"].values())
        if solver == "ot":
            cmp = part3["ot_vs_exact"]
            passes["plus"] = cmp["brier_gain"]["low"] > 0 or cmp["ndcg3"]["low"] > 0
            reason += f" Against the exact allocator alone: Brier gain {cmp['brier_gain']['diff']:+.4f} (CI {cmp['brier_gain']['low']:+.4f} to {cmp['brier_gain']['high']:+.4f})."
        if solver == "retrieval":
            cmp = part3["retrieval_vs_tfidf"]
            passes["plus"] = cmp["top3"]["paired"]["low"] > 0 or cmp["mrr10"]["paired"]["low"] > 0
            reason += f" Top-3 against TF-IDF: {cmp['top3']['needle']:.3f} vs {cmp['top3']['tfidf']:.3f} (paired CI {cmp['top3']['paired']['low']:+.3f} to {cmp['top3']['paired']['high']:+.3f})."
        details[solver] = {"flag": thresholds["adapters"][solver]["flag"], "admitted": all(passes.values()), "passes": passes, "evidence": reason}
    fixed = l2["active_minus_fixed_order"]
    contrast = l2["active_minus_bounded_contrasts"]
    passes = {"fewer_questions_than_both_comparators": fixed["questions"]["high"] < 0 and contrast["questions"]["high"] < 0,
              "agreement_not_lower": fixed["agreement"]["diff"] >= 0 and contrast["agreement"]["diff"] >= 0}
    details["active_inference"] = {"flag": "active_inference_evoi", "admitted": all(passes.values()), "passes": passes,
        "evidence": f"On {l2['worlds']} declared worlds: {l2['active_inference']['mean_questions']:.2f} questions, against {l2['fixed_order']['mean_questions']:.2f} fixed order and {l2['bounded_contrasts']['mean_questions']:.2f} bounded contrasts. Declared cases and priors, not users."}
    details.update(stage2())
    return details


def stage2():
    """Stage 2 rules from config/stage2_thresholds.json. No untouched outside labels exist, so H-JEPA cannot pass."""
    checks = _load("simulator_checks.json")
    out = {}
    passes = {name: row["passes"] for name, row in checks.items()}
    wc, clo = checks["nws_wind_chill"], checks["clo_comfort"]
    out["simulator"] = {"flag": "physics_simulator", "admitted": all(passes.values()), "passes": passes,
        "evidence": (f"Outside checks, first run: wind chill RMSE {wc['rmse_f']:.2f} F against a declared limit of {wc['limit_f']:.0f} F ({'pass' if wc['passes'] else 'fail'}); "
                     f"clothing comfort dry loss {clo['share_of_58']:.0%} of 58 W/m2 ({'pass' if clo['passes'] else 'fail'}); hoop example {'pass' if checks['hoop_example']['passes'] else 'fail'}. Not tuned after the first run.")}
    results = _load("hjepa_results.json")
    items = results["held_out_items"]
    flat, logistic = items["compare"]["h_jepa-flat_jepa"], items["compare"]["h_jepa-logistic"]
    agreement = flat["low"] > 0 and logistic["low"] > 0 and flat["p_holm"] < .05 and logistic["p_holm"] < .05
    teeth = items["compare"]["h_jepa-teeth_shuffled_actions"]["low"] > 0 and items["compare"]["h_jepa-teeth_untrained_encoder"]["low"] > 0
    passes = {"agreement_needs": agreement, "teeth": teeth, "outside_label_gain": False}
    out["h_jepa"] = {"flag": "h_jepa_world_model", "admitted": False, "passes": passes,
        "evidence": (f"Agreement with the simulator on items never seen in training: Brier {items['table']['h_jepa']['brier']:.4f}; paired gain over flat JEPA {flat['diff']:+.4f} ({flat['low']:+.4f} to {flat['high']:+.4f}), "
                     f"over logistic {logistic['diff']:+.4f} ({logistic['low']:+.4f} to {logistic['high']:+.4f}). No untouched outside labels exist, so it cannot be admitted.")}
    return out


def write_flags(admitted_flags):
    text = FEATURES.read_text()
    for flag in ("true_optimal_transport", "active_inference_evoi", "rlcp_logic_audit", "laya_decision_model", "hope_style_planner", "needle3_case_retrieval", "physics_simulator", "h_jepa_world_model"):
        value = "true" if flag in admitted_flags else "false"
        if re.search(rf"^  {flag}: ", text, re.M):
            text = re.sub(rf"^  {flag}: \w+", f"  {flag}: {value}", text, flags=re.M)
        else:
            text = text.replace("features:\n", f"features:\n  {flag}: {value}\n", 1)
    FEATURES.write_text(text)


def admit():
    gates = universal_gates()
    details = decide(_load("part1_results.json"), _load("part3_results.json"), _load("l2_results.json"))
    if not gates["passed"]:
        for row in details.values():
            row["admitted"] = False
    record = {"universal_gates": gates, "admitted": sorted(k for k, v in details.items() if v["admitted"]), "details": details}
    OUT.write_text(json.dumps(record, indent=1) + "\n")
    write_flags({v["flag"] for v in details.values() if v["admitted"]})
    return record


def rollback(reason):
    """Auto-rollback: every adapter off, the reason recorded, and the frozen baseline restored."""
    record = json.loads(OUT.read_text()) if OUT.exists() else {"details": {}}
    record.update(admitted=[], rolled_back=reason)
    for row in record["details"].values():
        row["admitted"] = False
    OUT.write_text(json.dumps(record, indent=1) + "\n")
    write_flags(set())
    return record


def check():
    """Flags must equal evidence; run_tests calls the same comparison."""
    record = json.loads(OUT.read_text())
    expected = {v["flag"] for v in record["details"].values() if v["admitted"]}
    text = FEATURES.read_text()
    enabled = set(re.findall(r"^  (\w+): true", text, re.M))
    return enabled == expected, enabled, expected


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "check"
    if command == "admit":
        print(json.dumps(admit(), indent=1)[:4000])
    elif command == "rollback":
        print(json.dumps(rollback(" ".join(sys.argv[2:]) or "manual"), indent=1)[:400])
    else:
        ok, enabled, expected = check()
        print("PASS" if ok else f"FAIL enabled={enabled} expected={expected}")
        sys.exit(0 if ok else 1)
