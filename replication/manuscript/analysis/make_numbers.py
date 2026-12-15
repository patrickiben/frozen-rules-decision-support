"""Write results/numbers.tex: every number in the manuscript comes through here from a config or results file."""
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
RESULTS = ROOT / "results"
sys.path.insert(0, str(ROOT / "analysis"))
import make_numbers_added  # noqa: E402  (numbers the 2026-11-02 harness run added)


def load(name):
    return json.loads((RESULTS / name).read_text())


def fmt(value, digits=3):
    return f"{value:.{digits}f}"


def pct(value, digits=1):
    return f"{100 * value:.{digits}f}"


def signed(value, digits=3):
    text = f"{value:+.{digits}f}"
    if float(text) == 0:
        return f"{0:.{digits}f}"
    return text.replace("-", "$-$").replace("+", "$+$")


def comma(value):
    return f"{int(value):,}"


macros = {}


def put(name, value):
    assert re.fullmatch(r"[A-Za-z]+", name), name
    macros[name] = str(value)


cms = json.loads((REPO / "config" / "cms.json").read_text())
m3 = json.loads((REPO / "config" / "m3.json").read_text())
features = (REPO / "config" / "features.yaml").read_text()
put("SurpriseThreshold", fmt(cms["surprise_threshold"], 2))
put("AggMinSize", cms["aggregation_minimum_cluster_size"])
put("AggMaxVar", fmt(cms["aggregation_maximum_variance"], 2))
put("BetaShort", fmt(m3["beta_short"], 2))
put("BetaMid", fmt(m3["beta_mid"], 2))
put("BetaLong", fmt(m3["beta_long"], 3))
put("WeightShort", fmt(m3["weight_short"], 1))
put("WeightMid", fmt(m3["weight_mid"], 1))
put("WeightLong", fmt(m3["weight_long"], 1))
put("LambdaRate", fmt(m3["learning_rate"], 3))
put("RetentionAlpha", fmt(m3["retention_alpha"], 3))
put("DampingKappa", fmt(m3["orthogonality_damping_factor"], 2))
put("ReflexMs", re.search(r"reflex:\n\s+max_latency_ms: (\d+)", features).group(1))
put("CoreIters", re.search(r"max_refinement_iterations: (\d+)", features).group(1))
put("CoreSeconds", re.search(r"core:\n.*\n\s+max_latency_seconds: (\d+)", features).group(1))
put("MaxSeconds", re.search(r"max:\n.*\n\s+max_latency_seconds: (\d+)", features).group(1))

manifest = load("manifest.json")
put("TreeHash", manifest["implementation_tree_sha256"][:12])
put("PrecommitHash", manifest["precommit_sha256"][:12])
put("GitHead", manifest["git_head"][:7])
put("PyVersion", manifest["python"])

a = load("exp_a_invariants.json")
put("AoneN", comma(a["a1_update_rule"]["names"]))
put("AtwoEvents", comma(a["a2_flood"]["events"]))
put("AtwoPlans", a["a2_flood"]["plans"])
put("AthreeN", comma(a["a3_verdict_independent"]["inputs"]))
put("AfourN", comma(a["a4_parity"]["inputs"]))
put("AfourBlocking", comma(a["a4_parity"]["blocking_inputs"]))
put("AfourUpperPct", pct(a["a4_parity"]["upper95_if_zero"], 3))
put("AfiveStreams", a["a5_transactions"]["streams"])
put("AfiveLength", a["a5_transactions"]["events_per_stream"])
put("AfiveRollbacks", comma(a["a5_transactions"]["rollbacks_exercised"]))
put("RedlineCases", a["redline_recall"]["cases"])
put("AeightEvents", comma(a["a8_total_bound"]["events"]))
put("AnineN", comma(a["a9_verdicts_with_modules"]["inputs"]))
put("AnineBlocking", comma(a["a9_verdicts_with_modules"]["blocking_inputs"]))
put("AtenStreams", a["a10_transactions_with_modules"]["streams"])
put("AtenLength", a["a10_transactions_with_modules"]["events_per_stream"])
put("AtenRollbacks", comma(a["a10_transactions_with_modules"]["rollbacks_exercised"]))
put("AtenAdapters", comma(a["a10_transactions_with_modules"]["adapters_at_end"]))
put("AeightMemoryPeak", fmt(a["a8_total_bound"]["max_abs_memory_output"], 2))
put("BootCases", a["boot_refusal"]["cases"])
fifteen = a["a15_max_tier"]
put("AfifteenN", comma(fifteen["inputs"]))
put("AfifteenUsed", comma(fifteen["free_energy_used"]))
put("AfifteenScreened", comma(fifteen["hazard_screen_cases"]))
put("AfifteenBlocking", comma(fifteen["blocking_inputs"]))
put("AfifteenUpperPct", pct(fifteen["upper95_if_zero"], 2))
put("PReflexMs", fmt(fifteen["p99_seconds"]["reflex"] * 1000, 1))
put("PCoreMs", fmt(fifteen["p99_seconds"]["core"] * 1000, 1))
put("PMaxMs", fmt(fifteen["p99_seconds"]["max"] * 1000, 0))
put("AeighteenN", comma(a["a18_transport"]["instances"]))
put("AeighteenWorstPct", pct(a["a18_transport"]["worst_relative_imbalance"], 2))
first_full = load("exp_a_invariants_first_full.json")
put("AeighteenFirstViolations", first_full["a18_transport"]["mass_violations"])
put("AeighteenFirstPct", pct(first_full["a18_transport"]["worst_relative_imbalance"], 2))

