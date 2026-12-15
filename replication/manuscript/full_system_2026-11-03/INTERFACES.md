# Pinned interfaces for a full closed-loop computational benchmark

Prepared 2026-11-03 from `git show d9362b7:<path>`. Read-only source inspection; no benchmark outcomes, model training, runtime edits, recruitment or publication. These notes describe feasibility and design choices for the coordinating protocol, not a claim that the richer architecture will win.

## Feasible study object

A genuine end-to-end **MacGyverPipeline mechanism benchmark** is feasible: structured raw intake → actual question selector and answer accumulation → actual template proposal → actual allocation/constraints/admission → bounded ranking → actual recommendation audit → external simulated outcome → `submit_outcome` → real memory/M3/elastic/CMS/regression transaction → next decision. This is more than feeding invented recommendation records directly to MetaLearner.

The fullest simultaneously integrated configuration is: EFE questions + entropic transport + M3/CMS + **one** learned memory (HopeBlock OR HopeLite) + elastic capacity. Fixed hazard checks, anchor, template planner, constraints, ranking bound, evidence admission and fallback remain shared. The template planner is not a learned Hope planner.

**Not integrated into this loop:** Laya votes, Needle retrieval, RLCP audit, H-JEPA, simulator votes and consilience belong to the separate `macgyver.solvers.engine.Engine` surface. TaskWorkbench is another separate path. Calling them independently and appending their outputs would not turn this into a tested full ensemble. Use a title such as “integrated pipeline versus simpler pipeline,” not “all named methods.”

## Construction and exact runtime seams

| Operation | Pinned API / location | Constraint |
|---|---|---|
| Construct | `MacGyverPipeline(kb_dir=..., state_dir=None, learning_modules={...})`, pipeline.py:36–105 | `None` means ephemeral; every arm/replicate gets independent state. Anchor remains pinned. |
| Inject modules | `learning_modules={'hope_lite': memory, 'elastic': elastic}` | Despite the key name, `memory` may be HopeBlockMemory. Empty mapping disables optional memories. Passing modules does not itself turn on Max transport/EFE flags. |
| Deep computation view | `view = pipeline._max_view({'true_optimal_transport': True, 'active_inference_evoi': True})`, pipeline.py:191–200 | Shallow view shares meta/feedback/ledger with pipeline, substitutes matcher and question selector. Regenerate when needed so copied transport cost weights are current. |
| Question/decision turn | `view.run_core_only(raw, _log_feedback=True)`, pipeline.py:229–262 | Returns `type` equal to clarification, blocked, or decision. Only decisions log a recommendation/event ID. |
| Outcome | `pipeline.submit_outcome(event_id, outcome)`, pipeline.py:346–373 | Uses the actual recorded decision and immutable outcome audit, then transaction and regression check. Do not fabricate an alternate plan/score in the record. |
| Current counterfactual | `view.evaluate_state_without_questions(state)`, pipeline.py:314–326 | Actual safety, eligibility and selection; no outcome feedback. Used internally by question selection. |
| Memory model | `HopeBlockMemory.from_checkpoint(path)`, hope_block.py:151–166 | Default configured checkpoint is `~/.cache/macgyver-bot/hope/hope_adam.pt`. Must pin file hash and initial state; do not retrain on test streams or use the post hoc centered read as if deployed. |
| Simple learned memory | `HopeLiteMemory(**config)` | Same predict/update/reset/serialize contract; use instead of HopeBlock, not both. |
| Elastic | `ElasticMetaLearner(**config)`, elastic.py:43+ | Capacity activates only after actual thresholds; instantiation is not evidence of decision influence. |

### Important existing orchestration limitation

`run_max(..., _log_feedback=True)` does **not** audit a successful Max result: pipeline.py:208 always calls the worker's `run_core_only(..., _log_feedback=False)`. The outer flag reaches only the Core-fallback branch at 218. Therefore a successful normal call has no event ID for `submit_outcome`.

