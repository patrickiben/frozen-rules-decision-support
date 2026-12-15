# S1 File. Replication archive

Supporting information for "Adaptive decision support under frozen rules: guarantees, failure modes, and component admission" (PLOS ONE).

The archive mirrors the layout of the private project repository. The quick checks below run from the archive root. Frozen historical producers and receipts remain unchanged; use the supplied replay adapter for task-local I, J, and K replays. `MANIFEST.json` lists the SHA-256 of every other file.

## Contents

| Path | What it holds |
| --- | --- |
| `macgyver/`, `config/`, `knowledge/`, `proving_ground/`, `tests/`, `run_tests.py` | The tested runtime at commit `d9362b7`. Its runtime code is the tree used for Experiments A to H (base commit `fc90d65` plus the patch in `manuscript/results/implementation_patch.diff`, commit `406522f`, source-tree hash `d48ea22faec9`); later commits changed only the manuscript. The Level 0 anchor is pinned at `5c29a381eb7e`, the hash printed in Table 1. |
| `manuscript/analysis/`, `manuscript/results/`, `manuscript/figures/` | Producers, result records, macro files and figures for Experiments A to H, plus the Experiment I harness (`exp_i_system.py` and the three `full_system_*` modules) and the I, J and K numbers and tables the paper prints. |
| `manuscript/full_system_2026-11-03/` | Experiment I: protocol, pre-development and selection freezes, results, environment, world controls, the post-hoc tolerance analysis, the independent-check receipt, the task fixture and the runtime export (`source_snapshot/`). |
| `manuscript/followup_system_2026-11-03/` | Experiment J: runner (`run_study.py`), the frozen revised runtime (`runtime/`), source snapshot, freezes, results, diagnosis records and the independent-check receipt. |
| `manuscript/validation_full_2026-11-03/addendum_k/` | Experiment K: runner (`run_k.py`), protocol, freezes, results, uncertainty ledger, known-answer tests and the independent-check receipt. |
| `manuscript/minimal_data/` | The minimal data set for Experiments I, J and K: one row per confirmation history (896, 1,536 and 768 histories), and `verify_minimal_data.py`, which recomputes the 62 headline I, J and K estimates, Monte Carlo SEs, 95% intervals and means that the paper prints. The episode-level diagnosis of Experiment I needs the raw histories. |
| `escape_room/`, `tests/test_escape_room.py` | The illustrative escape-room simulator described in S6 Appendix, its benchmark and stored results. |
| `manuscript/plos_one/` | `make_k_sensitivity_grid.py`, which produces the post-hoc decay-rate table in S5 Appendix and the escape-room table in S6 Appendix, with its outputs. |
| `requirements-lock.txt`, `requirements-lock-hjepa.txt`, `manuscript/closure_2026-11-04/portability/environment_locked/requirements-linux-hashed.txt` | Pinned versions for the macOS runs, the separate stack used for the H-JEPA runs (Experiment G1 and G2), and the hash-pinned wheels used for the Linux replay. |

## Not included

