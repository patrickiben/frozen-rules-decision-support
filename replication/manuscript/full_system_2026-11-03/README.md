# Private integrated-pipeline comparison — Experiment I

This folder contains a new computational study requested by the author. It tests the implemented Pipeline through intake, questions, allocation, a decision and chosen-action feedback. It does not recruit participants, evaluate physical repairs, or combine the separate solver-preview methods into an ensemble. Nothing here has been published or pushed.

## Study records

- `PROTOCOL.md`: local pre-outcome design. The earlier design-review notes are preparatory records; this protocol supersedes their candidate designs.
- `PRE_DEVELOPMENT_FREEZE.json`: source, fixture, model and protocol fingerprints saved before comparative development runs.
- `development/`: all nine development candidates, six seeds and three families, 120 episodes per history.
- `SELECTION_FREEZE.json`: selected configurations, development scores and the precision-based confirmation size, saved before confirmation.
- `confirmation/`: seven configurations, 32 seed blocks, four families and 240 episodes per history. Raw episode records accompany every stream summary.
- `RESULTS.json`: the pre-specified primary analysis and descriptive secondary comparisons.
- `MECHANICS.json`, `WORLD_CONTROLS.json`: deterministic wiring and independent-world controls, separate from efficacy results.
- `source_snapshot/`: the frozen analysis, protocol, runtime, fixture and starting checkpoint preserved locally. Hashes in the freeze records identify the tested bytes.
- `before/`: the manuscript immediately before this study, including the author's email address.

The simulation outcome parameters and question costs are declared assumptions, not measurements of practical efficacy. The selected full configuration uses the small residual memory, elastic capacity, EFE questions and Sinkhorn allocation. The selected simpler challenger uses a context-keyed EMA at rate .01, decision-contrast questions and exact allocation. Both selected learners retain the same ranking-correction bound. Alternative development candidates included the original Hope block, empirical means and an exploration rule.

## Reproduction and reporting

The scientific interpreter used locally is `/Users/patrickiben/.cache/macgyver-bot/venv/bin/python`. Its versions and the pinned runtime bytes are recorded in the manifests. Commands below are run from the repository root.

```sh
python manuscript/analysis/exp_i_system.py analyze
python manuscript/full_system_2026-11-03/make_report.py
```

`reproduce_seed.py` documents and repeats seed 200000 for all seven arms and all four families using a newly exported pinned runtime. It compares saved numerical outputs, decisions and recorded states, ignoring event UUIDs and wall time. It does not assert equality of unrecorded internal arrays. See `REPRODUCTION_PLAN.md` for its invocation and safeguards.

`independent_result_qc.py` independently checks the raw records and rederives the statistical comparison. Its receipt is separate from the study's own analysis. These are internal computational checks, not an independent human replication.

The experiment runner refuses to overwrite an observed phase. A complete rerun should use a disposable copy of the frozen source and a separate study-output directory; retain the original protocol, selection record and outcomes. Do not tune from confirmation data or silently replace a failed run.

The generated LaTeX assets are separate from the earlier experiments' `results/numbers.tex`. `make_report.py` records input and output fingerprints. The canonical PDF is built from `manuscript/anchored_nested_learning.tex`; all scientific files remain local, with no commit, push or submission performed for this study.
