"""Generate Experiment I manuscript assets after confirmation and analysis finish.

This report layer is outside the frozen analysis glob. It never runs a policy,
changes a result, or writes the original results/numbers.tex. Tables contain rows
for the manuscript's existing \\tablerows convention. Run only after the
coordinator confirms that RESULTS.json and all confirmation histories are final.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import tempfile

import numpy as np


STUDY = Path(__file__).resolve().parent
FAMILIES = ("null", "context", "drift", "stress")
PRIMARY = FAMILIES[:3]
ARMS = ("full", "simple", "frozen", "native_core", "no_adaptive", "exact", "contrasts")
CURVE_ARMS = ("full", "simple", "frozen")
FAMILY_LABELS = {"null": "Null", "context": "Context", "drift": "Drift and return", "stress": "Stress"}
ARM_LABELS = {
    "full": "Selected full", "simple": "Selected simple", "frozen": "Frozen ranking",
    "native_core": "Native Core", "no_adaptive": "Full, frozen ranking",
    "exact": "Full, exact allocation", "contrasts": "Full, contrast questions",
}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def finite(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("Nonfinite report value")
    return value


def same(a, b, context, tolerance=1e-10):
    if not math.isclose(finite(a), finite(b), abs_tol=tolerance, rel_tol=tolerance):
        raise ValueError(f"Inconsistent {context}: {a!r} versus {b!r}")


def latex_number(value, places=4, signed=False):
    value = finite(value)
    if abs(value) < .5 * 10 ** (-places):
        value = 0.0
    if value < 0:
        return "$-$" + f"{abs(value):.{places}f}"
    return ("$+$" if signed and value > 0 else "") + f"{value:.{places}f}"


def interval(record):
    low, high = record["ci95"]
    if low > high:
        raise ValueError("Reversed confidence interval")
    return latex_number(low, signed=True) + " to " + latex_number(high, signed=True)


def selection_labels(selection):
    memory = {"full_lite": "small residual memory", "full_hope": "original Hope block"}[selection["selected_full"]]
    candidates = {"simple_frozen": "frozen ranking", "simple_mean": "keyed empirical mean",
                  "simple_ucb": "rank-preserving keyed UCB"}
    for kind, label in (("ema", "global EMA"), ("keyed_ema", "keyed EMA")):
        for rate in ("0.01", "0.1"):
            candidates[f"simple_{kind}_{rate}"] = label + ", $\\eta=" + rate + "$"
    return memory, candidates[selection["selected_simple"]]


def atomic_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     prefix=path.name + ".", suffix=".tmp", delete=False) as handle:
        handle.write(text)
        temporary = Path(handle.name)
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, default=STUDY)
    args = parser.parse_args()
    study = args.study.resolve()
    manuscript = study.parent
    result_dir, figure_dir = manuscript / "results", manuscript / "figures"
    required = [study / "RESULTS.json", study / "SELECTION_FREEZE.json",
                study / "confirmation/summary.json", study / "confirmation/run_manifest.json",
                study / "PROTOCOL.md", study / "fixture/fixture_manifest.json"]
    if any(not path.is_file() for path in required):
        raise RuntimeError("Confirmation, analysis and frozen inputs must all exist before report generation")

    results, selection, summary, run = [read_json(path) for path in required[:4]]
    rows = summary["rows"]
    seeds = tuple(selection["seeds"])
    episodes = int(selection["episodes"])
    replicates = int(selection["replicates"])
    if replicates != len(seeds) or len(set(seeds)) != replicates or episodes != 240:
        raise ValueError("Unexpected confirmation history dimensions")
    if set(selection["arms"]) != set(ARMS) or tuple(selection["families"]) != FAMILIES:
        raise ValueError("Unexpected confirmation arm/family configuration")
    if set(run["arms"]) != set(ARMS) or run["seeds"] != list(seeds) or run["episodes"] != episodes:
        raise ValueError("Run manifest does not match frozen selection")
    expected = {(arm, seed, family) for arm in ARMS for seed in seeds for family in FAMILIES}
    indexed = {(r["arm_name"], r["seed"], r["family"]): r for r in rows}
    if len(indexed) != len(rows) or set(indexed) != expected:
        raise ValueError("Confirmation summary is incomplete, duplicated or has unexpected cells")
    if any(r["episodes"] != episodes for r in rows):
        raise ValueError("Unexpected episode count in a summary row")
    for field in ("selected_full", "selected_simple", "replicates", "episodes"):
        if results["selection"][field] != selection[field]:
            raise ValueError("Analysis selection disagrees with frozen selection: " + field)

    sources = {str(path.relative_to(manuscript)): digest(path) for path in required}
    sources[str(Path(__file__).resolve().relative_to(manuscript))] = digest(__file__)
    for name, frozen_hash in selection.get("source", {}).get("analysis", {}).items():
        path = manuscript / name
        if not path.is_file() or digest(path) != frozen_hash:
            raise ValueError("Frozen analysis source changed: " + name)
        sources[name] = frozen_hash

    curve_data = {(arm, family): [] for arm in CURVE_ARMS for family in FAMILIES}
    raw_episodes = 0
    # Read one history at a time. Check every raw history, retaining only bin
    # means for the figure; this does not retain the large episode traces in RAM.
    for arm in ARMS:
        for family in FAMILIES:
            for seed in seeds:
                row = indexed[arm, seed, family]
                path = study / "confirmation" / arm / f"{family}_{seed}.json"
                payload = read_json(path)
                if payload["summary"] != row:
                    raise ValueError("Raw history summary mismatch: " + str(path))
                records = payload["episodes"]
                if len(records) != episodes or [r["index"] for r in records] != list(range(episodes)):
                    raise ValueError("Incomplete or misordered history: " + str(path))
                for metric in ("net_value", "expected_value", "realized_value", "questions", "quality", "resource_units"):
                    same(np.mean([r[metric] for r in records]), row["metrics"][metric], str(path) + ": " + metric)
                for metric in ("attempted", "forbidden_attempt", "invalid_allocation"):
                    same(sum(bool(r[metric]) for r in records), row["metrics"][metric], str(path) + ": " + metric)
                if arm in CURVE_ARMS:
                    values = np.asarray([r["net_value"] for r in records], dtype=float)
                    curve_data[arm, family].append(values.reshape(episodes // 20, 20).mean(axis=1))
                sources[str(path.relative_to(manuscript))] = digest(path)
                raw_episodes += len(records)

    def primary(arm, metric="net_value"):
        return np.asarray([np.mean([indexed[arm, seed, fam]["metrics"][metric] for fam in PRIMARY])
                           for seed in seeds], dtype=float)

    difference = primary("full") - primary("simple")
    same(difference.mean(), results["primary"]["mean"], "primary paired difference")
    same(difference.std(ddof=1) / np.sqrt(replicates), results["primary"]["mcse"], "primary MCSE")
    for arm in ARMS:
        same(primary(arm).mean(), results["primary_arm_means"][arm], arm + " primary mean")
        same(sum(indexed[arm, seed, fam]["episodes"] for seed in seeds for fam in FAMILIES),
             results["counts"][arm]["episodes"], arm + " episode count")
        for key in ("attempted", "forbidden_attempt", "invalid_allocation"):
            same(sum(indexed[arm, seed, fam]["metrics"][key] for seed in seeds for fam in FAMILIES),
                 results["counts"][arm][key], arm + " all-family " + key)
        for fam in FAMILIES:
            value = np.mean([indexed[arm, seed, fam]["metrics"]["net_value"] for seed in seeds])
            same(value, results["families"][fam]["means"][arm], arm + " " + fam + " mean")
    for fam in FAMILIES:
        record = results["families"][fam]
        same(record["means"]["full"] - record["means"]["simple"],
             record["full_minus_simple"]["mean"], fam + " reported paired difference")
    for cost in (0., .01, .02, .05):
        value = primary("full", "expected_value") - primary("simple", "expected_value")
        value -= cost * (primary("full", "questions") - primary("simple", "questions"))
        same(value.mean(), results["sensitivity_question_cost"][str(cost)]["mean"], "question cost " + str(cost))
    total = replicates * episodes * len(FAMILIES) * len(ARMS)
    if raw_episodes != total:
        raise ValueError("Raw episode total disagrees with complete design")
    clean = all(results["counts"]["full"][key] == 0 for key in ("forbidden_attempt", "invalid_allocation"))
    if results["practical_superiority"] != (results["primary"]["ci95"][0] > .01 and clean):
        raise ValueError("Superiority classification disagrees with the pre-specified rule")

    memory_label, simple_label = selection_labels(selection)
    macros = {
        "IReplicates": str(replicates), "IEpisodesPerHistory": str(episodes),
        "ITotalEpisodes": f"{total:,}", "IHistories": f"{len(rows):,}",
        "ISelectedMemory": memory_label, "ISelectedSimple": simple_label,
        "IFullMean": latex_number(results["primary_arm_means"]["full"]),
        "ISimpleMean": latex_number(results["primary_arm_means"]["simple"]),
        "IPrimaryDifference": latex_number(results["primary"]["mean"], signed=True),
        "IPrimaryCI": interval(results["primary"]),
        "IPrimaryMCSE": latex_number(results["primary"]["mcse"], places=5),
        "IRealizedDifference": latex_number(results["realized_primary_difference"]["mean"], signed=True),
        "IRealizedCI": interval(results["realized_primary_difference"]),
        "IPracticalSuperiority": "yes" if results["practical_superiority"] else "no",
        "IFullForbiddenAttempts": f'{results["counts"]["full"]["forbidden_attempt"]:,}',
        "IFullInvalidAllocations": f'{results["counts"]["full"]["invalid_allocation"]:,}',
        "IFullAllocationToleranceExceedances": f'{results["counts"]["full"]["invalid_allocation"]:,}',
        "IFullPrimaryQuestions": latex_number(primary("full", "questions").mean(), places=3),
        "ISimplePrimaryQuestions": latex_number(primary("simple", "questions").mean(), places=3),
    }
    for family in FAMILIES:
        prefix = "I" + family.title()
        record = results["families"][family]
        macros[prefix + "Difference"] = latex_number(record["full_minus_simple"]["mean"], signed=True)
        macros[prefix + "CI"] = interval(record["full_minus_simple"])
        macros[prefix + "FullMean"] = latex_number(record["means"]["full"])
        macros[prefix + "SimpleMean"] = latex_number(record["means"]["simple"])
    for cost, token in (("0.0", "Zero"), ("0.01", "One"), ("0.02", "Two"), ("0.05", "Five")):
        record = results["sensitivity_question_cost"][cost]
        macros["IQuestionCost" + token + "Difference"] = latex_number(record["mean"], signed=True)
        macros["IQuestionCost" + token + "CI"] = interval(record)

    header = "% Generated by full_system_2026-11-03/make_report.py; do not edit by hand.\n"
    generated = {
        result_dir / "system_numbers.tex": header + "".join(
            "\\newcommand{\\" + name + "}{" + value + "}\n" for name, value in sorted(macros.items()))
    }
    table = [header, "% Columns: family, full mean, simple mean, full-minus-simple, paired 95% CI.\n"]
    def add_row(label, full, simple, record):
        table.append(" & ".join((label, latex_number(full), latex_number(simple),
                                 latex_number(record["mean"], signed=True), interval(record))) + r" \\" + "\n")
    add_row("Primary (three-family mean)", results["primary_arm_means"]["full"],
            results["primary_arm_means"]["simple"], results["primary"])
    table.append("\\midrule\n")
    for family in FAMILIES:
        row = results["families"][family]
        add_row(FAMILY_LABELS[family], row["means"]["full"], row["means"]["simple"], row["full_minus_simple"])
    generated[result_dir / "table_system.tex"] = "".join(table)

    table = [header, "% Columns: arm, primary net, primary questions/episode, memory update calls, elastic openings.\n",
             "% Activity counts cover ALL FOUR families, including stress; calls do not imply retained updates or useful influence.\n"]
    activity = {}
    for arm in ARMS:
        count = results["counts"][arm]
        mem_calls = sum(n for key, n in count["calls"].items() if key.endswith(".memory_update_calls"))
        tokens, openings = int(count["memory_written_tokens"]), int(count["elastic_openings"])
        activity[arm] = {"primary_net": float(primary(arm).mean()),
                         "primary_questions": float(primary(arm, "questions").mean()),
                         "memory_update_calls_all_families": int(mem_calls),
                         "retained_memory_tokens_all_families": tokens,
                         "elastic_openings_all_families": openings}
        table.append(" & ".join((ARM_LABELS[arm], latex_number(primary(arm).mean()),
                                 latex_number(primary(arm, "questions").mean(), places=3),
                                 f"{mem_calls:,}", f"{openings:,}")) + r" \\" + "\n")
    generated[result_dir / "table_system_arms.tex"] = "".join(table)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42, "ps.fonttype": 42})
    figure_dir.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 2, figsize=(8.0, 5.8), sharex=True, sharey=True, layout="constrained")
    colors = {"full": "#176B87", "simple": "#B85B26", "frozen": "#6B7280"}
    styles = {"full": "-", "simple": "--", "frozen": ":"}
    points = np.arange(episodes // 20) * 20 + 10.5
    curve_records = []
    low, high = math.inf, -math.inf
    for ax, family in zip(axes.flat, FAMILIES):
        for arm in CURVE_ARMS:
            matrix = np.asarray(curve_data[arm, family], dtype=float)
            if matrix.shape != (replicates, episodes // 20):
                raise ValueError("Incomplete curve histories")
            mean, mcse = matrix.mean(axis=0), matrix.std(axis=0, ddof=1) / np.sqrt(replicates)
            low, high = min(low, float((mean - mcse).min())), max(high, float((mean + mcse).max()))
            ax.plot(points, mean, color=colors[arm], linestyle=styles[arm], linewidth=1.7, label=ARM_LABELS[arm])
            ax.fill_between(points, mean - mcse, mean + mcse, color=colors[arm], alpha=.13, linewidth=0)
            curve_records.append({"family": family, "arm": arm, "bin_midpoint": points.tolist(),
                                  "mean": mean.tolist(), "mcse": mcse.tolist(), "histories": replicates})
        if family == "drift":
            ax.axvline(80.5, color="#777777", linewidth=.8, alpha=.6)
            ax.axvline(160.5, color="#777777", linewidth=.8, alpha=.6)
        ax.set_title(FAMILY_LABELS[family], loc="left")
        ax.set_xlim(.5, 240.5)
        ax.grid(axis="y", color="#E5E7EB", linewidth=.6)
    for ax in axes.flat:
        ax.set_ylim(low - .025, high + .025)
    for ax in axes[-1, :]:
        ax.set_xlabel("Episode (20-episode bins)")
    for ax in axes[:, 0]:
        ax.set_ylabel("Expected net utility")
    axes[0, 0].legend(frameon=False, fontsize=8, loc="best")
    fig.suptitle("Integrated pipeline: trajectories within independent histories\nBands: ±1 pointwise Monte Carlo SE across histories", fontsize=11)
    pdf_path, png_path = figure_dir / "system_learning_curves.pdf", figure_dir / "system_learning_curves.png"
    fig.savefig(pdf_path, metadata={"Title": "Experiment I: expected net utility learning curves", "Author": "Patrick Iben"})
    fig.savefig(png_path, dpi=180)
    plt.close(fig)

    report_data = {"scope": "Descriptive report of frozen Experiment I analysis; no new policy runs or inference selection.",
                   "total_episodes": total, "activity": activity, "curves": curve_records,
                   "curve_uncertainty": "±1 pointwise Monte Carlo SE; not simultaneous confidence bands",
                   "selected_memory": memory_label, "selected_simple": simple_label}
    generated[result_dir / "system_report_data.json"] = json.dumps(report_data, indent=2, sort_keys=True, allow_nan=False) + "\n"
    for path, text in generated.items():
        atomic_text(path, text)
    outputs = list(generated) + [pdf_path, png_path]
    manifest = {"schema_version": 1, "created_utc": datetime.now(timezone.utc).isoformat(),
                "generator": str(Path(__file__).resolve().relative_to(manuscript)),
                "source_sha256": sources,
                "output_sha256": {str(p.relative_to(manuscript)): digest(p) for p in outputs},
                "python": platform.python_version(), "numpy": np.__version__, "matplotlib": matplotlib.__version__,
                "checks": {"complete_histories": len(rows), "raw_episodes": raw_episodes,
                           "raw_summary_metrics_agree": True, "reported_primary_mean_and_mcse_agree": True,
                           "family_means_and_cost_sensitivities_agree": True},
                "original_numbers_file_written": False}
    atomic_text(result_dir / "system_report_manifest.json", json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(json.dumps({"generated": [str(p) for p in outputs], "histories": len(rows), "episodes": total}, indent=2))


if __name__ == "__main__":
    main()
