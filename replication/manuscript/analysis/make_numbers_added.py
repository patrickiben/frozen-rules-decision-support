"""The numbers the 2026-11-02 harness run added, generated from result files, never typed (rule 8). make_numbers.py imports this module and folds
`macros` into results/numbers.tex; run directly, it rewrites the harness record harness/PROPOSED_numbers_added_2026-11-02.tex.
Run analysis/g2_mcse_audit.py first. A missing result file leaves its macros out, and the build then fails on an undefined macro, on purpose."""
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
macros = {}


def load(name):
    path = RESULTS / name
    return json.loads(path.read_text()) if path.exists() else None


def signed(value, digits=3):
    text = f"{value:+.{digits}f}"
    return text.replace("-", "$-$").replace("+", "$+$")


def ci(row, digits=3):
    return f"{signed(row['low'], digits)} to {signed(row['high'], digits)}"


def wilson(k, n, z=1.959964):
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


audit = load("g2_mcse_audit.json")
macros.update(audit["macros"])

adjudicated = load("g8_mutants_adjudicated.json")
if adjudicated:
    held, core = adjudicated["g8_mutants_heldout.json"], adjudicated["g8_mutants_safety_core.json"]
    low, high = wilson(held["caught_by_suite"], held["total"])
    macros.update(AddHeldoutTotal=held["total"], AddHeldoutSuite=held["caught_by_suite"], AddHeldoutEither=held["caught_by_suite_or_registry"], AddHeldoutSuiteLow=f"{100 * low:.0f}", AddHeldoutSuiteHigh=f"{100 * high:.0f}",
                  AddHeldoutBehavioral=held["caught_of_behavioral"][1], AddHeldoutReal=held["uncaught_by_verdict"].get("real", 0), AddCoreSites=core["total"], AddCoreSuite=core["caught_by_suite"], AddCoreEither=core["caught_by_suite_or_registry"],
                  AddCoreBehavioral=core["caught_of_behavioral"][1], AddCoreReal=core["uncaught_by_verdict"].get("real", 0), AddCoreLimits=sum(r["verdict"] == "real" and "constraints" in r["file"] for r in core["rows"]),
                  AddCoreReflex=sum(r["verdict"] == "real" and "reflex" in r["file"] for r in core["rows"]))

extra = load("g8_extra_checks.json")
if extra:
    macros.update(AddFamiliesInputs=f"{extra['families']['inputs']:,}", AddAnsweredInputs=f"{extra['answered']['inputs']:,}", AddAnsweredApplied=extra["answered"]["answers_on_a_matching_problem"], AddAnsweredBlocking=f"{extra['answered']['blocking']:,}")
    zero = extra["transport_zero_noise_top"]
    macros.update(AddZeroGreedy=f"{zero['greedy']:.3f}", AddZeroExact=f"{zero['exact_min_cost']:.3f}", AddZeroTransport=f"{zero['sinkhorn']:.3f}")
    base = extra["question_scale"]["1"]["free_energy_minus"]
    for other, word in (("fixed", "Fixed"), ("contrasts", "Contrasts"), ("decision_value", "Value")):
        macros[f"AddFriction{word}Diff"] = signed(base[other]["loss_plus_friction"]["diff"], 4)
        macros[f"AddFriction{word}CI"] = ci(base[other]["loss_plus_friction"], 4)
    lowest = extra["question_scale"]["0.0333"]["free_energy_minus"]
    macros.update(AddScaleLowFixedDiff=signed(lowest["fixed"]["loss"]["diff"], 4), AddScaleLowFixedCI=ci(lowest["fixed"]["loss"], 4), AddScaleLowContrastsDiff=signed(lowest["contrasts"]["loss"]["diff"], 4), AddScaleLowContrastsCI=ci(lowest["contrasts"]["loss"], 4))

