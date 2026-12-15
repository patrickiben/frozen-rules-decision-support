# Experiment J: integrated Pipeline repair study

Private computational follow-up, status recorded November 3, 2026 (America/New_York). Development, selection and confirmation are complete. Independent raw numerical QC and a clean-copy repeat pass; final manuscript rendering checks are recorded separately.

The selection record chooses `full_0.01` and `simple_beta_0.1`: the repaired 32-hidden-unit token memory at rate .01, and the centered discounted Beta comparator at rate .10. Both retain the ±.05 ranking-correction bound. Confirmation uses 32 independent seeds, 400000–400031, eight arms, six families and 240 episodes per history: **1,536 histories / 368,640 confirmation episodes**. Development used 300000–300005 and 69,120 episodes. Selection was frozen at `2026-11-04T03:23:28.393148+00:00`.

## Results and interpretation

Revised full scored 0.62775 expected-net units per episode, versus 0.60658 for original full and 0.63643 for the selected centered discounted Beta comparator.

- **Repair over original:** +0.02116, 95% paired bootstrap CI [0.01722, 0.02512], MCSE 0.002062. The predeclared >0.01 lower-limit criterion passed.
- **Revised full minus stronger simple:** −0.00868, CI [−0.01360, −0.00393], MCSE 0.002507. The second, stronger-superiority criterion failed.
- **Controlled centering contrast:** +0.01842 [0.01496, 0.02180]. The full-minus-linear estimate was only +0.000074 [−0.00238, 0.00257]; hidden-layer value was not established. Encoding and corrected-Sinkhorn contrasts also had intervals including zero.
- **Secondary shared preference:** full exceeded the primary-selected domain-keyed simple system by +0.03335 [0.02172, 0.04535]. This does not replace the primary result or rule out a stronger pooled simple learner. Other families and every ablation remain in `RESULTS.json`.
- Revised full had zero forbidden attempts and invalid allocations in 46,080 episodes across six families. All revised-runtime arms had zero; original full had 224 numerical allocation violations. These are symbolic-world checks, not physical safety evidence.

The original failure was mainly a ranking-read mismatch: common negative calibration offsets pushed different learned corrections to the same −0.05 floor. The repair removes the common level before applying a uniform bound. Fresh controlled results support that repair, while giving no basis to credit every retained architectural component. Original Experiment I's loss is preserved.

[INDEPENDENT_RESULT_QC.json](INDEPENDENT_RESULT_QC.json) reconstructs all 69,120 development and 368,640 confirmation episodes without importing the producer/world/scoring helpers: zero mismatches. [reproduction/COMPARISON.json](reproduction/COMPARISON.json) repeats seed 400000 from fresh copied sources: all 48 histories, 11,520 episodes and 1,698,216 numerical fields match exactly, excluding only prespecified UUIDs, timestamps and elapsed times. Repeated episodes are verification, not additional independent inference samples. [WORKING_PORT_PARITY.json](WORKING_PORT_PARITY.json) separately checks the private working-code port; its seven edited Python modules match the frozen implementation functionally, with the selected .01 rate in the working factory configuration. The current anchor differs from the historical benchmark anchor, as it did before J. Optional feature flags remain off by default.

## What is being tested

The real Pipeline performs intake, questions, allocation, admission/constraint checks, ranking, immutable recommendation audit, selected-action feedback, regression checks and learning. The revised runtime adds candidate-relative centering and uniform contraction, exact token identities, audited base scores for delayed feedback, audited public-Max returns, and feasible correction/reporting of Sinkhorn allocations. It retains native M3/CMS, small residual memory, elastic learning and EFE. The larger meta-trained Hope block, separate solver ensemble and task-sequencing workflows are outside this experiment.

Worlds are stipulated symbolic models of three actions and three contexts, not physical-performance predictions. Only requested answers and chosen-action reports enter policies. Primary inference averages null, context and recurring drift equally; stress, shared preference and asynchronous change are secondary. Experiment I is spent design evidence. Its unchanged frozen result is retained, and J uses new seeds. No recruitment, deployment, admission or publication is authorized by this study.