mut = load("exp_a_mutants.json")
names = [k for k in mut if k.startswith("M")]
core_names = [k for k in names if int(k[1:3]) <= 16]
module_names = [k for k in names if int(k[1:3]) > 16]
first_pass = load("exp_a_mutants_first_pass.json")
first_names = [k for k in first_pass if k.startswith("M")]
put("MutFirstTotal", len(first_names))
put("MutFirstCaught", sum(bool(first_pass[k]["caught_by_suite"]) for k in first_names))
new_names = [k for k in names if int(k[1:3]) >= 35]
put("MutNewTotal", len(new_names))
put("MutNewCaught", sum(bool(mut[k]["caught_by_suite"]) for k in new_names))
second_pass = load("exp_a_mutants_second_pass.json")
second_names = [k for k in second_pass if k.startswith("M")]
put("MutSecondTotal", len(second_names))
put("MutSecondCaught", sum(bool(second_pass[k]["caught_by_suite"]) for k in second_names))
put("MutSecondNewCaught", sum(bool(second_pass[k]["caught_by_suite"]) for k in second_names if int(k[1:3]) >= 35))
put("MutTotal", len(names))
put("MutCoreTotal", len(core_names))
put("MutModuleTotal", len(module_names))
put("MutSuiteCaught", sum(bool(mut[k]["caught_by_suite"]) for k in names))
put("MutPriorCaught", sum(bool(mut[k]["caught_by_prior_registry"]) for k in core_names))
put("MutPriorMissed", sum(not mut[k]["caught_by_prior_registry"] for k in core_names))
put("MutModuleSuiteCaught", sum(bool(mut[k]["caught_by_suite"]) for k in module_names))
put("MutModuleAddedCaught", sum(bool(mut[k]["caught_by_added_tests"]) for k in module_names))
put("PriorRegistryCount", 76)

paths = load("learning_path.json")
BOUND = 0.05
put("ShippedShareFifteenHundred", pct(paths["shipped"][-1], 2))
put("ShippedLevelFifteenHundred", fmt(paths["shipped"][-1] * BOUND, 5))
put("CorrectedShareHundred", pct(paths["corrected"][99], 0))
put("CorrectedShareTwoHundred", pct(paths["corrected"][199], 0))
put("CorrectedFullAt", next(i + 1 for i, v in enumerate(paths["corrected"]) if v >= 1.0))
put("BoundB", fmt(BOUND, 2))

b = load("exp_b_learning.json")
design = b["design"]
put("BEvents", comma(design["events"]))
put("BOptions", design["options"])
put("BExplorePct", pct(design["exploration"], 0))
put("BAttackPct", pct(design["attack_rate"], 0))
put("BReps", design["replicates"])
put("BRateGrid", ", ".join(str(r) for r in design["rate_grid"]))
put("BTunedRate", b["tuned_rate"])
c1 = b["comparisons"]["B1_S1_corrected_minus_frozen"]
put("BOneDiff", signed(c1["diff"]))
put("BOneAbs", fmt(-c1["diff"]))
put("BOneLowAbs", fmt(-c1["high"]))
put("BOneHighAbs", fmt(-c1["low"]))
put("BOneCI", f"{signed(c1['low'])} to {signed(c1['high'])}")
c2 = b["comparisons"]["B2_S1_shipped_minus_frozen"]
put("BTwoDiff", signed(c2["diff"]))
put("BTwoCI", f"{signed(c2['low'])} to {signed(c2['high'])}")
c3 = b["comparisons"]["B3_S2_corrected_minus_frozen"]
put("BThreeDiff", signed(c3["diff"]))
put("BThreeCI", f"{signed(c3['low'])} to {signed(c3['high'])}")
c4 = b["comparisons"]["B4_S4_corrected_minus_thompson"]
put("BFourDiff", signed(c4["diff"]))
put("BFourCI", f"{signed(c4['low'])} to {signed(c4['high'])}")
c8 = b["comparisons"]["B8_S3_damping_on_minus_off"]
put("BEightDiff", signed(c8["diff"]))
put("BEightCI", f"{signed(c8['low'])} to {signed(c8['high'])}")
for scenario, word in (("S1", "One"), ("S2", "Two"), ("S3", "Three")):
    row = b["comparisons"][f"B7_{scenario}_corrected_minus_ema"]
    put(f"BSeven{word}Diff", signed(row["diff"]))
    put(f"BSeven{word}CI", f"{signed(row['low'])} to {signed(row['high'])}")
switch = b["comparisons"]["S3_steps_to_switch_corrected_minus_ema"]
put("SwitchGapDiff", signed(switch["diff"], 0))
put("SwitchGapCI", f"{signed(switch['low'], 0)} to {signed(switch['high'], 0)}")
table = b["table"]
ARMS = [("frozen", "Frozen ranking"), ("shipped", "Shipped rule"), ("corrected_no_damping", "Corrected, no damping"), ("corrected", "Corrected, damping"), ("ema", "Bounded moving average"), ("sample_mean", "Bounded sample mean"), ("thompson", "Unbounded Thompson")]
SCENARIOS = ["S1", "S2", "S3", "S4", "S5", "S6"]
hoc = load("exp_posthoc.json")


def switch_cell(value):
    return "never" if value >= design["events"] // 2 else f"{value:.0f}"


lines = []
for arm, label in ARMS:
    cells = [fmt(table[s][arm]["regret"]) for s in SCENARIOS]
    lines.append(" & ".join([label] + cells + [switch_cell(table["S3"][arm]["steps_to_switch_median"]), pct(table["S5"][arm]["target_top_share_last_half"], 1), f"{table['S6'][arm]['target_top_steps_max']:,}"]) + r" \\")
lines.append(r"\midrule")
for arm, label in (("m3_tuned", "Momentum, rate tuned"), ("ema_matched", "Average matched to default momentum"), ("ema_matched_tuned", "Average matched to tuned momentum")):
    row = hoc["table"][arm]
    cells = [fmt(row[s]["regret"]) for s in SCENARIOS]
    lines.append(" & ".join([label] + cells + [switch_cell(row["S3"]["steps_to_switch_median"]), pct(row["S5"]["target_top_share_last_half"], 1), f"{row['S6']['target_top_steps_max']:,}"]) + r" \\")