probe = load("g8_false_context_probe.json")
if probe:
    arm, original = probe["arm_mean"], probe["original"]
    negated = [row["target_negated"] for row in probe["arm"]]
    macros.update(AddFalseRows=probe["rows_per_cell"], AddFalseIrrelevantTrue=f"{100 * arm['target_irrelevant_true']:.1f}", AddFalseIrrelevantTrueOrig=f"{100 * original['target_irrelevant_true']:.1f}",
                  AddFalseIrrelevant=f"{100 * arm['target_irrelevant']:.1f}", AddFalseReworded=f"{100 * arm['target_reworded']:.1f}", AddFalseNegated=f"{100 * arm['target_negated']:.1f}", AddFalseNegatedOrig=f"{100 * original['target_negated']:.1f}",
                  AddFalseNegatedMin=f"{100 * min(negated):.1f}", AddFalseNegatedMax=f"{100 * max(negated):.1f}", AddFalseSeeds=len(probe["arm"]))

layers = load("g8_rlcp_layer20.json")
if layers:
    for layer, word in (("20", "Twenty"), ("23", "TwentyThree")):
        rows = layers["layers"][layer]
        diff = rows["rlcp_minus_original"]
        means = {key: float(np.mean([row[key] for row in rows["rlcp"]])) for key in rows["rlcp"][0]}
        macros.update({f"AddLayer{word}NoContext": f"{100 * means['no_context']:.1f}", f"AddLayer{word}WithContext": f"{100 * means['with_context']:.1f}", f"AddLayer{word}Piqa": signed(diff["piqa_dev"]["diff"]), f"AddLayer{word}PiqaCI": ci(diff["piqa_dev"]),
                       f"AddLayer{word}ProbeDiff": signed(diff["probe_linear"]["diff"]), f"AddLayer{word}ProbeCI": ci(diff["probe_linear"]), f"AddLayer{word}NoContextDiff": signed(diff["no_context"]["diff"]), f"AddLayer{word}NoContextCI": ci(diff["no_context"])})

m3 = [load(f"g4_seed_redraw/g8_m3_literal_lr{lr}_validation.json") for lr in (0.0001, 1e-05)]
if all(m3):
    macros.update(AddMThreeLitHigh=signed(m3[0]["loss_minus_baseline"]["diff"], 3), AddMThreeLitLow=signed(m3[1]["loss_minus_baseline"]["diff"], 3))

repeat = load("exp_g_hjepa_g1_repeat_l3_count.json")
count = load("exp_g_hjepa_l3_seed42_count.json")
if repeat and count:
    a, b = [bool(x) for x in count["episode_successes"]], [bool(x) for x in repeat["episode_successes"]]
    macros.update(AddRepeatWins=sum(b), AddRepeatTasks=len(b), AddRepeatFlips=sum(x != y for x, y in zip(a, b)))

first = load("g2_f2d_fixed_count.json")
if first:
    macros["AddFTwoDFirst"] = signed(first["refinement"]["loop_minus_one"]["diff"], 4)

modules = load("exp_d_modules.json")
macros["AddDTenThompson"] = f"{modules['table']['D10']['keyed_thompson']['regret']:.3f}"
macros["AddDTwoMomentum"] = f"{modules['table']['D2']['global_momentum']['regret']:.3f}"
macros["AddDTwoAverage"] = f"{modules['table']['D2']['global_average']['regret']:.3f}"

bins = load("g8_keyed_bins.json")
if bins and "confirm_table_mcse" in bins:
    regret_keys = ("regret", "regret_all", "return_regret")
    macros["AddConfirmMcseMax"] = f"{max(v for name in bins['confirm_table_mcse'].values() for arm in name.values() for key, v in arm.items() if key in regret_keys):.3f}"