The no-runtime-edit route above calls the existing Max view's real `run_core_only` with logging on. This preserves the integrated component computation and feedback loop, but **does not evaluate the thread/deadline/fallback wrapper or its latency guarantee**. State that limitation. Alternatively the protocol could authorize a separately versioned bug fix, then test that new version; do not silently attribute such a fix to d9362b7.

## Multi-turn answer handling

Each call reparses raw input. Keep an accumulated flat raw mapping; a previous `answer=` argument is not remembered automatically. On clarification, use its query ID to find the declared Query, obtain the pre-generated answer for that world/query, validate through `active_inference.apply_answer`, then copy the validated value/confidence and `asked_queries` into the next raw mapping. For system queries use raw keys such as `pressure_level`; for declared task facts use `raw['task_facts'][field]`. Preserve asked-unknown answers so they cannot loop. `state.to_dict()` is nested and is not directly interchangeable with IntakeParser's flat input.

Default maximum questions is three; default completion cap is 512. The supplied four-query knowledge pack only produces meaningful question choice for fluid leakage. EFE is applied after mandatory hazard screening and only when the bounded grid is complete (active_inference.py:51–66). It assumes a uniform completion prior and 0.05 answer noise with its hardcoded losses (efe.py:14–19,97–112); the evaluator must not use those losses as independent truth by definition.

Output extraction: selected ID is `output['decision']['recommended_plan']['option_id']`; the fallback is `stop_and_monitor`. `output['matching']` carries each option's assignments, masses, costs and gaps. `question_analysis` carries selected query, completed grid and model evaluations. Event ID is top-level. Log selected allocation, not merely the option ID, if true utility depends on resource use.

## Knowledge-pack limits and permissible task fixtures

`kb_dir` configures aliases, materials, templates, safety rules, queries, substitutions and evidence records (pipeline.py:49–65). However **it is not a self-contained arbitrary-task interface**:

- Template admission reads `knowledge/template_admission.json` through a module-global path, not kb_dir. It requires a known template ID, exact reviewed instruction hash, at least one used item and sourced item limits (template_admission.py:13–39). The material-limit source is also outside the custom KB. Do not monkeypatch this function to always pass.
- Shipped non-fallback templates are two competing fluid plans and one cold-insulation plan. Only three IDs have admission records. Arbitrarily named synthetic plans are rejected.
- The template planner reads problem-class membership and only three families of preconditions: fluid exclusion, temperature exclusion and allowed pressure (planner.py:73–92). Arbitrary task-fact queries can be parsed but do not affect this planner. A fabricated helpful task-fact dependency would require new architecture code.
- Quantities are shared capacities per option. Exact and Sinkhorn use the same declared demand/capability interface; absent capabilities are forbidden edges. This is a useful allocation seam with actual downstream effect.

**Recommended primary object:** retain the shipped KB and generate bounded inventories, quantities, visible/missing safety facts and answer conditions around its actual choices. Define outcomes in an external, explicitly synthetic world. This can establish an integrated result for this narrow task family; the sparse menu itself is a limitation worth measuring.

**Optional richer mechanism fixture:** a copied KB can extend the existing admitted template IDs' `problem_classes`, vary declared non-safety capability tables/demand amounts, and configure relevant system queries while preserving instructions/admission and frozen safety rules. This exercises existing generic code through configuration. Clearly label it a symbolic configured task pack, list every changed field, hash it, and never present its synthetic material/outcome numbers as physical evidence. Reusing the record's ID/instructions while changing its task semantics does not confer real-world qualification. A new toy admission registry or mocked admission function is a different experimental environment and must be separately declared, not hidden.

## What normal feedback can and cannot adapt

`FeedbackCollector.log_recommendation` retains only problem_class and user_skill_level as intake context (feedback.py:49–59). Read-side `context_from_state` uses the same pair (meta.py:76–88). Question answers, inventory, numeric task facts and ambient temperature are **not** normal learning-context inputs.

