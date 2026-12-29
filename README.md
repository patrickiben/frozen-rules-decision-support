# Adaptive decision support under frozen rules: guarantees, failure modes, and component admission

**The original learning rule passed 76 tests. After 1,500 consecutive reports of success, it still changed no decision in the simulation.** What would it take for new evidence to change a ranking?

There is a mathematical limit as well as an implementation problem. Suppose each score can move by at most **0.05** and learning cannot alter the underlying rule scores. Even if one option moves up and the other down, a gap greater than **0.10** is out of reach. That protects the ranking against fabricated feedback. It can also lock in a mistake.

**[YouTube tutorial](https://youtu.be/w6sFw_LR8KM)** · **[Educational companion (PDF)](https://github.com/patrickiben/frozen-rules-decision-support/blob/main/education/FrozenRules_Companion.pdf)** · [Interactive demo](https://patrickiben.github.io/patrickiben/studies/frozen/) · [Chapters and transcript](https://patrickiben.github.io/patrickiben/studies/frozen/transcript.html)

<a href="https://youtu.be/w6sFw_LR8KM"><img src="https://raw.githubusercontent.com/patrickiben/patrickiben/main/docs/studies/frozen/cover.png" width="448" alt="Watch Why 76 Passing Tests Missed a Learning Failure"></a>

Patrick Iben · Independent Researcher · ORCID [0009-0005-2443-7973](https://orcid.org/0009-0005-2443-7973) · Submitted to *PLOS ONE* (11 November 2026) · Preprint [doi:10.5281/zenodo.24207064](https://doi.org/10.5281/zenodo.24207064)

[Preprint PDF](preprint/Iben_adaptive_decision_support_frozen_rules_preprint.pdf) · [Supplement S1–S7](preprint/Iben_adaptive_decision_support_frozen_rules_supplement_S1-S7.pdf) · [Submitted Manuscript](manuscript/Manuscript.pdf) · [Replication Archive (S1 File)](replication/README.md) · [Study guide (PDF)](education/FrozenRules_Study_Guide.pdf) · [Slides (PDF)](education/FrozenRules_Slides.pdf) · [All teaching materials](education/README.md) · [Interactive Lab](https://patrickiben.github.io/frozen-rules-decision-support/education/FrozenRules_Interactive_Lab.html) · [Raw Data (Zenodo)](https://doi.org/10.5281/zenodo.24117501) · [Checkpoint (Zenodo)](https://doi.org/10.5281/zenodo.24117596) · [License](LICENSE)

## When does a more complex system earn its place?

The paper derives the bound for a system with fixed rules, compares alternative ways to learn from reported outcomes and tests whether adding a component improves decisions. The general bound is twice the maximum adjustment per option, $2B$. At exactly $2B$, the two adjusted scores can at most tie.

Across three pre-specified simulation studies (Experiments I, J, and K), the primary estimand was the difference in expected net utility per episode (modeled chance of success minus question costs) between the full system and a simpler comparator held to the same bound. Positive values favor the full system.

| Experiment | Primary comparison (expected net utility per episode) | Difference | 95% CI |
| :--- | :--- | ---: | :--- |
| I | Original full system minus keyed moving average | −0.0270 | −0.0300 to −0.0241 |
| J | Revised full system minus keyed discounted Beta mean | −0.0087 | −0.0136 to −0.0039 |
| K | Revised full system minus pooled moving average (shared family) | −0.0039 | −0.0109 to +0.0026 |

Key findings:

- **One number governs both safety and correction (Proposition 2, Experiment B):** Under fabricated success reports for an option `0.12` below the top (outside $2B = 0.10$), no bounded learner ranked it first, whereas unbounded Thompson sampling chose it on `814` of `1,500` decisions on average. When the prior was wrong by more than $2B$, no bounded learner could recover, incurring `+0.295` regret against Thompson sampling.
- **Complexity did not beat simple bounded learners (Experiments I–K):** The Experiment J revision improved over the original pipeline by `+0.0212`, yet still scored below the simple keyed comparator. In Experiment K, the interval crossed zero, establishing neither an advantage nor equivalence.
- **Passing unit tests missed silent failure:** All `76` existing registry tests passed, yet the learning rule as released moved a ranking parameter to only `0.87%` of its bound after `1,500` consecutive successes and changed no decision.
- **Collinear component admission:** An admission rule based on added value almost always rejected both of two nearly identical useful components.

All evidence in this study is computational; no physical system was tested.

## Quick verification (seconds, no raw Zenodo download required)

From `replication/` (the exact unpacked `S1_File` replication archive, preserving all 703 member hashes in `replication/MANIFEST.json`):

```sh
cd replication
python3 -B run_tests.py
python3 -B -m unittest tests.test_escape_room
python3 -B manuscript/minimal_data/verify_minimal_data.py
python3 -B manuscript/analysis/make_trace.py --check
python3 -B manuscript/plos_one/make_k_sensitivity_grid.py
python3 -B manuscript/plos_one/make_plos_tables.py --check
python3 -B manuscript/plos_one/make_plos_numbers.py --check
python3 -B manuscript/plos_one/make_plos_redraw_table.py --check
```

`verify_minimal_data.py` recomputes all 62 headline Experiment I, J, and K estimates, Monte Carlo standard errors, 95% confidence intervals, and means directly from the minimal confirmation-history tables (`896`, `1,536`, and `768` histories). Without PyTorch (`replication/requirements-lock.txt`), `run_tests.py` runs 85 of 86 registry checks and skips the Hope-block check (`test_hope_block_known_answers`); with the pinned environment, all 86 pass.

### Frozen confirmation replays

With Python 3.12.13 and the pinned environment in `replication/requirements-lock.txt`, you can verify the manifest, original source freezes, and run a 240-episode smoke replay of the first full-arm confirmation history for each study into a new directory outside `replication/`:

```sh
cd replication
python3 -B manuscript/plos_one/prepare_replay.py --study I --mode smoke --out ../../replay-I
python3 -B manuscript/plos_one/prepare_replay.py --study J --mode smoke --out ../../replay-J
python3 -B manuscript/plos_one/prepare_replay.py --study K --mode smoke --out ../../replay-K
```

To run only the manifest and source-freeze verification (without PyTorch), pass `--mode prepare-confirmation`.

## Repository contents

| Path | What it holds |
| :--- | :--- |
| `preprint/` | Zenodo preprint PDF (`Iben_adaptive_decision_support_frozen_rules_preprint.pdf`) and combined supplement (`Iben_adaptive_decision_support_frozen_rules_supplement_S1-S7.pdf`) |
| `manuscript/` | Submitted *PLOS ONE* `Manuscript.pdf` (SHA-256 `5c984ac151e9751486bc5fcce03a5b8333524a2dcffd10b02b9a4fe1fc613130`), `anchored_nested_learning_plos.tex`, `Fig1.tif`, `Fig2.tif`, `S1_Appendix.pdf`–`S7_Appendix.pdf`, and `BUNDLE_MANIFEST.md` |
| `replication/` | Complete unpacked `S1_File` replication archive (704 files, `MANIFEST.json` intact): tested runtime, Experiment A–K analysis and harness code, minimal confirmation datasets, escape-room simulator, PLOS table/figure producers, and `prepare_replay.py` |
| `education/` | 7-artifact multimodal G14 educational companion suite: 1-page visual case study (`FrozenRules_One_Pager.pdf`), 16-slide 16:9 Beamer deck (`FrozenRules_Slides.pdf`), offline HTML5 studio (`FrozenRules_Interactive_Lab.html`), 6-page Study Guide & Transfer Workbook (`FrozenRules_Study_Guide.pdf`/`.md`), 17-page Complete Companion (`FrozenRules_Companion.pdf`/`.md`), 33-page Interleaved Companion (`FrozenRules_Companion_Interleaved.pdf`), and `G14_MANIFEST.json` |
| `SHA256SUMS.txt` | SHA-256 checksums for top-level, `preprint/`, `manuscript/`, and `education/` files (all 703 replication members are hashed in `replication/MANIFEST.json`) |
| `CITATION.cff` | Machine-readable citation metadata |

## External Zenodo archives (too large for Git)

Files held back from `S1_File` because of size are permanently deposited on Zenodo with SHA-256 manifests that match the independent QC receipts shipped in `replication/`:

- **Record A — Raw simulation histories & solver scores (895 MB, CC BY 4.0):** [doi:10.5281/zenodo.24117501](https://doi.org/10.5281/zenodo.24117501) — raw per-episode histories for Experiments I, J, and K (~9.8 GB uncompressed; 3,520 history hashes verified against `INDEPENDENT_RESULT_QC.json` / `INDEPENDENT_QC.json`) and admission-trial solver scores.
- **Record B — Fine-tuned Laya checkpoint (846 MB, Apache License 2.0):** [doi:10.5281/zenodo.24117596](https://doi.org/10.5281/zenodo.24117596) — `laya_finetuned_B` used in Experiment G3 and the admission trial, with `LICENSE` and `NOTICE`.

## Verify checksums

```sh
shasum -a 256 -c SHA256SUMS.txt
```

## License

- Code and replication scripts in this repository are released under the [MIT License](LICENSE).
- The preprint, manuscript, appendices, educational companion, and Zenodo Record A dataset are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- The Zenodo Record B fine-tuned Laya checkpoint is released under [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) (derived from `convaiinnovations/laya`, revision `55cf4c4`).
