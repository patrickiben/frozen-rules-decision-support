#!/usr/bin/env python3
"""Write the PLOS-only S7 table of the Hope block and the centered read across three training draws.

The seed-redraw pre-specification (manuscript/harness/G4_SEED_PRECOMMIT_2026-11-02.md) asked for "the between-draw
spread of each headline cell to be reported beside the within-draw Monte Carlo standard error". This script reads the
redraw record ../results/g4_seed_redraw/summary.json (read only; written by the redraw run) and writes the rows of
S7 Appendix's table for the pre-specified contrasts H2 to H7 (Experiment E) and H12a to H12e (Experiment H).
Values are the record's paired differences in regret; the verdicts are the record's, from each contrast's
pre-specified criterion. Added after the author's protocol review, 2026-11-10 (fix 8).

Run from this folder:
    python3 make_plos_redraw_table.py           write table_redraw_plos.tex
    python3 make_plos_redraw_table.py --check   rebuild in memory; exit 1 if the file differs
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'results' / 'g4_seed_redraw' / 'summary.json'
OUT = HERE / 'table_redraw_plos.tex'
DRAWS = ('original 20261102', 's271828', 's31337')
ROWS = [  # (record cell prefix, printed label)
    ('H2 ', 'H2, block minus current, D2'),
    ('H3 ', 'H3, block minus current, D3 return'),
    ('H4 ', 'H4, block minus current, D4'),
    ('H5 ', 'H5, block minus current, D5'),
    ('H6 ', 'H6, block minus small memory, D5'),
    ('H7 ', 'H7, block minus current, D1'),
    ('H12a', 'H12a, centered minus current, D1'),
    ('H12b', 'H12b, centered minus current, D2'),
    ('H12c', 'H12c, centered minus current, D3 return'),
    ('H12d', 'H12d, centered minus current, D4'),
    ('H12e', 'H12e, centered minus current, D5'),
]
WORD = {'pass': 'yes', 'fail': 'no'}


def num(x, places=3):
    s = f'{x:+.{places}f}'
    return s.replace('-', '$-$').replace('+', '$+$')


def build():
    cells = []

    def walk(o):
        if isinstance(o, dict):
            if 'cell' in o and 'values' in o:
                cells.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(json.loads(SOURCE.read_text()))
    lines = []
    for prefix, label in ROWS:
        found = [c for c in cells if c['cell'].startswith(prefix)]
        assert len(found) == 1, f'{prefix!r}: expected one cell, found {len(found)}'
        c = found[0]
        vals = [num(c['values'][d]) for d in DRAWS]
        met = ', '.join(WORD[c['verdicts'][d]] for d in DRAWS)
        lines.append(f"{label} & {' & '.join(vals)} & {c['max_within_draw_mcse']:.4f} & {met} \\\\")
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    text = build()
    if '--check' in sys.argv:
        same = OUT.exists() and OUT.read_text() == text
        print(f'{OUT.name}: {"matches" if same else "DIFFERS"}')
        sys.exit(0 if same else 1)
    OUT.write_text(text)
    print(f'wrote {OUT.name} from {SOURCE.relative_to(HERE.parent)}')