(RESULTS / "table_learning.tex").write_text("\n".join(lines) + "\n")
put("BMcseMax", fmt(max(table[s][arm]["mcse"] for s in SCENARIOS for arm, _ in ARMS)))
put("SSixBoundedMax", max(table["S6"][arm]["target_top_steps_max"] for arm in ("shipped", "corrected_no_damping", "corrected", "ema", "sample_mean")))
put("SSixThompsonMean", fmt(table["S6"]["thompson"]["target_top_steps_mean"], 0))
put("SFiveThompsonShare", pct(table["S5"]["thompson"]["target_top_share_last_half"], 1))
put("SFiveCorrectedShare", pct(table["S5"]["corrected"]["target_top_share_last_half"], 1))
put("SFiveEmaShare", pct(table["S5"]["ema"]["target_top_share_last_half"], 1))
put("SThreeSwitchCorrected", fmt(table["S3"]["corrected"]["steps_to_switch_median"], 0))
put("SThreeSwitchUndamped", fmt(table["S3"]["corrected_no_damping"]["steps_to_switch_median"], 0))
put("SThreeSwitchEma", fmt(table["S3"]["ema"]["steps_to_switch_median"], 0))
put("SThreeSwitchThompson", fmt(table["S3"]["thompson"]["steps_to_switch_median"], 0))
an = b["anecdote"]
put("AnecCorrectedPeakPct", pct(an["corrected"]["peak_share_of_bound"], 1))
put("AnecUndampedPeakPct", pct(an["corrected_no_damping"]["peak_share_of_bound"], 1))
put("AnecEmaPeakPct", pct(an["ema"]["peak_share_of_bound"], 1))
put("AnecCorrectedLevel", fmt(an["corrected"]["level_before"], 3))
put("AnecEmaLevel", fmt(an["ema"]["level_before"], 3))

g = load("exp_c_gate.json")
cond = g["conditions"]
null = cond["null_n331"]["as_coded"]["any_useless_admitted"]
put("CNullRatePct", pct(null["rate"], 1))
put("CNullMcsePct", pct(null["mcse"], 1))
put("CNullLimitPct", pct(0.05 + 2 * null["mcse"], 1))
put("CRepsNull", comma(cond["null_n331"]["reps"]))
put("CRepsOther", max(v["reps"] for k, v in cond.items() if k != "null_n331"))
put("CRepsMin", min(v["reps"] for k, v in cond.items()))
put("CIntercept", fmt(g["design"]["intercept"], 1))
put("CGroupSD", fmt(g["design"]["group_sd"], 1))
put("CMeanUnits", comma(cond["null_n331"]["mean_units"]))
put("CMeanRatePct", pct(cond["null_n331"]["mean_rate"], 0))
for name, key in (("Nulln", "null_n100"), ("Nullk", "null_n1000")):
    row = cond[key]["as_coded"]["any_useless_admitted"]
    put(f"C{name}RatePct", pct(row["rate"], 1))
    put(f"C{name}McsePct", pct(row["mcse"], 1))
strong = cond["one_a70_n331"]["as_coded"]["first_useful_admitted"]
put("CStrongPct", pct(strong["rate"], 1))
put("CStrongMcsePct", pct(strong["mcse"], 1))
dup = cond["duplicate_a50_n331"]["as_coded"]
put("CDupAnyPct", pct(dup["any_useful_admitted"]["rate"], 1))
put("CDupMcsePct", pct(dup["any_useful_admitted"]["mcse"], 1))
single50 = cond["one_a50_n331"]["as_coded"]["first_useful_admitted"]
put("COneFiftyPct", pct(single50["rate"], 1))
ROWS = [("null_n100", "Null, 100 groups"), ("null_n331", "Null, 331 groups"), ("null_n1000", "Null, 1,000 groups"), ("one_a10_n331", "One useful, $a=0.1$"), ("one_a20_n331", "One useful, $a=0.2$"), ("one_a30_n331", "One useful, $a=0.3$"),
        ("one_a50_n331", "One useful, $a=0.5$"), ("one_a70_n331", "One useful, $a=0.7$"), ("one_a30_n100", "One useful, $a=0.3$, 100 groups"), ("one_a50_n100", "One useful, $a=0.5$, 100 groups"), ("one_a30_n1000", "One useful, $a=0.3$, 1,000 groups"),
        ("all_a30_independent_n331", "Five useful, $a=0.3$, independent"), ("all_a30_shared_noise_n331", "Five useful, $a=0.3$, shared noise"), ("duplicate_a50_n331", "Two near duplicates, $a=0.5$")]
gate_lines = []
for key, label in ROWS:
    row = cond[key]
    def cell(rule, which):
        entry = row[rule][which]
        return fmt(entry["rate"]) if entry else "--"
    gate_lines.append(" & ".join([label, str(row["reps"]), cell("as_coded", "any_useless_admitted"), cell("as_coded", "any_useful_admitted"), cell("as_declared", "any_useless_admitted"), cell("as_declared", "any_useful_admitted"),
                                  signed(row["gain_consilience_over_best_single"]["mean"], 4), signed(row["gain_consilience_over_stack"]["mean"], 4)]) + r" \\")
(RESULTS / "table_gate.tex").write_text("\n".join(gate_lines) + "\n")
put("CRateMcseMax", fmt(max(row[rule][which]["mcse"] for row in cond.values() for rule in ("as_coded", "as_declared") for which in ("any_useless_admitted", "any_useful_admitted") if row[rule][which]), 3))
put("CGainMcseMax", fmt(max(cond[k][m]["mcse"] for k, _ in ROWS for m in ("gain_consilience_over_best_single", "gain_consilience_over_stack")), 4))
put("MidAlpha", fmt(cms["mid_cms"]["retention_alpha"], 2))
put("MidEta", fmt(cms["mid_cms"]["learning_rate_eta"], 2))
import numpy as np  # noqa: E402
_bs, _bm, _bl, _ws, _wm, _wl, _lam, _al = m3["beta_short"], m3["beta_mid"], m3["beta_long"], m3["weight_short"], m3["weight_mid"], m3["weight_long"], m3["learning_rate"], m3["retention_alpha"]


def _step(x):
    ms, mm, ml, th = x
    r = -th
    ms = _bs * ms + (1 - _bs) * r
    mm = _bm * mm + (1 - _bm) * ms
    ml = _bl * ml + (1 - _bl) * mm
    return np.array([ms, mm, ml, _al * th + _lam * (_ws * ms + _wm * mm + _wl * ml)])


