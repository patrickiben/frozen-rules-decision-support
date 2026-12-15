"""G2: every simulation estimate carries an MCSE. Computes the ones the paper does not state, from the same result files, and writes
results/g2_mcse_audit.json plus harness/PROPOSED_numbers_added_2026-11-02.tex. Reads results only and touches none of them."""
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def load(name):
    return json.loads((RESULTS / name).read_text())


def wilson(k, n, z=1.959964):
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def binomial_se(p, n):
    return math.sqrt(p * (1 - p) / n)


def mcnemar_exact(b, c):
    n = b + c
    tail = sum(math.comb(n, i) for i in range(0, min(b, c) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


report = {}
macros = {}

# Table of question selection: rates are means of a binary or count per problem.
f = load("exp_f_decisions.json")
n_problems = f["design"]["problems"]
unsafe = [f[label]["table"][arm]["unsafe"] for label in ("true_priors", "uniform_priors") for arm in f[label]["table"]]
report["questions_unsafe_se_max"] = max(binomial_se(p, n_problems) for p in unsafe)
macros["AddQuestionUnsafeSE"] = f"{100 * report['questions_unsafe_se_max']:.2f}"

# Transport: top-option agreement is binary per instance; gap F1 has no per-instance record, so its interval is stated from the paired differences.
n_instances = f["design"]["instances"]
tops = [f[noise]["table"][mode]["top"] for noise in ("transport_noise_0.1", "transport_noise_0.25") for mode in f[noise]["table"]]
report["transport_top_se_max"] = max(binomial_se(p, n_instances) for p in tops)
report["transport_top_diff_se_max"] = max(f[noise][key]["mcse"] for noise in ("transport_noise_0.1", "transport_noise_0.25") for key in ("sinkhorn_minus_greedy_top", "sinkhorn_minus_exact_top"))
report["transport_f1_diff_halfwidth_max"] = max((f[noise][key]["high"] - f[noise][key]["low"]) / 2 for noise in ("transport_noise_0.1", "transport_noise_0.25") for key in ("sinkhorn_minus_greedy_f1", "sinkhorn_minus_exact_f1"))
macros["AddTransportTopSE"] = f"{report['transport_top_se_max']:.3f}"
macros["AddTransportFOneHalf"] = f"{report['transport_f1_diff_halfwidth_max']:.3f}"

# RLCP table: standard error over training seeds per cell. The original's probes vary with the probe seed only.
rl = load("exp_g_rlcp.json")
posthoc = load("exp_g_rlcp_posthoc.json")
columns = {"original": rl["original"], "context_only": rl["arms"]["context_only"], "unlikelihood_only": rl["arms"]["unlikelihood_only"], "rlcp": rl["arms"]["rlcp"], "false_contexts": posthoc["false_context_arm"]}
keys = ("probe_linear", "probe_two_layer", "no_context", "with_context", "false_context", "other_no_context", "piqa_dev")
rlcp_se = {column: {key: float(np.std([row[key] for row in rows], ddof=1) / math.sqrt(len(rows))) for key in keys} for column, rows in columns.items()}
report["rlcp_seed_se"] = rlcp_se
report["rlcp_seed_se_max"] = max(value for column in rlcp_se.values() for value in column.values())
macros["AddRlcpSEMax"] = f"{report['rlcp_seed_se_max']:.3f}"

# H-JEPA: tasks are binary. These are finite-sample intervals on the tasks of one model seed.
g = load("exp_g_hjepa.json")
tasks, wins = g["arms"]["l3_count"]["tasks"], g["arms"]["l3_count"]["successes"]
low, high = wilson(wins, tasks)
report["hjepa_three_level"] = {"successes": wins, "tasks": tasks, "wilson_low": low, "wilson_high": high, "se": binomial_se(wins / tasks, tasks)}
macros["AddHjepaWins"] = str(wins)
macros["AddHjepaLow"] = f"{100 * low:.1f}"
macros["AddHjepaHigh"] = f"{100 * high:.1f}"
shared = int(g["shared"]["GSharedTasks"])
counts = {name: round(float(g["shared"][key]) * shared / 100) for name, key in (("three", "GSharedThree"), ("two", "GSharedTwo"), ("flat", "GSharedFlat"))}
report["hjepa_shared_tasks"] = {**counts, "tasks": shared}
macros["AddSharedThreeWins"], macros["AddSharedTwoWins"], macros["AddSharedFlatWins"] = str(counts["three"]), str(counts["two"]), str(counts["flat"])

# The veto: same tasks, one run per arm. Paired interval on the difference, and which lost tasks had any blocked step.
count, veto, first = load("exp_g_hjepa_l3_seed42_count.json"), load("exp_g_hjepa_l3_seed42_veto.json"), load("exp_g_hjepa_l3_seed42_veto_first25.json")
count_success = [bool(x) for x in count["episode_successes"]]
veto_success = [bool(x) for x in veto["episode_successes"]]
blocked = first["attempts"] + veto["attempts"]
lost = [i for i in range(len(count_success)) if count_success[i] and not veto_success[i]]
gained = [i for i in range(len(count_success)) if veto_success[i] and not count_success[i]]
n = len(count_success)
b, c = len(lost), len(gained)
diff = (c - b) / n
se = math.sqrt(b + c - (b - c) ** 2 / n) / n
report["veto"] = {"tasks": n, "lost": lost, "gained": gained, "blocked_steps_per_task": blocked, "lost_with_no_blocked_step": [i for i in lost if blocked[i] == 0], "lost_with_blocked_step": [i for i in lost if blocked[i] > 0],
                  "paired_diff": diff, "paired_se": se, "paired_low": diff - 1.959964 * se, "paired_high": diff + 1.959964 * se, "mcnemar_exact_p": mcnemar_exact(b, c),
                  "tasks_where_arms_diverge_before_any_block": [i for i in range(25) if count["attempts"][i] == 0 and blocked[i] > 0]}
macros["AddVetoDiffLow"] = f"{100 * report['veto']['paired_low']:.1f}".replace("-", "$-$")
macros["AddVetoDiffHigh"] = f"{100 * report['veto']['paired_high']:.1f}".replace("-", "$-$")
macros["AddVetoLostNoBlock"] = str(len(report["veto"]["lost_with_no_blocked_step"]))
macros["AddVetoLostBlocked"] = str(len(report["veto"]["lost_with_blocked_step"]))

# Learning table: rows below the line and the share columns.
hoc = load("exp_posthoc.json")
report["learning_posthoc_table_keys"] = list(hoc["table"].keys())[:6]
b_report = load("exp_b_learning.json")
report["learning_regret_mcse_max"] = max(arm["mcse"] for scenario in b_report["table"].values() for arm in scenario.values() if "mcse" in arm)

# Modules table: shares in D8.
d = load("exp_d_modules.json")
report["d8_share_mcse_max"] = max(d["table"]["D8"][arm][key] for arm in d["table"]["D8"] for key in ("target_share_d0_mcse", "target_share_other_mcse") if key in d["table"]["D8"][arm])
macros["AddDEightShareSE"] = f"{100 * report['d8_share_mcse_max']:.1f}"

# Gains in the combiner section: is +0.0002 more than two MCSE?
gate = load("exp_c_gate.json")["conditions"]
report["combiner_gains"] = {key: {name: gate[key][name] for name in ("gain_consilience_over_best_single", "gain_consilience_over_stack")} for key in gate if "gain_consilience_over_stack" in gate[key]}

report["macros"] = macros
(RESULTS / "g2_mcse_audit.json").write_text(json.dumps(report, indent=1))
print(json.dumps({k: v for k, v in report.items() if k not in ("rlcp_seed_se", "combiner_gains")}, indent=1))
print(macros)
