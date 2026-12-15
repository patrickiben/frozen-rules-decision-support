"""Figures for the manuscript, drawn only from results files and the real update-rule source."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIGURES = ROOT / "figures"
RESULTS = ROOT / "results"
sys.path.insert(0, str(HERE))

INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"
BLUE, ORANGE, GREEN = "#2a78d6", "#eb6834", "#1baf7a"
plt.rcParams.update({"font.size": 9, "font.family": "DejaVu Sans", "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": .8, "lines.linewidth": 2, "pdf.fonttype": 42})


def learning_path():
    """Share of the bound reached under consistent feedback, real source, shipped and corrected rules."""
    import exp_b_learning as B
    out = {}
    for arm in ("shipped", "corrected"):
        meta = B.meta_module(arm).MetaLearner()
        meta.regression_runner = lambda s: True
        path = []
        for i in range(1500):
            meta.process_outcome({"event_id": f"e{i}", "recommended_plan_id": "p", "feasibility_score": .5 + meta.ranking_bias("p")}, {"outcome": "success"})
            path.append(meta.ranking_bias("p") / B.BOUND)
        out[arm] = path
    (RESULTS / "learning_path.json").write_text(json.dumps(out))
    return out


def figure_learning():
    path_file = RESULTS / "learning_path.json"
    paths = json.loads(path_file.read_text()) if path_file.exists() else learning_path()
    fig, ax = plt.subplots(figsize=(5.2, 2.5))
    x = range(1, len(paths["corrected"]) + 1)
    ax.plot(x, [100 * v for v in paths["corrected"]], color=BLUE, solid_capstyle="round")
    ax.plot(x, [100 * v for v in paths["shipped"]], color=ORANGE, solid_capstyle="round")
    ax.annotate("Corrected rule", (620, 100), xytext=(620, 86), color=INK, fontsize=9)
    ax.annotate(f"Shipped rule reaches {100 * paths['shipped'][-1]:.2f}% of the bound", (1500, 100 * paths["shipped"][-1]), xytext=(440, 12), color=INK, fontsize=9)
    ax.set_xlabel("Consistent success outcomes")
    ax.set_ylabel("Ranking parameter,\n% of its bound")
    ax.set_ylim(-3, 108)
    ax.set_xlim(0, 1500)
    ax.grid(axis="y", color=GRID, linewidth=.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(FIGURES / "learning_path.pdf")
    fig.savefig(FIGURES / "learning_path.png", dpi=200)
    plt.close(fig)


def figure_gate():
    c = json.loads((RESULTS / "exp_c_gate.json").read_text())["conditions"]
    def row(name):
        entry = c[name]["as_coded"]["first_useful_admitted"]
        return entry["rate"], 2 * entry["mcse"]
    strengths = [(.1, "one_a10_n331"), (.2, "one_a20_n331"), (.3, "one_a30_n331"), (.5, "one_a50_n331"), (.7, "one_a70_n331")]
    fig, ax = plt.subplots(figsize=(5.2, 2.7))
    xs = [s for s, _ in strengths]
    ys = [row(n)[0] for _, n in strengths]
    errs = [row(n)[1] for _, n in strengths]
    ax.errorbar(xs, ys, yerr=errs, color=BLUE, marker="o", markersize=5, capsize=0, linewidth=2)
    for label, marker, color, entries in (("100 groups", "s", ORANGE, [(.3, "one_a30_n100"), (.5, "one_a50_n100")]), ("1,000 groups", "^", GREEN, [(.3, "one_a30_n1000")])):
        ax.errorbar([s for s, _ in entries], [row(n)[0] for _, n in entries], yerr=[row(n)[1] for _, n in entries], color=color, marker=marker, markersize=6, linestyle="none", capsize=0, label=label)
    null = c["null_n331"]["as_coded"]["any_useless_admitted"]["rate"]
    ax.axhline(.05, color=MUTED, linewidth=.8, linestyle=(0, (4, 3)))
    ax.text(.745, .065, "0.05", color=MUTED, fontsize=8, ha="right")
    ax.plot([0], [null], color=INK, marker="D", markersize=5, linestyle="none")
    ax.annotate("Null: any useless\nsolver admitted", (0, null), xytext=(.02, .2), color=INK, fontsize=8)
    ax.plot([], [], color=BLUE, marker="o", markersize=5, label="331 groups")
    handles, labels = ax.get_legend_handles_labels()
    order = [labels.index(n) for n in ("100 groups", "331 groups", "1,000 groups")]
    ax.legend([handles[i] for i in order], [labels[i] for i in order], frameon=False, fontsize=8, loc="lower right", bbox_to_anchor=(1.0, 0.13), title="Size of each split", title_fontsize=8)
    ax.set_xlabel("Information in the useful solver, $a$")
    ax.set_ylabel("Probability of admission")
    ax.set_ylim(-.03, 1.05)
    ax.set_xlim(-.03, .75)
    ax.grid(axis="y", color=GRID, linewidth=.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(FIGURES / "gate_power.pdf")
    fig.savefig(FIGURES / "gate_power.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    FIGURES.mkdir(exist_ok=True)
    figure_learning()
    if (RESULTS / "exp_c_gate.json").exists():
        figure_gate()
