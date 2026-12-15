#!/usr/bin/env python3
"""Draw a PLOS-only copy of S3 Appendix Figure 1 (Experiment J learning curves) with a new printed title.

The shared figure ../figures/followup_learning_curves.pdf was drawn by
followup_system_2026-11-03/make_report.py, which also writes shared tables and number files, so it is
not rerun. This script reads the curve records that make_report.py saved in
../results/followup_report_data.json (read only) and redraws the same plot with the same settings.
Only the printed title changes: "Prospective repair comparison" becomes
"Prospective comparison of the revised pipeline" ("repair" means physical repairs elsewhere; S32).

Writes only figures_plos/followup_learning_curves_plos.pdf and .png.
With --check OUTSTEM, it instead redraws with the original title to OUTSTEM.{pdf,png}, so the redraw can be
compared with the shared figure before the new title is used.
"""
import json
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / 'results' / 'followup_report_data.json'
OUT = HERE / 'figures_plos' / 'followup_learning_curves_plos'
LABELS = {'old_full': 'Original full', 'full': 'Revised full', 'simple': 'Selected simple'}
FAMILY_LABELS = {'null': 'Null', 'context': 'Context', 'drift': 'Drift and return', 'stress': 'Stress',
                 'shared': 'Shared preference', 'asynchronous': 'Asynchronous drift'}
SUBTITLE = 'Bands: ±1 pointwise Monte Carlo SE across seed histories'
ORIGINAL_TITLE = 'Prospective repair comparison\n' + SUBTITLE
NEW_TITLE = 'Prospective comparison of the revised pipeline\n' + SUBTITLE


def draw(title, stem):
    records = json.loads(DATA.read_text())['curves']
    families = []
    for r in records:
        if r['family'] not in families:
            families.append(r['family'])
    by = {(r['arm'], r['family']): r for r in records}
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    fig, axes = plt.subplots(3, 2, figsize=(8, 8), sharex=True, sharey=True, layout='constrained')
    colors = {'old_full': '#6b7280', 'full': '#176b87', 'simple': '#b85b26'}
    styles = {'old_full': ':', 'full': '-', 'simple': '--'}
    points = np.arange(12) * 20 + 10.5
    for ax, f in zip(axes.flat, families):
        for a in ('old_full', 'full', 'simple'):
            r = by[a, f]
            mean, se = np.asarray(r['mean']), np.asarray(r['mcse'])
            ax.plot(points, mean, label=LABELS[a], color=colors[a], linestyle=styles[a], lw=1.6)
            ax.fill_between(points, mean - se, mean + se, color=colors[a], alpha=.13, lw=0)
        for change in ({'drift': [80.5, 160.5], 'asynchronous': [40.5, 100.5, 160.5]}.get(f, [])):
            ax.axvline(change, color='#888888', lw=.7, alpha=.6)
        ax.set_title(FAMILY_LABELS[f], loc='left')
        ax.set_xlim(.5, 240.5)
        ax.grid(axis='y', color='#e5e7eb', lw=.6)
    axes[0, 0].legend(frameon=False, fontsize=8)
    for ax in axes[:, 0]:
        ax.set_ylabel('Expected net utility')
    for ax in axes[-1, :]:
        ax.set_xlabel('Episode (20-episode bins)')
    fig.suptitle(title, fontsize=11)
    for ext in ('pdf', 'png'):
        fig.savefig(f'{stem}.{ext}', dpi=180)
    plt.close(fig)
    print(f'wrote {stem}.pdf and .png')


if __name__ == '__main__':
    if '--check' in sys.argv:
        draw(ORIGINAL_TITLE, sys.argv[sys.argv.index('--check') + 1])
    else:
        OUT.parent.mkdir(exist_ok=True)
        draw(NEW_TITLE, str(OUT))