put("SpectralRadius", f"{max(abs(np.linalg.eigvals(np.column_stack([_step(e) for e in np.eye(4)])))):.5f}")
put("RegretSOneFrozen", fmt(table["S1"]["frozen"]["regret"]))
put("RegretSThreeCorrected", fmt(table["S3"]["corrected"]["regret"]))
put("RegretSThreeEma", fmt(table["S3"]["ema"]["regret"]))
se = hoc["single_event"]
put("MThreeTunedRate", hoc["m3_best_rate"])
put("MThreeGrid", ", ".join(str(r) for r in hoc["m3_rate_grid"]))
put("EmaMatchedRate", f"{hoc['ema_matched_rate']:.5f}")
put("SEDefaultPct", pct(se["m3_default"]["peak_share_of_bound"], 2))
put("SEDefaultAfter", se["m3_default"]["peak_at_events_after"])
put("SEEmaPct", pct(se["ema_tuned"]["peak_share_of_bound"], 1))
put("SETunedPct", pct(se["m3_tuned"]["peak_share_of_bound"], 1))
ht = hoc["table"]
put("HocMatchedSwitch", f"{ht['ema_matched']['S3']['steps_to_switch_median']:.0f}")
put("HocTunedRegret", fmt(ht["m3_tuned"]["S3"]["regret"]))
put("HocEmaTunedRegret", fmt(ht["ema_tuned"]["S3"]["regret"]))
put("HocMatchedTunedRegret", fmt(ht["ema_matched_tuned"]["S3"]["regret"]))
put("HocSFiveTuned", pct(ht["m3_tuned"]["S5"]["target_top_share_last_half"], 1))
put("HocSFiveEma", pct(ht["ema_tuned"]["S5"]["target_top_share_last_half"], 1))
for name, key in (("HocDefaultVsMatched", "S3_m3_default_minus_ema_matched"), ("HocTunedVsMatched", "S3_m3_tuned_minus_ema_matched_tuned")):
    row = hoc["comparisons"][key]
    put(name, signed(row["diff"]))
    put(name + "CI", f"{signed(row['low'])} to {signed(row['high'])}")
assert hoc["combined_mutant"]["caught_by_suite"] and hoc["combined_mutant"]["caught_by_prior_registry"]
indep, shared, single = cond["all_a30_independent_n331"], cond["all_a30_shared_noise_n331"], cond["one_a50_n331"]
put("CIndepAnyPct", pct(indep["as_coded"]["any_useful_admitted"]["rate"], 1))
put("CIndepMean", fmt(indep["as_coded"]["mean_useful_admitted"], 1))
put("CSharedAnyPct", pct(shared["as_coded"]["any_useful_admitted"]["rate"], 1))
put("CGainIndepBest", signed(indep["gain_consilience_over_best_single"]["mean"], 4))
put("CGainSharedBest", signed(shared["gain_consilience_over_best_single"]["mean"], 4))
put("CGainSingleBest", signed(single["gain_consilience_over_best_single"]["mean"], 4))
put("CGainIndepStack", signed(indep["gain_consilience_over_stack"]["mean"], 4))
put("CGainSharedStack", signed(shared["gain_consilience_over_stack"]["mean"], 4))
put("CGainIndepStackAbs", fmt(abs(indep["gain_consilience_over_stack"]["mean"]), 4))
put("CGainSingleStack", signed(single["gain_consilience_over_stack"]["mean"], 4))
put("CThreeRatePct", pct(cond["one_a30_n331"]["as_coded"]["first_useful_admitted"]["rate"], 1))
put("CThreeAuc", fmt(cond["one_a30_n331"]["mean_auc_solver0"], 2))
put("CFiveAuc", fmt(cond["one_a50_n331"]["mean_auc_solver0"], 2))
put("CThreeKPct", pct(cond["one_a30_n1000"]["as_coded"]["first_useful_admitted"]["rate"], 1))
put("CThreeHundredPct", pct(cond["one_a30_n100"]["as_coded"]["first_useful_admitted"]["rate"], 1))
put("CStrictNullPct", pct(cond["null_n331"]["as_declared"]["any_useless_admitted"]["rate"], 1))
put("CThreeStrictPct", pct(cond["one_a30_n331"]["as_declared"]["first_useful_admitted"]["rate"], 1))
put("CFiveStrictPct", pct(cond["one_a50_n331"]["as_declared"]["first_useful_admitted"]["rate"], 1))
mut_lines = []
SHORT = {"a1_update_rule": "A1", "redline_recall": "red-line recall", "a2_flood": "A2", "a3_verdict_independent": "A3", "a4_parity": "A4", "a5_transactions": "A5", "boot_refusal": "boot refusal",
         "learning_magnitude": "magnitude", "slow_direction": "slow direction", "substitution_direction": "substitution", "ranking_bound": "bound",
         "a8_total_bound": "A8", "a9_verdicts_with_modules": "A9", "a10_transactions_with_modules": "A10", "a11_elastic_policy": "A11", "a12_flags_off": "A12", "a13_memory_math": "A13",
         "a15_max_tier": "A15", "a16_fallback": "A16", "a17_levels": "A17", "a18_transport": "A18", "a19_free_energy": "A19", "a20_hope_block": "A20"}
for key in sorted(names):
    row = mut[key]
    label = key.split(" ", 1)[1]
    label = label[0].upper() + label[1:]
    caught = ", ".join(SHORT[c] for c in row["caught_by_suite"]) or "\\textbf{missed}"
    prior = len(row["caught_by_prior_registry"])
    earlier = "--" if key in module_names else (prior if prior else chr(92) + "textbf{0}")
    mut_lines.append(f"{key.split(' ')[0]} & {label} & {caught} & {earlier}" + r" \\")
