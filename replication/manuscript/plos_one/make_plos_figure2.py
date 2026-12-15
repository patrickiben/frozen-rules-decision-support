#!/usr/bin/env python3
"""Fig 2 for PLOS ONE: the admission-power figure of analysis/make_figures.py (figure_gate), drawn in Arial and written to
figures_plos/gate_power_plos.pdf and .png, so the parent edition's figures/gate_power.* stay untouched. Same data
(results/exp_c_gate.json) and the same plot; only the typeface and the output path change.

PLOS figure rule: "Text within Figures Arial, Times, or Symbol font only in 8-12 point" (journals.plos.org/plosone/s/figures,
fetched 2026-11-10). The sizes in make_figures (8 and 9 pt) already comply."""
import inspect
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "analysis"))
import make_figures as mf  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

OUT = HERE / "figures_plos"
PLOS_FONTS = {"font.family": "Arial", "mathtext.fontset": "custom", "mathtext.rm": "Arial", "mathtext.it": "Arial:italic", "mathtext.bf": "Arial:bold"}
REPLACE = [
    ('FIGURES / "gate_power.pdf"', 'OUT / "gate_power_plos.pdf"'),
    ('FIGURES / "gate_power.png"', 'OUT / "gate_power_plos.png"'),
]


def main():
    src = inspect.getsource(mf.figure_gate)
    for old, new in REPLACE:
        if src.count(old) != 1:
            sys.exit(f"make_figures.figure_gate: expected 1 of {old!r}, found {src.count(old)}")
        src = src.replace(old, new)
    OUT.mkdir(exist_ok=True)
    plt.rcParams.update(PLOS_FONTS)
    namespace = dict(vars(mf))
    namespace["OUT"] = OUT
    exec(compile(src, "figure_gate (PLOS copy)", "exec"), namespace)
    namespace["figure_gate"]()
    print(f"wrote {OUT / 'gate_power_plos.pdf'} and {OUT / 'gate_power_plos.png'}")


if __name__ == "__main__":
    main()
