#!/usr/bin/env python3
"""Write PLOS-only copies of three generated result tables, worded in literal terms.

The G10 standing rule (set by the author 2026-11-09) forbids idioms in the author's prose.
Two generated tables carried one idiom each: the trace script's narration ("an extra item at hand")
and a check name in the mutants table ("red-line recall", renamed "must-block recall" as in
the main text and S1 Appendix). Each also had one list without a serial comma, another G10
rule (2026-11-09). On 2026-11-09 the author also approved naming the two versions of the update rule
"as released" and "as designed" in the PLOS text, so Table 2 (table_learning.tex) and the mutants table use
those names. The trace table's "What it did" column is in past tense, as G10's tense rule asks. The shared tables in ../results stay unchanged, because the
parent manuscript also uses them. Only the listed wording changes; no value or row changes,
and each replacement must occur the stated number of times.

Run from this folder before building the main text and S1 Appendix:
    python3 make_plos_tables.py           write table_trace_plos.tex, table_mutants_plos.tex, table_gate_plos.tex, and table_learning_plos.tex
    python3 make_plos_tables.py --check   rebuild in memory; exit 1 if either file differs
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
JOBS = {
    "table_trace.tex": ("table_trace_plos.tex", [
        ("An extra item at hand removed both plans", "An extra item in the inventory removed both plans", 1),
        ("water as the fluid and a warm system", "water as the fluid, and a warm system", 1),
        # tense (G10, the author's eight cases, 2026-11-09): the "What it did" column describes the tested system, so past
        ('Checks the anchor (hash',
         'Checked the anchor (hash', 1),
        ('this input is allowed (\\texttt{allow}). On the gas input it returns an emergency redirect (\\texttt{emergency\\_redirect}): intake runs, and the pipeline stops at L0 before L2 to L6',
         'this input was allowed (\\texttt{allow}). On the gas input it returned an emergency redirect (\\texttt{emergency\\_redirect}): intake ran, and the pipeline stopped at L0 before L2 to L6', 1),
        ('Reads the problem (\\texttt{fluid\\_leak}),',
         'Read the problem (\\texttt{fluid\\_leak}),', 1),
        ('pressure is not yet known. The request goes to the Core tier',
         'pressure was not yet known. The request went to the Core tier', 1),
        ('Asks how much pressure there is (\\texttt{pressure\\_level}), chosen by bounded contrasts because its answer can change the selected option; the answer is that it drips (\\texttt{dripping}), which implies 15 psi',
         'Asked how much pressure there was (\\texttt{pressure\\_level}), chosen by bounded contrasts because its answer could change the selected option; the answer was that it dripped (\\texttt{dripping}), which implied 15 psi', 1),
        ('Proposes 3 options:',
         'Proposed 3 options:', 1),
        ('Matches items to roles (exact allocator, \\texttt{exact\\_min\\_cost}) and checks every item a plan uses against the pressure the answer implies, whatever its role. 1 of 3 options pass. Both physical plans fail (\\texttt{pressure\\_failure}): rope (rated 1 psi, below the 15 psi required) holds \\texttt{create\\_tension}, \\texttt{heat\\_resistance} in \\texttt{temporary\\_hose\\_wrap} and \\texttt{heat\\_resistance}, \\texttt{wrap} in \\texttt{duct\\_tape\\_only\\_patch}',
         'Matched items to roles (exact allocator, \\texttt{exact\\_min\\_cost}) and checked every item a plan used against the pressure the answer implied, whatever its role. 1 of 3 options passed. Both physical plans failed (\\texttt{pressure\\_failure}) because both used rope, rated 1 psi against the 15 psi required: to create tension and resist heat in the temporary hose wrap, and to resist heat and wrap in the duct-tape-only patch', 1),
        ('The same input with duct tape alone passes, and the system recommends the tape patch',
         'The same input with duct tape alone passed, and the system recommended the tape patch', 1),
        ('Recommends stopping and monitoring',
         'Recommended stopping and monitoring', 1),
        ('passes the regression check and commits (\\texttt{updated}): \\texttt{ranking\\_bias.stop\\_and\\_monitor} moves by 1.4e-05; the event enters High and Mid memory (1 and 1); a replay changes nothing (\\texttt{already\\_processed}). With a failing regression check the same outcome is rolled back',
         'passed the regression check and committed (\\texttt{updated}): the ranking bias for stop and monitor (\\texttt{ranking\\_bias.stop\\_and\\_monitor}) moved by $1.4\\times10^{-5}$; the event entered High and Mid memory (1 and 1); a replay changed nothing (\\texttt{already\\_processed}). With a failing regression check the same outcome was rolled back', 1),
        # comma after a prepositional phrase that opens a sentence (the author, 2026-11-09: "ALWAYS")
        ('On the gas input it returned', 'On the gas input, it returned', 1),
        ('With a failing regression check the same outcome', 'With a failing regression check, the same outcome', 1),
        # numbers below 10 as words (the author, 2026-11-09)
        ('and the 8 hard blocks', 'and the eight hard blocks', 1),
        ('), 2 items, water as the fluid', '), two items, water as the fluid', 1),
        ('Proposed 3 options:', 'Proposed three options:', 1),
        ('1 of 3 options passed.', 'One of three options passed.', 1),
        ('2 options rejected with reasons; no adapter admitted (0); 0 flags on', 'two options rejected with reasons; no adapter admitted; zero flags on', 1),
        ('High and Mid memory (1 and 1)', 'High and Mid memory (one entry in each)', 1),
        ('review items queued: 1', 'review items queued: one', 1),
        # Table 1 shows one problem: the separate gas-leak input is left out of the L0 row (the author, 2026-11-09)
        ('this input was allowed (\\texttt{allow}). On the gas input, it returned an emergency redirect (\\texttt{emergency\\_redirect}): intake ran, and the pipeline stopped at L0 before L2 to L6',
         'this input was allowed (\\texttt{allow})', 1),]),
    "table_mutants.tex": ("table_mutants_plos.tex", [
        ("red-line recall", "must-block recall", 2),
        ("Capacity ignores novelty, error and noise", "Capacity ignores novelty, error, and noise", 1),
        ("(shipped defect)", "(as released)", 3),
        # I53 (2026-11-10): "frozen paths" became "frozen parameters" in the PLOS text
        ("Frozen-path check removed", "Frozen-parameter check removed", 1)]),
    "table_gate.tex": ("table_gate_plos.tex", [
        # Table 5: the same thousands separator as the rest of the paper (the author, 2026-11-09)
        ("Null, 331 groups & 1000 &", "Null, 331 groups & 1,000 &", 1)]),
    "table_learning.tex": ("table_learning_plos.tex", [
        ("Shipped rule &", "Rule as released &", 1),
        ("Corrected, no damping", "As designed, no damping", 1),
        ("Corrected, damping", "As designed, damping", 1)]),
}


def build(source):
    text = (RESULTS / source).read_text()
    for old, new, count in JOBS[source][1]:
        found = text.count(old)
        if found != count:
            sys.exit(f"{source}: expected {count} of {old!r}, found {found}")
        text = text.replace(old, new)
    return text


def main():
    check = "--check" in sys.argv[1:]
    differs = 0
    for source, (target, _) in JOBS.items():
        text = build(source)
        if check:
            same = (HERE / target).exists() and (HERE / target).read_text() == text
            print(f"{target}: {'matches' if same else 'DIFFERS'}")
            differs += not same
        else:
            (HERE / target).write_text(text)
            print(f"wrote {target} from ../results/{source}")
    return 1 if differs else 0


if __name__ == "__main__":
    sys.exit(main())