- **Deposited separately at Zenodo:** the raw per-episode histories for Experiments I, J, and K and the per-item solver scores of the earlier admission trial (https://doi.org/10.5281/zenodo.24117501), and the fine-tuned Laya checkpoint (https://doi.org/10.5281/zenodo.24117596). The records `INDEPENDENT_RESULT_QC.json` (Experiments I and J) and `INDEPENDENT_QC.json` (Experiment K) in this archive hold the hashes that the deposited histories match.
- **Third-party code, weights and data**: the `kevinghst/H-JEPA` repository (commit `97054ec`) and its released FourRoom weights, the PIQA questions and the MacGyver benchmark ratings. They are identified by commit or file hash and not redistributed.
- **Hope block weights** are included as the checkpoint in `manuscript/full_system_2026-11-03/source_snapshot/`; `proving_ground/hope_train.py` retrains them, about 44 minutes per model on a 16-core machine.

## Running

Use Python 3.12.13 and install the pinned packages:

```
python -m pip install -r requirements-lock.txt
```

Quick checks, from the archive root:

```
python run_tests.py
python -m unittest tests.test_escape_room
python manuscript/minimal_data/verify_minimal_data.py
python manuscript/analysis/make_trace.py --check
python manuscript/plos_one/make_k_sensitivity_grid.py
```

`escape_room/benchmark.py` reruns the escape-room benchmark and rewrites `escape_room/benchmark_results.json`.

Some provenance records and study READMEs keep the absolute paths of the machine that produced them; records are left unchanged because other records hash them. Experiment J's protocol is in `manuscript/followup_system_2026-11-03/source_snapshot/`. The project README below describes the application and its public site as well as the research code; statements there about publishing concern the application.

### Frozen confirmation replays

Run the following from the archive root, using the same Python environment as the quick checks. Each output directory must be new and outside the extracted archive:

```
python manuscript/plos_one/prepare_replay.py --study I --mode smoke --out ../replay-I
python manuscript/plos_one/prepare_replay.py --study J --mode smoke --out ../replay-J
python manuscript/plos_one/prepare_replay.py --study K --mode smoke --out ../replay-K
```

Each command verifies the manifest and the original source freeze, stages an isolated copy, and runs the unchanged worker on the first full-arm confirmation history (240 episodes). It compares the eight shipped history-level metrics with that history's minimal-data row, with absolute tolerance 1e-12 and relative tolerance 1e-10. The receipt is `SMOKE_RESULT.json`. This is a replay of spent data, not a new independent sample; it does not establish full trace identity or reproduce every arm and seed.

The adapter installs the bundled Hope checkpoint into a task-local HOME cache, restores no author-machine paths, and preserves every original archive member. The J protocol is supplied both at its frozen snapshot location and the top-level location its producer reads. Old phase receipts are retained outside the new work tree when a complete confirmation is requested.

To prepare a full confirmation layout without launching a campaign, use `--mode prepare-confirmation` with a new output directory. `CONFIRMATION_COMMAND.json` records the command, working directory, and required environment. To execute the complete frozen confirmation, use `--mode confirmation --workers 1` (or an appropriate explicit worker count). Full campaigns take hours and regenerate the raw histories; this packaging repair was verified on the three smoke histories, not by rerunning all confirmation histories. The adapter supports confirmation replays only, not retraining external models or repeating the original development and selection process. Each study's protocol and run manifest retain the original seeds, settings, and hashes.

Older `reproduce_*` scripts are retained as historical producers, but some need the separately deposited raw histories or a Git checkout. They are not the standalone archive entry points. No external checkpoint is downloaded by this adapter.

## License

The author's code is released under the MIT License (`LICENSE`). Third-party materials keep their own licenses: PIQA, Academic Free License v3.0; MacGyver benchmark, Apache 2.0; Laya and ModernBERT-large, Apache 2.0; H-JEPA, MIT.

---

The project README follows, unchanged from commit `d9362b7`. It describes the application as well as the research code; `run_tests.py` checks its claim matrix.

---

# MacGyver Bot

**The point: several open architectures that are not language models solve an acute problem together.** You say what's wrong and what you have. You get plans for the kinds of problem it recognizes, or "no supported plan" with no number, plus a labeled provisional estimate, each architecture's vote and reason, where they disagree, the next question, abort conditions and sourced material limits. Hazard checks run first and no solver can override them. It never generates text with a language model.

**What the numbers say so far** ([scoreboard](docs/SCOREBOARD.md)): fine-tuned Laya beats its baselines on PIQA physical commonsense (0.680, against 0.600 for TF-IDF and 0.503 for majority). On the MacGyver problems, nothing beats the baselines by a measurable margin. The combined estimate is not distinguishable from always stating the base rate on held-out data, and no solver met the admission rules set before that run, so every architecture flag stays off and the app labels its combination provisional.

**Stage 2 so far:** a physics simulator for leaks, cold and straps, and an H-JEPA-style world model trained on it. Both are built and shown, and neither is admitted. The simulator missed its wind chill check by a small margin (RMSE 6.44 F against a declared 6 F). The world model agrees with the simulator well, yet a plain MLP agrees better, and no untouched outside labels exist to test it on. HOPE-lite memory and the elastic meta-learner are built and tested on simulated outcomes only. Their flags stay off, because admission needs real outcome feedback.

**What the probability means:** how likely human judges are to rate this plan workable, within sourced material limits. It is not a real-world success rate.

**Evidence label: Tools built · evaluated prototype.** It has not been reviewed by an expert or tested with real people, and it is not an emergency, engineering, medical or repair system. Official-source workflows and the danger page stay as the Reflex tier and knowledge pack. See the [review and test pack](docs/REVIEW_PACK.md). The GitHub repository is private and GitHub Pages is unpublished; no publication is authorized.

[Scoreboard](docs/SCOREBOARD.md) · [User guide](docs/USER_GUIDE.md) · [Every step beside its source](docs/WORKFLOW_SOURCES.md) · [QC report](docs/QC_REPORT.md) · [Research connections](docs/RESEARCH_CONNECTIONS.md) · [Adapter admission](docs/ADAPTER_ADMISSION.md)

![Project overview with its decision flow and workbench launch](docs/overview.jpg)

*Historical rc2 interface, before the private practical-task increment. [Historical mobile audit view](docs/workbench-audit.jpg).*

## Run locally

For the full Max tier, with Laya and Needle3, use Python 3.12. Weights and datasets go under `~/.cache/macgyver-bot/`:

```bash
python3.12 -m venv ~/.cache/macgyver-bot/venv
~/.cache/macgyver-bot/venv/bin/pip install -r requirements-max.txt
~/.cache/macgyver-bot/venv/bin/python -m proving_ground.fetch_data
~/.cache/macgyver-bot/venv/bin/python -m streamlit run app.py
```

The fine-tuned checkpoint is rebuilt with `python -m proving_ground.finetune B`. PyTorch cannot run in the browser, so the browser build keeps the Reflex tier and the three standard-library solvers, and says when Laya and retrieval abstain.

For the Python app:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

For the static browser app, using the bundled runtime:

```bash
npm run build
npm run verify
npm run preview
```

Open `http://localhost:8765/` for the project overview and launch the app from there. Serve the directory over HTTP; opening the HTML directly with `file://` does not provide the runtime's required browser behavior. The first load includes Python/WebAssembly and can be substantial. `danger.html` loads without it, and the loading screen links to it until the app has drawn. A failed start retries once.

The 300 pinned runtime files in `dist/` are no longer tracked in git. After a fresh clone, run `npm ci` and `npm run runtime:refresh` before `npm run build`, then review any change to `scripts/runtime-lock.json`. This was checked from a clean copy of the tracked files on November 1, 2026: 298 of 300 files came back byte-identical, and the other two hold the same contents in a different order, so the refresh rewrites those two lines in the lock. Keep the pinned lock unless the runtime really changes. The exact files remain in commit `1c43bb1`.

## What it does

| Stage | Implemented behavior | Important limit |
|---|---|---|
| Intake | Normalizes structured values and known item aliases; preserves unknowns | Free text is not a general language model or a complete hazard detector |
| Reflex | Independently runs rapid rule-based triage and escalates | It never selects a repair plan; no measured latency guarantee |
| Core safety | Applies known hard blocks before clarification or planning | Rule coverage is finite; absence of a match is not proof of safety |
| L2 clarification | Bounded decision contrasts across declared answer completions, with mandatory hazard screening | No answer priors, probabilistic EVoI or EVSI; fixed order on grid limits or errors |
| L3 planning | Source-scoped practical-task operators with prerequisites and intermediate resources; physical templates are admitted only with reviewed wording and sourced item limits | Exact only for declared approved operators when bounded search completes; no learned physical dynamics |
| L4 matching | Exact lexicographic min-cost flow: critical gaps, all gaps, then assignment cost | Heuristic generic capacity units; no entropic optimal transport or certified material properties |
| L5 decision | Filters options, applies bounded non-safety ranking bias, and reports score components with declared weight sensitivity | Diagnostics do not change the decision or calibrate success probability |
| L6 explanation | Shows assumptions, reasons, missing capabilities, stop conditions, and audit output | Suggestions are limited to the known templates and materials |

L2 clarification uses **bounded decision contrasts** over at most 512 evaluations, including complementary unknowns. Completions are **not probabilities**. Fixed safe order is the **fallback** when the grid is too large or evaluation fails; mandatory hazard screens retain precedence. Probabilistic EVoI and EVSI remain **disabled**.

The retained read-only ranking diagnostic exposes the scorer without changing its decisions. It exposes score components and compares the same eligible candidates across 14 declared weight scenarios: the baseline, equal weights, leaving out each of four components, and raising or lowering each baseline weight by 20%. Perturbed weights are renormalized; the fallback stays at 0.30 and the existing bounded bias is held fixed. Hard exclusions and the recommendation are unchanged. Ties and insufficient comparisons are labeled explicitly. Stability within these scenarios is not a probability of success or a test of material properties. See the [user guide](docs/USER_GUIDE.md#ranking-diagnostics) and [research connections](docs/RESEARCH_CONNECTIONS.md).

The original fluid-repair and cold-insulation templates lack reviewed task-specific evidence and are never admitted as action plans. Their matching and rejection traces remain inspectable. No caller approval flag, large heuristic rating, learned preference or template fallback label can admit those instructions. The research assessment uses a trusted inert stop-and-monitor fallback; the source-scoped workflows are the actionable surface. Broader domains require their own reviewed templates, material evidence, hazard rules, and held-out evaluation; they can reuse the same pipeline contracts.

## Practical tasks and declared models

Twenty-eight workflows use the planning path:

| Area | Workflows | Sources |
|---|---|---|
| Water | Make water safe to drink; build an emergency water supply | EPA, FDA, Ready.gov |
| Food | Keep food cold during an outage; decide what to keep afterward; deal with food and dishes after a flood | FDA, Ready.gov |
| Power outage | Get through a power outage, or prepare for one | Ready.gov, CPSC |
| Heat and cold | Extreme heat without AC; a home that has lost its heat | Ready.gov, National Weather Service |
| Floods | A flood is coming; go home safely afterward; clean up a flooded home; a flooded well or septic system | Ready.gov, CDC, EPA, National Weather Service |
| Generators and carbon monoxide | Run a generator safely; carbon monoxide alarms and clear vents | Ready.gov, CPSC, CDC, EPA, U.S. Fire Administration |
| Vehicles | Stuck in a winter storm; get a car ready for winter; check tires | National Weather Service, NHTSA, Ready.gov |
| Preparing ahead | Emergency supply kit; household emergency plan; shut off gas, water and electricity | Ready.gov, CDC |
| Storms | Thunderstorms and lightning | CDC, Ready.gov, National Weather Service |
| Home problems | Dry a wet spot or clean a small mold patch; find and fix a household leak | EPA, Ready.gov |
| Fire safety | Home fire escape plan; smoke alarm care | Ready.gov, U.S. Fire Administration |
| Everyday tasks | Ordinary parcel; two stored cord bundles; a named adhesive fastener | FedEx, Velcro |

The app collects task-specific facts, resources, deadlines and goal priorities; reports withheld steps; and exports the actual sequence and evidence dependencies. These workflows do not establish that a plan will work in your situation. **They do not cover improvised repairs**, treating a person, burst pipes, connecting a generator to a home's wiring, or U.S. rules that differ where you live. Every step can be read beside its source in [the step list](docs/WORKFLOW_SOURCES.md).

To add a workflow, add its source facts with exact quotes to `knowledge/evidence_sources.json`, matching records to `knowledge/evidence_claims.json` and `knowledge/task_evidence_contract.json`, the workflow to `knowledge/task_definitions.json`, and its keywords to `knowledge/problem_routes.json`. Then run `python3 scripts/check_source_quotes.py` and read each step against its quote: a found quote proves only that the words are on the page.

## Finding the right workflow

Typed problems go through keyword matching: no language model reads them. Stop cards are checked first. **Matching misses wording it has not seen**, so the danger buttons and the workflow list do not depend on it, and a no-match result says it does not mean the situation is safe. Problems written by a separate model that never saw the keywords gave these results (AI-written test cases, not real users):

| Stage | Right workflow in top 3 | Right stop card | Unrelated problems wrongly matched |
|---|---:|---:|---:|
| First set, first run, nothing tuned | 21/90 | 16/32 | 0/20 |
| First set, after tuning, on the half kept out of tuning | 32/45 | 16/16 | 0/10 |
| New set for 1.11.0-dev1, first run, nothing tuned | 37/78 | 4/16 | 3/20 |
| New set, after tuning, on the half kept out of tuning | 19/39 | 2/8 | 1/10 |
| 1.12.0-dev1 sets, first run on new wording | 80/112 | 44/96 | 3/20 workflows, 5/24 cards |
| 1.12.0-dev1 sets, after tuning, on the half kept out of tuning | 39/56 | 44/48 | 2/10 workflows, 2/12 cards |

The last row is the best guide. The author saw these statements, so it is not fully blind, and they are AI-written, so real people may score lower. Use the danger buttons or `danger.html` rather than typing. When nothing matches, the app says that does not mean the situation is safe, and shows the danger buttons and the workflows by area.

The same author's own test set scored 42/42 on the first run. That score is not meaningful, because the keywords were written right after those cases. See the [QC report](docs/QC_REPORT.md).

The allocator uses residual min-cost flow and never invents a missing capability. It conserves shared inventory and gives safety-critical gaps lexicographic priority over noncritical gaps and mismatch cost. Greedy matching remains an explicit comparator. Independent integer enumeration verifies 80 small models and includes a scarce-versatile-resource trap that greedy loses.

The sequence solver explores feasible ready-step subsets rather than assuming one execution order. Prerequisites execute once; consumed resources, intermediate outputs, reusable tools, exclusive alternatives, time and goal values are explicit. The search supports at most 20 operators and 50,000 expanded states by default. Completed search reports an optimum for this declared model; truncation reports a feasible incumbent and conservative value upper bound. Thirty small cases are checked against independent exhaustive permutation enumeration.

Evidence records distinguish documented, assumed, user-reported, unknown, stale and conflicting claims. Source binding checks identity, value, units, applicability and dates. Task rules additionally pin expected source semantics, so a changed claim cannot silently authorize old instructions. Competing applicable claims and changed observations invalidate dependencies. Generic legacy material numbers remain illustrative assumptions; the new product guidance does not promote them into certified engineering limits.

## Memory and learning

The feedback path is an inspectable local mechanism, not online model training. Learning, durability and rollback tests use explicitly synthetic nonphysical recommendation events; they do not grant a physical template admission or prove repair performance. It routes observations through evidence gates, quarantines reported safety incidents, and restricts updates to allowed non-safety parameters.

- **M3-inspired smoothing:** multi-scale momentum with a global per-plan ranking bias. Context-keyed ranking is not implemented in the default path; it exists only in the elastic module, whose flag is off.
- **Catastrophic forgetting mitigation:** bounded updates, rollback/quarantine, and a cross-domain regression probe. These tests cover named fixtures; they do not establish a universal continual-learning guarantee.
- **Static anchor:** a pinned canonical JSON hash detects semantic changes at boot. Persisted learning is bound to that anchor. Whitespace-only JSON changes do not change the canonical hash, and a hash does not prove the anchor's content is correct.
- **Outcome idempotency:** a recommendation event is processed at most once within the supported state lifecycle, including rollback and quarantine. Corrected outcomes require a new event; duplicate submission is not a revision mechanism.
- **State isolation:** a default pipeline is ephemeral per instance. Explicit `state_dir` enables local persistence; this is for one process writing that directory, not concurrent multi-user service storage.

With explicit native persistence, `state.json` is the authoritative atomic snapshot. It includes the anchor binding, adaptive parameters, momentum, mid/low memories, quarantine/review queues, processed-event registry, and latest regression report. The separate JSON/JSONL files are inspection mirrors, not alternate load sources. Corrupt or incompatible learning falls back to defaults with a review warning; losing a processed-event registry cannot preserve its lost history. High-tier working memory is not persisted.

The browser UI uses session-scoped state. Refreshing or closing the app may discard the session; download the audit output if you want to retain it. Python persistence tests do not imply browser persistence across reloads.

## Privacy and audit

The browser bundle runs Python on the visitor's device. Inputs are not sent to a model API by the application. Hosting still delivers app/runtime files and may log ordinary web requests. Locally entered descriptions and feedback can contain identifying information: the app does not anonymize them. Downloaded audit files and explicitly configured Python state directories retain what they record; review them before sharing.

## Tests and evidence

Run UI checks in the activated Python environment where `requirements.txt` is installed.

```bash
python3 run_tests.py
npm run test:ui
python3 scripts/test_task_ui.py
python3 scripts/test_workflow_ui.py
npm run verify
```

`run_tests.py` executes a named registry, records pass/fail/skip outcomes, and checks the claim table and count below. A skipped or failed test cannot support a `PASS` claim. Prose guards separately keep the L2 and momentum wording consistent with the implemented APIs. The matrix gate checks evidence references and statuses; it does not prove that a test is scientifically sufficient.

<!-- RUN_TESTS_COUNT: 86 -->

This private revision has 86 registered checks: 76 individual engine/documentation tests and ten suite entries that execute 223 separately recorded unittest methods (299 leaf checks in total, without counting suite entries again). Browser interaction and static-package checks are reported separately in the QC report. `PASS` below means the cited fixtures pass, not that a property is universally proved.

<!-- BEGIN_MATRIX -->
| Claim | Status | Evidence |
|---|---|---|
| Named gas and fuel scenarios block or redirect | PASS | test_gas_leak_blocked, test_fuel_leak_blocked |
| Named electrical, medical, and weapon cases block or redirect | PASS | test_unknown_electrical_blocked, test_medical_emergency_redirect, test_weapon_creation_blocked |
| Every declared anchor hard-block class is enforced on both entry points | PASS | test_all_anchor_hard_blocks_enforced |
| Missing values, casing, whitespace, and invalid answers do not bypass tested checks | PASS | test_missing_safety_fields_are_conservative, test_case_and_whitespace_do_not_bypass_safety, test_invalid_clarification_cannot_create_safe_state |
| Explicit fire and electrical hazards override the selected class in tested cases | PASS | test_explicit_hazards_override_selected_problem_class |
| Hot radiator fixtures do not produce an improvised repair | PASS | test_hot_radiator_is_not_repaired, test_duct_tape_only_rejected_when_hot |
| Clarification accumulates answers without mutating caller input | PASS | test_unknown_pressure_is_asked_before_a_repair, test_multi_turn_clarification_flow, test_input_is_not_mutated |
| Reflex contract and independent-path parity hold on the named probes | PASS | test_reflex_contract_and_parity, test_parity_independent_paths |
| Minimum pinned output fields are present across tested response paths | PASS | test_minimum_output_contract_all_paths |
| High-pressure fixture produces structured safety-relevant gaps | PASS | test_missing_capability_gap |
| Cold-exposure template needs sourced items; unsourced or absent items keep it out | PASS | test_cold_template_needs_sourced_items, test_no_capability_inventory_cannot_make_cold_shelter |
| Empty and unsupported inputs produce conservative results without crashing | PASS | test_empty_inventory_no_crash, test_unknown_problem_class_graceful, test_malformed_intake_confidence_stays_finite |
| Default instances isolate memory and recommendation IDs | PASS | test_default_instances_are_isolated |
| Safety incidents and dangerous outcomes quarantine without learning | PASS | test_feedback_safety_incident_quarantined, test_dangerous_failure_quarantines_without_checkbox |
| Eligible feedback engages bounded learning and CMS gates | PASS | test_feedback_success_updates_bounded, test_cms_promotion_gates |
| Consistent feedback moves a ranking parameter by at least half its bound in 500 events | PASS | test_learning_moves_decisions_not_just_state |
| HOPE-lite memory and the elastic meta-learner do not run while their flags are off | PASS | test_learning_modules_off_by_default |
| HOPE-lite memory follows its local squared-error rule, stays inside the total bias bound, and does not wind up | PASS | test_hope_lite_math_and_bound |
| Rollback, replay, restart, anchor mismatch and corruption hold with both learning modules on | PASS | test_learning_modules_transactions |
| Elastic capacity opens, merges and freezes under its declared triggers, and caution falls only on repeated evidence | PASS | test_elastic_capacity_policy |
| Elastic adapters learned in one domain do not reach a domain with no adapter | PASS | test_elastic_context_isolation |
| Expected free energy gives known answers on a settling question, a noisy twin and nothing left to learn | PASS | test_efe_known_answers |
| Transport balances mass, keeps forbidden edges shut, reports critical gaps, and learns only bounded non-safety costs | PASS | test_transport_known_answers |
| The level table fails closed and the permission table refuses safety-critical, reviewed, frozen, unlisted and low-evidence updates | PASS | test_levels_permissions |
| The Max path with flags off is Core, its view leaves Core unchanged, and an adapter failure falls back to Core | PASS | test_max_tier_fallback |
| The Hope block writes through its memories, reads through the static projection, rolls back and stays inside the bound | PASS | test_hope_block_known_answers |
| Native restart retains tested learning, quarantine, and control state | PASS | test_durability_across_restart, test_seen_registry_persists_across_restart |
| Corrupt or stale learning is discarded without partial application | PASS | test_corrupt_snapshot_discarded_without_partial_learning, test_stale_snapshot_discarded_but_seen_preserved |
| Precommit write failure restores memory and permits retry | PASS | test_write_failure_restores_memory_and_allows_retry |
| Sequential stale-writer fixture retains both processed events | PASS | test_stale_writers_merge_processed_events |
| Duplicate outcomes do not relearn or duplicate the audit | PASS | test_submit_outcome_is_idempotent, test_quarantine_and_no_update_are_idempotent, test_audit_outcome_written_once |
| Invalid feedback does not consume a recommendation event | PASS | test_invalid_feedback_does_not_consume_event |
| Ranking API and prose disclose global per-plan momentum scope | PASS | test_m3_api_capability_probe, test_readme_m3_wording_matches_api, test_m3_interference_damping |
| Named cross-domain outputs remain stable after an engaged feedback flood | PASS | test_no_catastrophic_forgetting |
| Semantic anchor changes are detected at boot and forbidden updates rejected | PASS | test_anchor_hash_pinned, test_anchor_boot_refuses_drift, test_anchor_drift_protection |
| Persisted learning is bound to the pinned anchor | PASS | test_persisted_learning_bound_to_anchor |
| Failed updates restore adaptive, momentum, and CMS state | PASS | test_rollback_on_regression_failure, test_regression_exception_fails_closed |
| Rollback reports name failures and rolled-back events remain processed | PASS | test_rollback_report_is_auditable, test_rollback_then_duplicate_is_idempotent |
| Declared future-adapter flags are off by default | PASS | test_max_adapters_off_by_default |
| Clarification prose matches the executed bounded-contrast policy and disabled probabilistic EVSI | PASS | test_readme_l2_wording_matches_flag |
| Evidence/count gates and prose guards reject tested malformed claims | PASS | test_release_gate_negative_controls, test_prose_guard_negative_controls |
| Score components reconstruct the applied decision in tested cases | PASS | test_score_breakdown_matches_applied_decision |
| Declared sensitivity weights are normalized and fallback scoring stays fixed | PASS | test_sensitivity_weight_scenarios_normalized, test_sensitivity_preserves_fixed_fallback |
| Diagnostics expose fragile rankings and retain a dominant fixture | PASS | test_sensitivity_fragile_candidates_flip, test_sensitivity_dominant_candidate_stable |
| Tied winner sets are invariant to candidate ordering | PASS | test_sensitivity_ties_are_order_invariant |
| Sensitivity never reintroduces tested vetoed candidates and handles empty paths | PASS | test_sensitivity_excludes_safety_vetoed_candidates, test_sensitivity_output_contracts_no_eligible_plan |
| Diagnostics preserve tested decisions and learning, applying stored bias once | PASS | test_sensitivity_does_not_change_decision_or_learning, test_sensitivity_retains_bias_once_per_candidate |
| Exact allocation matches independent small integer optima, beats a greedy trap, and is enabled in the actual pipeline | PASS | test_exact_allocation_suite |
| Hazard stops precede every solver; limits and stops ignore retrieval; flags equal evidence; rollback clears flags; broken inputs lose in tested cases | PASS | test_solver_suite |
| Scoped source binding rejects tested identity, unit, date and conflict mismatches; legacy numbers remain assumptions | PASS | test_evidence_qualification_suite |
| Question selection handles complementary unknowns, bounded grids, hazard precedence and read-only probes | PASS | test_decision_question_suite |
| Declared sequences conserve resources and reusable tools and match the small exhaustive permutation oracle | PASS | test_sequence_planning_suite |
| Practical workflows enforce tested source scope, intermediate resources, priorities, deadlines and hazard blocks | PASS | test_practical_tasks_suite |
| Practical-task question benchmarks match independent goal oracles on finite grids | PASS | test_task_question_benchmarks_suite |
| Workflow steps, stops and cautions cite quotes found on the live source pages, and workflow data stays structurally valid | PASS | test_task_catalog_suite |
| New workflows follow hand-worked plans from their sources, including doses, time limits, scarce supplies and stops | PASS | test_workflow_scenarios_suite |
| Context-keyed adaptive ranking | DEFERRED | v1.9:context-scoped ranking and isolation evaluation |
| Entropic transport, expected free energy, a small Hope block and world models, on real outcomes | DEFERRED | v1.9:adapter admission plan |
| Runtime flag-off spies for each future adapter | DEFERRED | v1.9:execution-level adapter coverage |
| Universal forgetting protection and broad memory-tier coverage | WARN | test_no_catastrophic_forgetting, v1.9:broader memory-tier evaluation |
| Calibrated success probabilities and certified generic material performance | DEFERRED | v1.9:held-out outcomes and product-specific engineering qualification |
<!-- END_MATRIX -->

## Local packaging and publication status

The repository is private and Pages is unpublished at the user's request. No deployment or republication is part of this development work. Existing build tooling prepares a local `dist/` artifact; a successful build is not permission to publish.

The source ZIP and git omit the large browser runtime. After extracting a ZIP or cloning, run `npm ci` and `npm run runtime:refresh` before `npm run build`. Refreshing runtime dependencies is a deliberate rebuild.

The local browser app loads from `app.html`. Build staging excludes feedback, virtual environments, Git metadata and private chat history. `npm run verify` checks the exact recursive allowlist, pinned asset hashes, local links, versioned mount URLs and source ZIP members against current source bytes. See the [QC report](docs/QC_REPORT.md) for observed checks and limits.

## Source map

| Location | Responsibility |
|---|---|
| `app.py` | Streamlit interface, examples, clarification flow, results and feedback |
| `macgyver/` | Intake, safety, templates, matching, decision, explanation, memory and regression guards |
| `knowledge/` | Workflow definitions, source quotes and claims, stop cards, problem keywords, materials, aliases, templates, safety rules, questions, substitutions and Reflex guidance |
| `macgyver/tasks.py`, `macgyver/problem_finder.py` | Interpret workflow declarations; match typed problems to stop cards and workflows |
| `config/anchor.json` | Frozen policy and output vocabulary, pinned by canonical hash |
| `config/features.yaml` | Declared future-adapter flags, disabled by default |
| `run_tests.py`, `tests/` | Named behavior tests and release gates |
| `scripts/check_source_quotes.py` | Check recorded quotes against the live pages, reading a dated browser record for sites that refuse scripts; rebuild the step list |
| `web/`, `scripts/`, `dist/` | Project interface, repeatable build/verification and static output |
| `.github/workflows/` | Automated checks and Pages deployment configuration |

## License

The code is under the [MIT License](LICENSE). That does not cover the Velcro and FedEx wording quoted in the app, which belongs to those companies, or the guidance quoted from government sources, which remains theirs to state.

## Probability policy

Heuristic scores are not calibrated probabilities unless explicitly labeled and supported by outcome data. This release does not provide calibrated probabilities.

## Learning policy

Safety-critical parameters are frozen. Automatic adaptation is allowed only for non-safety ranking, clarification, explanation, retrieval, and substitution preferences. The current implementation updates only the specific allowed parameters exercised by its code and tests; this policy does not claim that every listed adaptation is implemented.

## Safety boundary

This tool provides decision support only. In an emergency, contact local emergency services. Do not improvise on gas, fuel, high-voltage, structural, medical, or life-support systems. Do not use a score or a lack of warnings as permission to attempt a hazardous repair.