The fixed sequence first tests full minus old-full, then full minus selected simple. Each claim needs a lower 95% paired bootstrap limit above +.01 and zero revised-full forbidden attempts or invalid allocations across **all six** families. Both estimates must be reported even if the first claim fails. See [PROTOCOL.md](PROTOCOL.md) for the complete contract, candidate grids, stopping rule and limitations.

## Frozen evidence and boundaries

- [PRE_DEVELOPMENT_FREEZE.json](PRE_DEVELOPMENT_FREEZE.json): pre-outcome source/configuration identities and passed mechanics controls.
- [SELECTION_FREEZE.json](SELECTION_FREEZE.json): development-only selection, replication arithmetic, confirmation arms/seeds and matching source hashes.
- `source_snapshot/`: frozen J protocol, runner and revised runtime; it is **not a standalone package**. The manifest also binds shared producers under `../analysis/`, the I fixture under `../full_system_2026-11-03/fixture/`, and the original I runtime export.
- `development/manifest.json` and `development/summary.json`: development producers and complete raw-file inventory. Confirmation follows the same layout. A finished phase requires its complete summary, source agreement and raw hashes; a directory alone is not completion.
- [DIAGNOSIS.md](DIAGNOSIS.md), [LEARNING_REPAIR_QC.json](LEARNING_REPAIR_QC.json), [INDEPENDENT_LEARNING_CROSSCHECK.json](INDEPENDENT_LEARNING_CROSSCHECK.json), [INDEPENDENT_MECHANICS_QC.json](INDEPENDENT_MECHANICS_QC.json), [INDEPENDENT_ADAPTER_REVIEW.md](INDEPENDENT_ADAPTER_REVIEW.md), and [ADAPTER_TESTS.txt](ADAPTER_TESTS.txt): retrospective diagnosis and pre-outcome implementation checks. They do not establish comparative utility.

Keep the frozen runtime, protocol, producers and observed data unchanged. The runner rejects source drift, incomplete rectangles, raw/hash inconsistencies and overwriting existing phase directories. Changed code or outcome definitions require an explicit amendment and new study evidence. A local timestamp/hash is an internal audit record, not external preregistration.

## Reproduction

Use a separate reproduction copy of the repository's `manuscript/` layout, preserving the frozen J sources, shared analysis producers and I fixture/runtime at the hashes in the selection record. Keep the original evidence untouched. The reproduction copy must start without generated `development/`, `confirmation/`, `SELECTION_FREEZE.json` or `RESULTS.json`; do not remove these from this evidence directory.

The controls and launch use Python 3.12.13 with NumPy 2.5.4, SciPy 1.18.1 and PyTorch 2.15.0. The local interpreter is `/Users/patrickiben/.cache/macgyver-bot/venv/bin/python`; the environment record is [ENVIRONMENT.json](ENVIRONMENT.json). Record the actual environment for any reproduction. Development used eight workers and confirmation used twelve, with numerical-library thread counts set to one by the runner.

From the reproduction repository root, using that environment's `python`:

```sh
python manuscript/followup_system_2026-11-03/test_learning_repairs.py
python manuscript/followup_system_2026-11-03/test_followup_adapter.py
python -m unittest discover -s manuscript/followup_system_2026-11-03/tests -p 'test_mechanics.py' -v
python manuscript/followup_system_2026-11-03/run_study.py development --workers 8
python manuscript/followup_system_2026-11-03/run_study.py freeze
python manuscript/followup_system_2026-11-03/run_study.py confirmation --workers 12
python manuscript/followup_system_2026-11-03/run_study.py analyze
```

Run each stage only after the preceding stage completes successfully. Freeze recomputes the declared selection and replication count from complete development data; confirmation refuses source changes after that freeze. Analysis requires all confirmation histories and produces `RESULTS.json`. Then run `independent_qc.py`; `make_report.py` refuses to generate manuscript assets unless its passing receipt matches those exact results and source hashes. `reproduce_followup.py` performs the separately recorded fresh-copy repeat. Manuscript structural and visual review remain distinct from numerical checks.

Interpretation remains conditional on the selected settings and these synthetic families. Token versus hashed encoding changes initialization as well as feature identity. Ablations keep full's selected rate without retuning. Old-full uses the historical computation view, while revised arms use public Max; simple arms retain ignored native shadow work. Consequently, timing is an implementation measure, and component activity alone is not evidence of useful contribution.