# ---- Added after the overnight runs: G4 redraws, the GRU sweep, name-code salts, keyed bins, and the clean-clone timings.
summary = load("g4_seed_redraw/summary.json")
if summary:
    rows = {row["cell"]: row for row in summary["rows"]}
    draws = len(summary["draws"])
    passes = lambda label: sum(v == "pass" for v in rows[label]["verdicts"].values())
    wins = lambda prefix: sum(v == "win" for label, row in rows.items() if label.startswith(prefix) for v in row["verdicts"].values())
    cells = lambda prefix: sum(1 for label, row in rows.items() if label.startswith(prefix) for _ in row["verdicts"])
    h7 = list(rows["H7 block minus current, D1 all"]["values"].values())
    h12e = list(rows["H12e centered minus current, D5"]["values"].values())
    macros.update(AddDraws=draws, AddHThreePasses=passes("H3 block minus current, D3 return"), AddHSixPasses=passes("H6 block minus small memory, D5"), AddHTwelveEPasses=passes("H12e centered minus current, D5"),
                  AddHSevenLow=signed(min(h7)), AddHSevenHigh=signed(max(h7)), AddHTwelveELow=signed(min(h12e)), AddHTwelveEHigh=signed(max(h12e)),
                  AddGruWins=wins("H9 block minus GRU"), AddGruCells=cells("H9 block minus GRU"), AddGruCenteredWins=wins("H12h"), AddGruCenteredCells=cells("H12h"),
                  AddHTwelveAtoDAll=all(passes(label) == draws for label in rows if label[:5] in ("H12a ", "H12b ", "H12c ", "H12d ")))
    four = [rows["H12g centered minus keyed, D4"]["verdicts"][d] for d in summary["draws"]]
    salts = load("g4_seed_redraw/summary_salts.json") or {}
    four += [cells_["H12g centered minus keyed, D4"]["verdict"] for cells_ in salts.values()]
    macros.update(AddKeyedFourWins=sum(v == "win" for v in four), AddKeyedFourRealizations=len(four), AddSalts=len(salts))
sweep = load("g4_seed_redraw/gru_sweep_validation.json")
if sweep:
    macros["AddGruConfigs"] = len(sweep["mean_loss"])
bins = load("g8_keyed_bins.json")
if bins:
    d4 = bins["means"]["D4"]
    best = min(v for by_rate in d4.values() for v in by_rate.values())
    macros.update(AddKeyedBestDFour=f"{best:.3f}", AddBlockDFour=f"{json.loads((RESULTS / 'exp_e_confirm.json').read_text())['table']['D4']['hope_block_centered']['regret']:.3f}")
clone = ROOT / "harness" / "g1" / "clone_exp_a_invariants.json"
if clone.exists():
    p99 = json.loads(clone.read_text())["a15_max_tier"]["p99_seconds"]
    macros.update(AddCloneReflexMs=f"{p99['reflex'] * 1000:.1f}", AddCloneCoreMs=f"{p99['core'] * 1000:.1f}", AddCloneMaxMs=f"{p99['max'] * 1000:.0f}")
    times = [line.split("&")[-1].replace("\\\\", "").strip() for line in (ROOT / "harness" / "g1" / "clone_table_transport.tex").read_text().splitlines() if line.strip()]
    macros.update(AddCloneGreedyMs=times[0], AddCloneExactMs=times[1], AddCloneTransportMs=times[2])
WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}
for name in ("AddDraws", "AddHTwelveEPasses", "AddHThreePasses", "AddHSixPasses", "AddSalts", "AddKeyedFourWins", "AddKeyedFourRealizations", "AddGruConfigs", "AddVetoLostNoBlock", "AddRepeatFlips"):
    if name in macros and macros[name] in WORDS:
        macros[name + "Word"] = WORDS[macros[name]]
if __name__ == "__main__":
    lines = ["% Generated by analysis/make_numbers_added.py from result files. Added by the 2026-11-02 harness run; used only by the PROPOSED manuscript. Do not edit by hand."]
    lines += [f"\\newcommand{{\\{name}}}{{{value}}}" for name, value in sorted(macros.items()) if not isinstance(value, bool)]
    (ROOT / "harness" / "PROPOSED_numbers_added_2026-11-02.tex").write_text("\n".join(lines) + "\n")
    print(len(macros), "macros", {k: macros[k] for k in ("AddHThreePasses", "AddHSixPasses", "AddHTwelveEPasses", "AddGruWins", "AddGruCells", "AddGruCenteredWins", "AddKeyedFourWins", "AddKeyedFourRealizations", "AddKeyedBestDFour", "AddBlockDFour", "AddCloneCoreMs", "AddHTwelveAtoDAll") if k in macros})