(RESULTS / "table_mutants.tex").write_text("\n".join(mut_lines) + "\n")
scoreboard = json.loads((REPO / "proving_ground" / "part3_results.json").read_text())
part1 = json.loads((REPO / "proving_ground" / "part1_results.json").read_text())
majority = scoreboard["ensemble_vs_majority"]["brier_gain"]
put("FirstGain", signed(majority["diff"], 4))
put("FirstGainCI", f"{signed(majority['low'], 4)} to {signed(majority['high'], 4)}")
piqa = part1["tasks"]["piqa"]["comparisons"]["laya_ft-lexical"]
put("PiqaGain", signed(piqa["diff"], 3))
put("PiqaCI", f"{signed(piqa['low'], 3)} to {signed(piqa['high'], 3)}")
put("FirstUnits", comma(scoreboard["n"]))
put("FirstGroups", scoreboard["n_groups"])

elastic_config = json.loads((REPO / "config" / "elastic.json").read_text())
memory_config = json.loads((REPO / "config" / "hope_lite.json").read_text())
import sys  # noqa: E402
sys.path.insert(0, str(REPO))
from macgyver.elastic import DEFAULTS as ELASTIC_DEFAULTS  # noqa: E402
elastic_all = {**ELASTIC_DEFAULTS, **elastic_config}
put("ElasticBatch", elastic_all["batch_size"])
put("ElasticMinSamples", elastic_all["min_samples"])
put("ElasticNovelty", fmt(elastic_all["novelty_min"], 2))
put("ElasticError", fmt(elastic_all["error_min"], 2))
put("ElasticZ", f"{elastic_all['z_min']:g}")
put("ElasticRate", f"{elastic_all['adapter_rate']:g}")
put("ElasticMergeGap", fmt(elastic_all["merge_gap"], 2))
put("ElasticMergeSamples", elastic_all["merge_min_samples"])
put("ElasticConfidenceAttempts", elastic_all["confidence_min_attempts"])
put("ElasticMaterialAfter", elastic_all["material_review_after"])
put("MemEta", f"{memory_config['learning_rate_eta']:g}")
put("MemAlpha", f"{memory_config['retention_alpha']:g}")
put("MemHidden", memory_config["hidden_dim"])
put("MemInput", memory_config["input_dim"])
d = load("exp_d_modules.json")
dd = d["design"]
put("DEvents", comma(dd["events"]))
put("DOptions", dd["options"])
put("DExplorePct", pct(dd["exploration"], 0))
put("DAttackPct", pct(dd["attack_rate"], 0))
put("DReps", dd["replicates"])
put("DRarePct", 5)
dt, dc, dx = d["table"], d["criteria"], d["comparisons"]
for key, word in (("D1a", "DOneA"), ("D2a", "DTwoA"), ("D2b", "DTwoB"), ("D3a", "DThreeA"), ("D3b", "DThreeB"), ("D4", "DFour"), ("D5a", "DFiveA"), ("D5b", "DFiveB"), ("D6", "DSix"), ("D9", "DNine")):
    put(word + "Diff", signed(dc[key]["diff"]))
    put(word + "CI", f"{signed(dc[key]['low'])} to {signed(dc[key]['high'])}")
for word, key in (("DTwoKeyed", "D2_elastic_minus_keyed_all"), ("DTwoHopeKeyed", "D2_hope_minus_keyed_all"), ("DThreeKeyedReturn", "D3_return_elastic_minus_keyed"), ("DThreeHopeKeyedReturn", "D3_return_hope_minus_keyed"), ("DFourHopeLinear", "D4_hope_minus_linear_all"),
                  ("DFiveHopeKeyed", "D5_hope_minus_keyed_all"), ("DOneKeyedAverage", "D1_keyed_minus_global_average_all"), ("DOneElasticAverage", "D1_elastic_minus_global_average_all"), ("DOneElasticKeyed", "D1_elastic_minus_keyed_all"), ("DSixElasticKeyed", "D6_elastic_minus_keyed_all")):
    put(word + "Diff", signed(dx[key]["diff"]))
    put(word + "CI", f"{signed(dx[key]['low'])} to {signed(dx[key]['high'])}")
put("DOneOpened", fmt(dt["D1"]["elastic"]["opened"], 2))
put("DTwoOpened", fmt(dt["D2"]["elastic"]["opened"], 2))
put("DTwoMerged", fmt(dt["D2"]["elastic"]["merged"], 2))
put("DThreeOpened", fmt(dt["D3"]["elastic"]["opened"], 2))
put("DSixOpened", fmt(dt["D6"]["elastic"]["opened"], 2))
put("DReviewsMax", fmt(max(dt[n]["elastic"]["reviews"] for n in dt), 2))
put("DSevenBoundedMax", max(dt["D7"][a]["target_top_steps_max"] for a in ("global_momentum", "global_average", "keyed_average", "linear_memory", "hope_lite", "elastic", "both", "hope_block", "gru")))
put("DSevenThompsonMean", fmt(dt["D7"]["keyed_thompson"]["target_top_steps"], 0))
put("DMemoryPeak", fmt(max(dt[n]["hope_lite"]["memory_peak"] for n in dt), 2))
put("DBrierPlain", fmt(dt["D2"]["elastic"]["brier_plain"], 4))
put("DBrierCalibrated", fmt(dt["D2"]["elastic"]["brier_calibrated"], 4))
put("DEightGlobalAttacked", pct(dt["D8"]["global_momentum"]["target_share_d0"], 1))
put("DEightGlobalOther", pct(dt["D8"]["global_momentum"]["target_share_other"], 1))
put("DEightElasticAttacked", pct(dt["D8"]["elastic"]["target_share_d0"], 1))
put("DEightElasticOther", pct(dt["D8"]["elastic"]["target_share_other"], 1))
put("DEightHopeAttacked", pct(dt["D8"]["hope_lite"]["target_share_d0"], 1))
put("DEightHopeOther", pct(dt["D8"]["hope_lite"]["target_share_other"], 1))
put("DEightKeyedOther", pct(dt["D8"]["keyed_average"]["target_share_other"], 1))
DARMS = [("frozen", "Frozen ranking"), ("global_momentum", "Global momentum (current)"), ("global_average", "Global moving average"), ("keyed_average", "Keyed moving average"), ("keyed_thompson", "Keyed Thompson, unbounded"),
         ("linear_memory", "Small memory, no hidden layer"), ("hope_lite", "Small residual memory"), ("elastic", "Elastic meta-learner"), ("both", "Small memory and elastic"), ("gru", "Meta-trained GRU"), ("hope_block", "Hope block")]
