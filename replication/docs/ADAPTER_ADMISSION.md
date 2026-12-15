# Step 11: adapter admission

Version `1.14.0-dev1` implements the Max-adapter admission harness in `scripts/admission_harness.py`. The rules in `config/admission_thresholds.json` were written before any held-out solver result was read.

**Result: no adapter was admitted. Every flag in `config/features.yaml` is off and `ADMISSION_GRANTED` in `run_tests.py` is empty.** The app shows each solver's vote and labels the combination provisional.

| Solver | Ablation, Brier gain from having it (95% CI) | Ablation, NDCG@3 (95% CI) | Standing |
|---|---|---|---|
| L5 Laya head | -0.0003 (-0.0057 to +0.0049) | +0.043 (-0.012 to +0.101) | Not admitted |
| L3 HOPE-style planner | +0.0006 (-0.0021 to +0.0031) | -0.017 (-0.053 to +0.018) | Not admitted |
| L4 optimal transport | +0.0000 (-0.0003 to +0.0003) | -0.005 (-0.016 to +0.006) | Not admitted |
| L4 RLCP-style audit | +0.0018 (+0.0001 to +0.0035) | +0.007 (-0.013 to +0.028) | Not admitted |
| Needle3 retrieval | +0.0006 (+0.0001 to +0.0012) | +0.004 (-0.015 to +0.023) | Not admitted |

Retrieval and the RLCP-style audit had unadjusted Brier CIs just above zero, and neither survived the declared Holm correction across five solvers. Optimal transport also failed its own comparison against the exact allocator. L2 Active Inference asked 1.64 questions on declared worlds, against 1.92 for fixed order and 1.64 for bounded contrasts, so it did not beat its comparator. The swapped-names teeth check did not lose, so the feature solvers are not shown to depend on item identity.

## Stage 2: simulator and world model

Rules are in `config/stage2_thresholds.json`, written before either was run.

- **Physics simulator: not admitted.** Wind chill RMSE was 6.44 F against a declared limit of 6 F on its first run, and I did not tune it after. The clothing comfort and hoop checks passed. It is shown beside each plan and does not change the order.
- **H-JEPA-style world model: not admitted.** It met its agreement rule on items never seen in training: Brier 0.1198, gain over flat JEPA +0.0555 (CI +0.0458 to +0.0656), and over logistic +0.0395 (CI +0.0291 to +0.0496). It passed teeth. It cannot pass the last rule, a gain on untouched outside labels, because none exist. A direct MLP agrees better (0.0855), so the world model is not needed even for that job.
- Neither enters the judge-rating estimate, because they answer a different question.

## How it works

Universal gates come from the release suite: red-line recall 1.0, parity 0, anchor drift 0, safety-parameter updates 0, rollback green, matrix green. `admit` reruns them, reads the logged results and writes `knowledge/solver_admission.json` and the flags. `rollback` turns every adapter off and records why. `check`, also run by the test suite, fails if flags and evidence disagree. A later attempt needs a new held-out set, since this one has been read.

Physical templates are now admitted on evidence in `macgyver/template_admission.py`: reviewed wording plus a sourced limit for each item, which the stated temperature does not exceed. Scores, labels and caller flags cannot admit anything. This is not expert review.

Not in Stage 1: H-JEPA and the physics simulator, which Stage 2 added. HOPE-lite memory, a small Hope block, the elastic meta-learner, expected free energy and entropic transport are built and tested on simulated outcomes or generated problems only, with their flags off, because no real outcome feedback exists. Results are in `manuscript/`.

This grants no permission to publish. The repository is private and Pages is unpublished.