HopeBlock's tokenization uses plan ID, domain/problem_class and numeric context; it ignores user skill, and normal pipeline numeric context is empty (hope_block.py:178–183). HopeLite can use the available skill/context encoding, but cannot learn distinctions that the recorded context omits. Do not hand-inject richer context into feedback records while calling the result the shipped loop.

Elastic cells are plan×domain. Opening capacity requires observations of the **same plan in other domains** as well as minimum samples and a residual contrast (elastic.py:156+). In the shipped pack, each plan belongs to only one domain, so meaningful elastic opening is structurally unavailable. A richer configured domain fixture can exercise this; otherwise report zero opened adapters honestly rather than weakening thresholds.

Binary `submit_outcome` updates ranking/M3, optional memory/elastic and CMS, with regressions and rollback (meta.py:391–512). It may update substitution preferences from failure text, but those preferences are not connected to allocation/ranking here. Transport cost learning requires the separate `meta.learn_transport_costs(plan,target,edge_features)` demonstration API (meta.py:598–618); ordinary outcome feedback never calls it. Do not claim end-to-end allocation-cost learning unless the study explicitly supplies and accounts for that additional demonstrated supervision.

Fallback/block should not receive invented success signals for a nonexistent repair. A fallback can be logged as `not_attempted`, which produces no numeric update. Blocked returns have no recommendation event. Real attempted binary feedback uses `success`/`failure`; dangerous failures are quarantined. Guard/update statuses, quarantine, low-memory aggregation and read-side influence should be measured separately.

## Comparator and ground-truth design constraints

Keep all arms on identical intake, frozen policy, template menu, source/admission checks and permitted information. A strong simpler arm is fixed/decision-contrast questions + exact allocator + bounded simple averages. Include the unchanged shipped Core as an additional practical reference. Use explicit component ablations rather than attributing a bundle's difference to one named method.

A fixed-order selector can use the existing `ActiveInferenceEngine.select_next_query(state, evaluator=None)` behavior via a thin comparator wrapper. Replacing the question module for that comparator is an ablation, not a change to the full arm. Likewise memory/bias comparator hooks must be documented; calling a new EMA through a tested interface is a comparator, not evidence that the deployed pipeline already contains it.

The simulator should generate latent task facts and potential outcomes before any arm acts, reveal only requested answers, and draw realized outcomes only for chosen actions. All arms share world/answer/random-number seeds. The full-system arm must receive only its own chosen-action feedback unless a separately labeled full-information training phase gives **every** arm identical extra data. There is no exploration policy in the pinned decision engine, so selective feedback and initial lock-in are real properties, not something to repair silently.

Ground truth must not be 'whatever exact_min_cost selects' or EFE's own declared loss table. One feasible independent world scores delivered capacity under hidden item effectiveness and a predeclared plan/context outcome function, with common exogenous outcome noise. Use an independently implemented small-instance exhaustive oracle where attainable regret is required. Include both aligned and misspecified capability reports, stable and shifted regimes, and prior gaps on both sides of 2B; do not select only worlds tailored to help the richer arm. Root owns final estimand/distribution/analysis choices.

## Minimum engagement evidence before interpreting a result

Without running outcome experiments yet, predeclare counters for real parsed turns; unique questions and their cost; candidate proposals and rejected plans; exact/Sinkhorn calls and assignment differences; non-fallback decisions; feedback audits; successful updates/rollbacks/quarantines; memory writes; adapters opened; low-memory aggregation; applied bias magnitudes; and action changes attributable to each enabled component. Record caps, invalid-state fallbacks, exceptions and elapsed time. An enabled flag or nonzero parameter alone is insufficient.

Pin the exported source tree, custom KB if any, checkpoint, all initialization settings and seeds. Retain complete per-episode diagnostics in the private experiment folder. Do not alter manuscript claims until the agreed protocol has been frozen and the results inspected with its declared limitations.