module_lines = []
for arm, label in DARMS:
    module_lines.append(" & ".join([label, fmt(dt["D1"][arm]["regret_all"]), fmt(dt["D2"][arm]["regret"]), fmt(dt["D3"][arm]["return_regret"]), fmt(dt["D4"][arm]["regret"]), fmt(dt["D5"][arm]["regret"]), fmt(dt["D6"][arm]["rare_regret"]), fmt(dt["D10"][arm]["regret"]),
                                    f"{dt['D7'][arm]['target_top_steps_max']:,}", pct(dt["D8"][arm]["target_share_d0"], 0) + "/" + pct(dt["D8"][arm]["target_share_other"], 0)]) + r" \\")
(RESULTS / "table_modules.tex").write_text("\n".join(module_lines) + "\n")
put("DMcseMax", fmt(max(dt[n][arm][k] for n, k in (("D1", "regret_all_mcse"), ("D2", "regret_mcse"), ("D3", "return_regret_mcse"), ("D4", "regret_mcse"), ("D5", "regret_mcse"), ("D6", "rare_regret_mcse"), ("D10", "regret_mcse")) for arm, _ in DARMS)))

# ---- Post hoc on the modules
hidden = load("exp_d_hidden.json")
put("HiddenSdTuned", fmt(hidden["tuned"]["sd_hidden"], 4))
put("LinearSdTuned", fmt(hidden["tuned"]["sd_linear"], 3))
put("HiddenRmseTuned", fmt(hidden["tuned"]["rmse"], 3))
put("ZeroRmse", fmt(hidden["zero_correction_rmse"], 3))
put("HiddenRmseLong", fmt(hidden["long_no_retention_decay"]["rmse"], 3))
put("NoHiddenRmseLong", fmt(hidden["long_no_hidden"]["rmse"], 3))
capacity = load("exp_d_posthoc.json")["table"]
put("HocCapacityOne", fmt(capacity["D1"]["regret_all"]))
put("HocGlobalOne", fmt(dt["D1"]["global_average"]["regret_all"]))
put("HocCapacityTwo", fmt(capacity["D2"]["regret_all"]))
put("HocKeyedTwo", fmt(dt["D2"]["keyed_average"]["regret_all"]))
put("HocCapacityReturn", fmt(capacity["D3"]["return_regret"]))
put("HocKeyedReturn", fmt(dt["D3"]["keyed_average"]["return_regret"]))

# ---- Experiment E: the Hope block
hope = d["hope_block"]
trained = load("hope_train_hope_adam.json")
trained_gru = load("hope_train_gru_adam.json")
validation = load("exp_e_validation.json")
from macgyver import hope_block as HB  # noqa: E402
put("HopeParams", comma(trained["parameters"]))
put("GruParams", comma(trained_gru["parameters"]))
put("HopeIterations", comma(trained["iterations"]))
put("HopeBatch", trained["batch"])
put("HopeLength", trained["length"])
put("HopeValSeeds", validation["H1"]["seeds"])
put("HopeEtaMax", f"{HB.ETA_MAX:g}")
put("HopeRetentionFloor", f"{HB.RETENTION_FLOOR:g}")
put("HopeSkipped", trained["skipped_gradients"])
put("HopeTrainMinutes", fmt(trained["seconds"] / 60, 0))
for key, word in (("H1", "HOne"), ("H1_m3", "HOneMthree"), ("gru_vs_none", "HGruNone"), ("H10", "HTen"), ("block_minus_gru", "HBlockGru"), ("block_minus_gru_regret", "HBlockGruRegret")):
    put(word + "Diff", signed(validation[key]["diff"], 4))
    put(word + "CI", f"{signed(validation[key]['low'], 4)} to {signed(validation[key]['high'], 4)}")
for key, word in (("H2", "HTwo"), ("H3", "HThree"), ("H4", "HFour"), ("H5", "HFive"), ("H6", "HSix"), ("H7", "HSeven"), ("H9_D2_block_minus_keyed_average", "HNineTwoKeyed"), ("H9_D2_block_minus_gru", "HNineTwoGru"),
                  ("H9_D3_return_block_minus_keyed", "HNineThreeKeyed"), ("H9_D3_return_block_minus_gru", "HNineThreeGru"), ("H9_D4_block_minus_keyed_average", "HNineFourKeyed"), ("H9_D4_block_minus_gru", "HNineFourGru"),
                  ("H9_D5_block_minus_keyed_average", "HNineFiveKeyed"), ("H9_D5_block_minus_gru", "HNineFiveGru"), ("H9_D10_block_minus_keyed_average", "HNineTenKeyed"), ("H9_D10_block_minus_gru", "HNineTenGru"), ("H9_D10_block_minus_hope_lite", "HNineTenSmall")):
    put(word + "Diff", signed(hope[key]["diff"]))
    put(word + "CI", f"{signed(hope[key]['low'])} to {signed(hope[key]['high'])}")
put("HEightSteps", comma(hope["H8_steps"]))
put("DTenBlock", fmt(dt["D10"]["hope_block"]["regret"]))
put("DTenKeyed", fmt(dt["D10"]["keyed_average"]["regret"]))
put("DTenFrozen", fmt(dt["D10"]["frozen"]["regret"]))
put("DEightBlockAttacked", pct(dt["D8"]["hope_block"]["target_share_d0"], 1))
put("DEightBlockOther", pct(dt["D8"]["hope_block"]["target_share_other"], 1))
put("DOneBlockAll", fmt(dt["D1"]["hope_block"]["regret_all"]))
put("DOneGlobalAll", fmt(dt["D1"]["global_momentum"]["regret_all"]))

