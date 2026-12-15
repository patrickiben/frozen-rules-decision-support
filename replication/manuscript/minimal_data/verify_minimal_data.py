#!/usr/bin/env python3
"""Recompute the Experiment I, J and K results from the minimal data set and compare
them with the numbers printed in the paper.

Each CSV in this folder holds one row per confirmation history (arm, family, seed and
history-level metrics). A seed-level contrast averages the listed families within each
seed; its estimate is the mean over seeds, its Monte Carlo SE is SD/sqrt(seeds), and its
95% interval is the 2.5th and 97.5th percentiles of 20,000 whole-seed bootstrap means,
drawn with numpy's default_rng and the seed each original producer used (I 900001,
J 900002, K 900003). Printed values come from the macro files the paper reads.

Run from anywhere:  python3 manuscript/minimal_data/verify_minimal_data.py
Exit status 0 means every compared value matched at its printed precision.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MACRO_FILES = [
    ROOT / "manuscript/results/system_numbers.tex",
    ROOT / "manuscript/results/followup_numbers.tex",
    ROOT / "manuscript/validation_full_2026-11-03/addendum_k/numbers.tex",
]
PRIMARY = ("null", "context", "drift")

# (macro prefix, data set, arm, comparator, families, bootstrap seed, metric)
CONTRASTS = [
    ("IPrimary", "experiment_i", "full", "simple", PRIMARY, 900001, "net_value"),
    ("INull", "experiment_i", "full", "simple", ("null",), 900001, "net_value"),
    ("IContext", "experiment_i", "full", "simple", ("context",), 900001, "net_value"),
    ("IDrift", "experiment_i", "full", "simple", ("drift",), 900001, "net_value"),
    ("IStress", "experiment_i", "full", "simple", ("stress",), 900001, "net_value"),
    ("IRealized", "experiment_i", "full", "simple", PRIMARY, 900001, "realized_net"),
    ("JOld", "experiment_j", "full", "old_full", PRIMARY, 900002, "net_value"),
    ("JSimple", "experiment_j", "full", "simple", PRIMARY, 900002, "net_value"),
    ("JNoCenter", "experiment_j", "full", "no_center", PRIMARY, 900002, "net_value"),
    ("JMechanics", "experiment_j", "full", "mechanics_only", PRIMARY, 900002, "net_value"),
    ("JLinear", "experiment_j", "full", "linear", PRIMARY, 900002, "net_value"),
    ("JHashed", "experiment_j", "full", "hashed_center", PRIMARY, 900002, "net_value"),
    ("JExact", "experiment_j", "full", "exact", PRIMARY, 900002, "net_value"),
    ("JNull", "experiment_j", "full", "simple", ("null",), 900002, "net_value"),
    ("JContext", "experiment_j", "full", "simple", ("context",), 900002, "net_value"),
    ("JDrift", "experiment_j", "full", "simple", ("drift",), 900002, "net_value"),
    ("JShared", "experiment_j", "full", "simple", ("shared",), 900002, "net_value"),
    ("JAsynchronous", "experiment_j", "full", "simple", ("asynchronous",), 900002, "net_value"),
    ("JStress", "experiment_j", "full", "simple", ("stress",), 900002, "net_value"),
    ("JRealizedOld", "experiment_j", "full", "old_full", PRIMARY, 900002, "realized_net"),
    ("JRealizedSimple", "experiment_j", "full", "simple", PRIMARY, 900002, "realized_net"),
    ("KSharedPooled", "experiment_k", "full", "pooled", ("shared",), 900003, "net_value"),
    ("KSharedKeyed", "experiment_k", "full", "keyed", ("shared",), 900003, "net_value"),
    ("KPrimaryKeyed", "experiment_k", "full", "keyed", PRIMARY, 900003, "net_value"),
]
MEANS = [  # (macro, data set, arm, families, metric)
    ("IFullMean", "experiment_i", "full", PRIMARY, "net_value"),
    ("ISimpleMean", "experiment_i", "simple", PRIMARY, "net_value"),
    ("JFullMean", "experiment_j", "full", PRIMARY, "net_value"),
    ("JOldMean", "experiment_j", "old_full", PRIMARY, "net_value"),
    ("JSimpleMean", "experiment_j", "simple", PRIMARY, "net_value"),
]


def load_macros() -> dict[str, str]:
    macros = {}
    pattern = re.compile(r"\\newcommand\{\\([A-Za-z]+)\}\{(.*)\}\s*$")
    for path in MACRO_FILES:
        for line in path.read_text().splitlines():
            m = pattern.match(line.strip())
            if m:
                macros[m.group(1)] = m.group(2)
    return macros


def numbers(text: str) -> list[tuple[float, int]]:
    """Signed numbers in a macro value, each with its printed number of decimals."""
    text = text.replace("$-$", "-").replace("$+$", "+")
    return [(float(s), len(s.split(".")[1]) if "." in s else 0)
            for s in re.findall(r"[-+]?\d+(?:\.\d+)?", text)]


def load(name: str) -> dict[tuple[str, str, int], dict[str, float]]:
    rows = {}
    with (HERE / f"{name}_confirmation_histories.csv").open() as fh:
        for r in csv.DictReader(fh):
            rows[(r["arm"], r["family"], int(r["seed"]))] = {k: float(v) for k, v in r.items()
                                                             if k not in ("arm", "family", "seed") and v != ""}
    return rows


def seed_values(data, arm, families, metric, comparator=None):
    seeds = sorted({s for (a, _f, s) in data if a == arm})
    out = []
    for s in seeds:
        vals = [data[(arm, f, s)][metric] - (data[(comparator, f, s)][metric] if comparator else 0.0)
                for f in families]
        out.append(sum(vals) / len(vals))
    return np.array(out)


def bootstrap(x: np.ndarray, seed: int) -> list[float]:
    rng = np.random.default_rng(seed)
    means = x[rng.integers(0, len(x), (20000, len(x)))].mean(axis=1)
    return [float(v) for v in np.quantile(means, [.025, .975])]


def agree(value: float, printed: tuple[float, int]) -> bool:
    target, decimals = printed
    return abs(round(value, decimals) - target) < 0.5 * 10 ** (-decimals) + 1e-12


REQUIRED_PRINTED_MACROS = ('IContextCI', 'IContextDifference', 'IDriftCI', 'IDriftDifference', 'IFullMean', 'INullCI', 'INullDifference', 'IPrimaryCI', 'IPrimaryDifference', 'IPrimaryMCSE', 'IRealizedCI', 'IRealizedDifference', 'ISimpleMean', 'IStressCI', 'IStressDifference', 'JAsynchronousCI', 'JAsynchronousDifference', 'JContextCI', 'JContextDifference', 'JDriftCI', 'JDriftDifference', 'JExactCI', 'JExactDifference', 'JExactMCSE', 'JFullMean', 'JHashedCI', 'JHashedDifference', 'JHashedMCSE', 'JLinearCI', 'JLinearDifference', 'JLinearMCSE', 'JMechanicsCI', 'JMechanicsDifference', 'JMechanicsMCSE', 'JNoCenterCI', 'JNoCenterDifference', 'JNoCenterMCSE', 'JNullCI', 'JNullDifference', 'JOldCI', 'JOldDifference', 'JOldMCSE', 'JOldMean', 'JRealizedOldCI', 'JRealizedOldDifference', 'JRealizedSimpleCI', 'JRealizedSimpleDifference', 'JSharedCI', 'JSharedDifference', 'JSimpleCI', 'JSimpleDifference', 'JSimpleMCSE', 'JSimpleMean', 'JStressCI', 'JStressDifference', 'KPrimaryKeyedCI', 'KPrimaryKeyedDifference', 'KSharedKeyedCI', 'KSharedKeyedDifference', 'KSharedPooledCI', 'KSharedPooledDifference', 'KSharedPooledMCSE')


def main() -> int:
    macros = load_macros()
    missing = sorted(set(REQUIRED_PRINTED_MACROS) - set(macros))
    if missing:
        print("FAIL missing required printed macros: " + ", ".join(missing))
        return 1
    data = {name: load(name) for name in ("experiment_i", "experiment_j", "experiment_k")}
    checked = failed = 0
    for prefix, name, arm, comp, fams, seed, metric in CONTRASTS:
        x = seed_values(data[name], arm, fams, metric, comp)
        est, mcse, ci = float(x.mean()), float(x.std(ddof=1) / np.sqrt(len(x))), bootstrap(x, seed)
        for suffix, values in (("Difference", [est]), ("MCSE", [mcse]), ("CI", ci)):
            macro = prefix + suffix
            if macro not in macros:
                continue
            printed = numbers(macros[macro])
            ok = len(printed) == len(values) and all(agree(v, p) for v, p in zip(values, printed))
            checked += 1
            failed += not ok
            shown = ", ".join(f"{v:+.5f}" for v in values)
            print(f"{'PASS' if ok else 'FAIL'}  {macro:<26} recomputed {shown:<24} printed {macros[macro]}")
    for macro, name, arm, fams, metric in MEANS:
        x = seed_values(data[name], arm, fams, metric)
        printed = numbers(macros[macro])
        ok = agree(float(x.mean()), printed[0])
        checked += 1
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {macro:<26} recomputed {float(x.mean()):+.5f}{'':<14} printed {macros[macro]}")
    if checked != len(REQUIRED_PRINTED_MACROS):
        print(f"FAIL coverage: expected {len(REQUIRED_PRINTED_MACROS)} comparisons, got {checked}")
        failed += 1
    print(f"\n{checked - failed} of {checked} printed values reproduced from the minimal data set.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
