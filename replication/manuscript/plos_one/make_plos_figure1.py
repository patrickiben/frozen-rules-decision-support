#!/usr/bin/env python3
"""Draw a PLOS-only copy of Fig 1 with the update-rule names used in the PLOS text.

On 2026-11-09 the author approved naming the two versions of the update rule "as released" and
"as designed" in the PLOS text. The shared figure (../figures/learning_path.pdf and .png) stays
unchanged, because the parent manuscript uses it. This script takes the plotting code of
figure_learning() in ../analysis/make_figures.py, changes only the two labels and the output names,
and draws from the same results file. Each replacement must occur exactly once, so any change to the
shared code stops this script instead of drawing a different figure.

Run from this folder:
    python3 make_plos_figure1.py     write figures_plos/learning_path_plos.pdf and .png
"""
import inspect
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "analysis"))
import make_figures as mf  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

# PLOS figure rule: "Text within Figures Arial, Times, or Symbol font only in 8-12 point" (journals.plos.org/plosone/s/figures,
# fetched 2026-11-10). Arial for text and for math text; the sizes in make_figures (8 and 9 pt) already comply.
PLOS_FONTS = {"font.family": "Arial", "mathtext.fontset": "custom", "mathtext.rm": "Arial", "mathtext.it": "Arial:italic", "mathtext.bf": "Arial:bold"}

OUT = HERE / "figures_plos"
REPLACE = [
    ('"Corrected rule"', '"Rule as designed"'),
    ('f"Shipped rule reaches', 'f"Rule as released reaches'),
    ('FIGURES / "learning_path.pdf"', 'OUT / "learning_path_plos.pdf"'),
    ('FIGURES / "learning_path.png"', 'OUT / "learning_path_plos.png"'),
]


def main():
    src = inspect.getsource(mf.figure_learning)
    for old, new in REPLACE:
        if src.count(old) != 1:
            sys.exit(f"make_figures.figure_learning: expected 1 of {old!r}, found {src.count(old)}")
        src = src.replace(old, new)
    OUT.mkdir(exist_ok=True)
    plt.rcParams.update(PLOS_FONTS)
    namespace = dict(vars(mf))
    namespace["OUT"] = OUT
    exec(compile(src, "figure_learning (PLOS copy)", "exec"), namespace)
    namespace["figure_learning"]()
    print(f"wrote {OUT / 'learning_path_plos.pdf'} and {OUT / 'learning_path_plos.png'}")


if __name__ == "__main__":
    main()