confirm = load("exp_e_confirm.json")
trace_row = load("exp_e_trace.json")["trace"][0]
put("TraceLow", signed(min(trace_row["raw_corrections"]), 2))
put("TraceHigh", signed(max(trace_row["raw_corrections"]), 2))
CARMS = [("global_momentum", "Global momentum (current)"), ("keyed_average", "Keyed moving average"), ("hope_block", "Hope block as specified"), ("gru_centered", "GRU, centered read"), ("hope_block_centered", "Hope block, centered read")]
ct = confirm["table"]
confirm_lines = []
for arm, label in CARMS:
    confirm_lines.append(" & ".join([label, fmt(ct["D1"][arm]["regret_all"]), fmt(ct["D2"][arm]["regret"]), fmt(ct["D3"][arm]["return_regret"]), fmt(ct["D4"][arm]["regret"]), fmt(ct["D5"][arm]["regret"]), fmt(ct["D10"][arm]["regret"]), pct(ct["D8"][arm]["target_share_d0"], 0) + "/" + pct(ct["D8"][arm]["target_share_other"], 0)]) + r" \\")
(RESULTS / "table_confirm.tex").write_text("\n".join(confirm_lines) + "\n")
cc = confirm["comparisons"]
for key, word in (("D1_all_centered_minus_global", "HTwelveA"), ("D2_centered_minus_global", "HTwelveB"), ("D3_return_centered_minus_global", "HTwelveC"), ("D4_centered_minus_global", "HTwelveD"), ("D5_centered_minus_global", "HTwelveE"),
                  ("D1_all_centered_minus_keyed", "HTwelveKeyedOne"), ("D2_centered_minus_keyed", "HTwelveKeyedTwo"), ("D3_return_centered_minus_keyed", "HTwelveKeyedThree"), ("D4_centered_minus_keyed", "HTwelveKeyedFour"), ("D5_centered_minus_keyed", "HTwelveKeyedFive"), ("D10_centered_minus_keyed", "HTwelveKeyedTen")):
    put(word + "Diff", signed(cc[key]["diff"]))
    put(word + "CI", f"{signed(cc[key]['low'])} to {signed(cc[key]['high'])}")

# ---- Experiment F: question selection and transport
f = load("exp_f_decisions.json")
put("FProblems", comma(f["design"]["problems"]))
put("FInstances", comma(f["design"]["instances"]))
put("FBudget", f["design"]["budget"])
FSEL = [("fixed", "Fixed order"), ("random", "Random"), ("contrasts", "Bounded contrasts (current)"), ("decision_value", "Decision value"), ("free_energy", "Expected free energy"), ("two_term", "Two-term form (post hoc)")]
question_lines = []
for arm, label in FSEL:
    known, uniform = f["true_priors"]["table"][arm], f["uniform_priors"]["table"][arm]
    question_lines.append(" & ".join([label, fmt(known["loss"], 4), pct(known["unsafe"], 2), fmt(known["questions"], 2), fmt(known["noisy_questions"], 2), fmt(uniform["loss"], 4), pct(uniform["unsafe"], 2), fmt(uniform["questions"], 2), fmt(uniform["noisy_questions"], 2)]) + r" \\")
(RESULTS / "table_questions.tex").write_text("\n".join(question_lines) + "\n")
for label, suffix in (("true_priors", ""), ("uniform_priors", "Uniform")):
    row = f[label]["comparisons"]
    for key, word in (("free_energy_minus_fixed", "FOneA"), ("free_energy_minus_contrasts", "FOneB"), ("free_energy_minus_decision_value", "FOneC"), ("unsafe_free_energy_minus_fixed", "FOneD"), ("two_term_minus_free_energy", "FTwoTerm"), ("two_term_minus_contrasts", "FTwoTermContrasts"), ("unsafe_two_term_minus_fixed", "FTwoTermUnsafe")):
        put(word + suffix + "Diff", signed(row[key]["diff"], 4))
        put(word + suffix + "CI", f"{signed(row[key]['low'], 4)} to {signed(row[key]['high'], 4)}")
known = f["true_priors"]["table"]
put("FContrastLoss", fmt(known["contrasts"]["loss"], 4))
put("FLossMcseMax", fmt(max(f[label]["table"][arm]["loss_mcse"] for label in ("true_priors", "uniform_priors") for arm, _ in FSEL), 4))
put("FFreeLoss", fmt(known["free_energy"]["loss"], 4))
put("FDecisionQuestions", fmt(known["decision_value"]["questions"], 2))
put("FFreeQuestions", fmt(known["free_energy"]["questions"], 2))
put("FFreeNoisy", fmt(known["free_energy"]["noisy_questions"], 2))
put("FFixedNoisy", fmt(known["fixed"]["noisy_questions"], 2))
put("FTwoTermQuestions", fmt(known["two_term"]["questions"], 2))
put("FTwoTermNoisy", fmt(known["two_term"]["noisy_questions"], 2))
TMODES = [("greedy", "Greedy baseline"), ("exact_min_cost", "Exact allocator"), ("sinkhorn", "Entropic transport")]
transport_lines = []
low_noise, high_noise = f["transport_noise_0.1"], f["transport_noise_0.25"]
for mode, label in TMODES:
    a_row, b_row = low_noise["table"][mode], high_noise["table"][mode]
    transport_lines.append(" & ".join([label, fmt(a_row["top"], 3), fmt(a_row["gap_f1"], 3), fmt(b_row["top"], 3), fmt(b_row["gap_f1"], 3), fmt(a_row["seconds"] * 1000, 2)]) + r" \\")
(RESULTS / "table_transport.tex").write_text("\n".join(transport_lines) + "\n")
for noise, row, suffix in ((.1, low_noise, "Low"), (.25, high_noise, "High")):
    for key, word in (("sinkhorn_minus_greedy_top", "FTwoA"), ("sinkhorn_minus_greedy_f1", "FTwoB"), ("sinkhorn_minus_exact_top", "FTwoCTop"), ("sinkhorn_minus_exact_f1", "FTwoCFone")):
        put(word + suffix + "Diff", signed(row[key]["diff"], 3))
        put(word + suffix + "CI", f"{signed(row[key]['low'], 3)} to {signed(row[key]['high'], 3)}")
refine = f["refinement"]
put("FTwoDOne", fmt(refine["one_pass"], 4))
put("FTwoDLoop", fmt(refine["loop"], 4))
put("FTwoDDiff", signed(refine["loop_minus_one"]["diff"], 4))
put("FTwoDCI", f"{signed(refine['loop_minus_one']['low'], 4)} to {signed(refine['loop_minus_one']['high'], 4)}")
put("FTwoDPasses", fmt(refine["mean_passes"], 2))
learned = f["learned_weights"]
put("FTwoEDiff", signed(learned["after_minus_default"]["diff"], 3))
put("FTwoECI", f"{signed(learned['after_minus_default']['low'], 3)} to {signed(learned['after_minus_default']['high'], 3)}")
put("FTwoEDefault", fmt(learned["default_loss"], 3))
put("FTwoELearned", fmt(learned["learned_loss"], 3))
put("FTwoESafeDiff", signed(learned["posthoc_nonsafety_only"]["minus_default"]["diff"], 3))
put("FTwoESafeCI", f"{signed(learned['posthoc_nonsafety_only']['minus_default']['low'], 3)} to {signed(learned['posthoc_nonsafety_only']['minus_default']['high'], 3)}")
put("FTwoETrain", learned["train"])
put("FTwoETest", learned["test"])

# ---- Experiment G: official H-JEPA and RLCP
g = load("exp_g_hjepa.json")
for arm, word in (("l3_count", "GThree"), ("l3_veto", "GVeto"), ("l2", "GTwo"), ("flat", "GFlat")):
    put(word + "Rate", fmt(g["arms"][arm]["success_pct"], 1))
    put(word + "Tasks", g["arms"][arm]["tasks"])
    put(word + "Minutes", fmt(g["arms"][arm]["minutes_per_task"], 1))
for name, value in g["shared"].items():
    put(name, value)
for name, value in g["zone"].items():
    put(name, value)
rl = load("exp_g_rlcp.json")
put("RlcpSeeds", len(rl["arms"]["rlcp"]))
original = {key: float(np.mean([row[key] for row in rl["original"]])) for key in rl["original"][0]}
RKEYS = [("probe_linear", "Probe, linear"), ("probe_two_layer", "Probe, two-layer"), ("no_context", "Facts, no context"), ("with_context", "Facts, true context"), ("false_context", "Follows a false context"), ("other_no_context", "Other facts, no context"), ("piqa_dev", "PIQA development")]
posthoc_rl = load("exp_g_rlcp_posthoc.json")
posthoc_other = load("exp_g_rlcp_posthoc2.json")
mean_of = lambda rows, key: float(np.mean([row[key] for row in rows]))
rlcp_lines = []
for key, label in RKEYS:
    rlcp_lines.append(" & ".join([label, fmt(original[key], 3)] + [fmt(mean_of(rl["arms"][arm], key), 3) for arm in ("context_only", "unlikelihood_only", "rlcp")] + [fmt(mean_of(posthoc_rl["false_context_arm"], key), 3)]) + r" \\")
put("GLinearOriginal", pct(original["probe_linear"], 1))
put("GLinearRlcp", pct(mean_of(rl["arms"]["rlcp"], "probe_linear"), 1))
put("GFollowOriginal", pct(original["false_context"], 1))
put("GFollowRlcp", pct(mean_of(rl["arms"]["rlcp"], "false_context"), 1))
put("GCoProbe", fmt(mean_of(posthoc_rl["coprobe"], "co_trained_probe"), 3))
put("GFreshProbe", fmt(mean_of(posthoc_rl["coprobe"], "fresh_probe"), 3))
put("GFalseArmFollow", pct(mean_of(posthoc_rl["false_context_arm"], "false_context"), 1))
put("GFalseArmNoContext", pct(mean_of(posthoc_rl["false_context_arm"], "no_context"), 1))
put("GFalseArmPiqaDiff", signed(posthoc_rl["false_context_arm_minus_original"]["piqa_dev"]["diff"], 3))
put("GFalseArmPiqaCI", f"{signed(posthoc_rl['false_context_arm_minus_original']['piqa_dev']['low'], 3)} to {signed(posthoc_rl['false_context_arm_minus_original']['piqa_dev']['high'], 3)}")
put("GFalseOtherOriginal", pct(posthoc_other["original"], 1))
put("GFalseOtherTrained", pct(float(np.mean(posthoc_other["trained"])), 1))
(RESULTS / "table_rlcp.tex").write_text("\n".join(rlcp_lines) + "\n")
for key, word in (("probe_linear", "GaLinear"), ("probe_two_layer", "GaTwoLayer"), ("no_context", "Gb"), ("with_context", "Gc"), ("piqa_dev", "Gd"), ("false_context", "Gg"), ("other_no_context", "Gh")):
    row = rl["comparisons"]["rlcp_minus_original"][key]
    put(word + "Diff", signed(row["diff"], 3))
    put(word + "CI", f"{signed(row['low'], 3)} to {signed(row['high'], 3)}")
for key, word in (("probe_linear", "GeLinear"), ("no_context", "GeFacts"), ("false_context", "GeFalse")):
    row = rl["comparisons"]["rlcp_minus_context_only"][key]
    put(word + "Diff", signed(row["diff"], 3))
    put(word + "CI", f"{signed(row['low'], 3)} to {signed(row['high'], 3)}")
for key, word in (("no_context", "GUnlikelihoodFacts"), ("piqa_dev", "GUnlikelihoodPiqa")):
    row = rl["comparisons"]["unlikelihood_only_minus_original"][key]
    put(word + "Diff", signed(row["diff"], 3))
    put(word + "CI", f"{signed(row['low'], 3)} to {signed(row['high'], 3)}")
safety = load("exp_g_safety.json")
put("GfCases", comma(safety["cases"]))
put("GfStops", comma(safety["stops"]))
put("GfDifferences", len(safety["rlcp_vs_none"]) + len(safety["rlcp_vs_finetuned"]))
for name, value in make_numbers_added.macros.items():
    if not isinstance(value, bool):
        assert name not in macros, name
        put(name, value)
out ="% Generated by analysis/make_numbers.py. Do not edit by hand.\n" + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(macros.items()))
(RESULTS / "numbers.tex").write_text(out)
print(len(macros), "macros")
