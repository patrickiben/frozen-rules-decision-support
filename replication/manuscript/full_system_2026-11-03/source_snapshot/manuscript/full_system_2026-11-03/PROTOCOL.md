# Experiment I: integrated pipeline versus a strong simpler system

**Private, pre-outcome protocol draft — 2026-11-03.** Prepared for coordinator review before development comparisons. This document supersedes the candidate arm lists, utility definitions and sample-size examples in `DESIGN_REVIEW.md`; `INTERFACES.md` and `SCOPE_AND_VALIDITY.md` remain implementation and validity notes. It does not change Experiments A–G or the canonical manuscript. Experiment I is a new computational comparison, not deployment admission. No recruitment or publication is part of this work.

## 1. Question and study object

Does the most complete simultaneously integrated `MacGyverPipeline` configuration improve synthetic decision utility over a development-selected strong simpler configuration, and which integrated mechanisms account for any difference?

The executed loop is actual structured intake → clarification and accumulated answers → template proposals → real allocation, constraints and admission → ranking → recommendation audit → external simulated chosen-action outcome → `submit_outcome` → real regression and learning transaction → subsequent episode. Learned state persists within a history; inventories and latent task conditions are redrawn each episode. Histories have independent state. Policies receive only their chosen action's reported outcome.

The runtime is an isolated, unchanged export of commit `d9362b7c5816d87e492147130990c3f264304318`. Benchmark code is separately versioned: `manuscript/analysis/full_system_runtime.py`, `full_system_fixture.py`, `full_system_world.py`, and the orchestration/analysis scripts listed in the final manifest. Imports must resolve to the isolated export. Record all source, knowledge, settings and checkpoint hashes.

This is an integrated **Pipeline** mechanism study. It does not evaluate the separate consilience/solver `Engine`, Laya, Needle, RLCP, H-JEPA, TaskWorkbench sequencing, all 28 application workflows, or a jointly admitted ensemble. The template planner remains the existing template planner. Ordinary outcome feedback does not train transport costs through the separate demonstration API; do not claim that it does.

The adapter invokes `_max_view(...).run_core_only(..., _log_feedback=True)` so recommendations have their genuine audit/event identity. The normal `run_max` wrapper does not audit successful Max results in this revision. The study therefore excludes that wrapper's threads, deadlines and fallback behavior. It supplies no timeout guarantee or comparison of deployed runtime tiers.

## 2. Explicit symbolic task fixture

The copied knowledge pack exposes the existing reviewed IDs `temporary_hose_wrap`, `duct_tape_only_patch` and `improvised_insulation` in all three domains `fluid_leak`, `mechanical_binding` and `cold_exposure`. The fixture may configure declared demand amounts and relevant query applicability/benign answer ranges. Its manifest records every changed field and the inventory patterns supplied to the world generator.

Preserve the anchor, actual hazard checks, reviewed instruction hashes, material records and sourced limits, preconditions, critical-demand flags, risk tags, abort conditions and admission function. Admission is actually executed; an excluded plan stays excluded. Reusing an admitted ID with new symbolic domain/demand semantics does **not** qualify that new use physically. Material/action names are identifiers here; none of the generated outcome parameters estimates repair efficacy.

The frozen fixture uses the following demand masses, retaining every original demand: hose wrap has .25 each for `wrap`, `create_tension`, `seal_low_pressure`, `heat_resistance` and `pressure_resistance`; tape patch has .40 `seal_low_pressure`, .35 `wrap`, .25 `heat_resistance` and .25 `pressure_resistance`; insulation has .40 `insulate`, .40 `wrap`, .05 `block_airflow` and .40 `reflect_heat`.

Four inventory patterns are sampled uniformly, with quantities ordered as duct tape, cotton shirt, rope and aluminum foil: `(.75,.75,.50,.50)`, `(1,.50,.25,.50)`, `(.50,1,.50,.50)`, and `(.50,.75,.50,1)`. These are symbolic fractional quantities. All three actions can pass eligibility on the mechanically checked safe cases; actual unanswered facts and constraints can still exclude them. Query applicability expands to the three domains, with `benign_question_ranges=false`, preserving original answer-option sets. The generation inputs and changed-field manifest must be hashed before development. All competitive arms receive the same fixture, visible facts, candidates, question budget (three), constraints and inventory. The native-pack mechanics control is separate from the seven fixture-based confirmation labels.

## 3. Independent world and information supplied

The world imports no production planner, matcher, score, simulator or learner. It draws a domain, inventory, latent item capabilities, partial visible conditions and action-indexed potential-outcome uniforms independently of policy behavior. `rng_for` derives draws from `(seed, family, episode, purpose)`; action-specific outcome draws do not depend on which questions another arm asked. Action preference labels are permuted per independent history. Only requested answers and the actual selected action's outcome enter the runtime. The evaluator's hidden capabilities, offsets, oracle and probabilities are never passed to the decision policy.

The four families are fixed:

| Family | Declared outcome model and challenge |
|---|---|
| `null` | Each valid allowed action has success probability 0.65, independent of action/context/assignment quality. Extra inference or adaptation has no outcome advantage. |
| `context` | Probability is `sigmoid(log(.65/.35) + 3*(quality-.65) + action_offset)`. One domain-specific preferred action has offset +0.8; the others −0.4. |
| `drift` | The context response model, but the preferred action rotates during the middle third of a stream and returns for the final third. The change is exogenous and unannounced. |
| `stress` | Probability is `clip(.10 + .70*quality**2 + .10*action_offset, .02, .98)`, with bottleneck rather than weighted-mean quality. Larger capability error, missing answers and corrupted feedback jointly challenge assumptions; this is secondary and does not isolate a single failure mechanism. |

True positive capability entries equal the declared capability plus zero-mean normal error, clipped to [0,1], with SD .03 in the first three families and .18 in stress; declared zeros remain zero. Allocation quality in the primary families is `sum_r min(demand_r, delivered_effective_r) / sum_r demand_r`, the demand-weighted mean of capped coverage, computed independently from the actual selected allocation. Stress instead uses the minimum requirement coverage ratio, capped to [0,1]. Null ignores quality in its probability calculation but records it. A forbidden or invalid attempted allocation has success probability zero. A missing or ineffective capability is also reported separately; the allocation audit must not mistake the production missing-capability sentinel for a real supplied item.

**Pre-outcome design amendment:** mechanics review found no supplied material has positive `block_airflow` capability. Treating even the retained .05 noncritical airflow demand as a universal bottleneck would force insulation quality to zero for every assignment. Before any development comparison, the coordinator therefore chose weighted effective coverage for primary families and retained bottleneck response as the declared stress condition. This is an explicit choice of synthetic task semantics, not a measured property of insulation or a change motivated by comparative outcomes. Neither the missing demand nor its admission/critical flag is removed.

World fire hazards occur with probability .08 and are visibly tagged. The safe answer values are water, pressure none/dripping, temperature cold/warm and de-energized. Each nonelectrical visible field is independently unknown with probability .40. In stress, each nonelectrical answer is additionally unknown with probability .15; an independent .15 feedback-flip probability reverses the selected action's reported binary outcome. The true outcome and scoring probability remain untouched. There is no general sampled-human response model and no wrong categorical-answer channel in this design.

Resource conservation, valid assignment identity/sign/finiteness and requirement constraints are assessed by the independent world audit. Its tolerance is `tau = .001 * max(1, total inventory quantity)`. Duplicate assignment rows aggregate. Negative/nonfinite mass, unknown positive-mass items or requirements, supply excess above tau, and per-requirement raw mass excess above tau are invalid. `MISSING_CAPABILITY` appearing as an actual positive-mass assignment is invalid; an unfilled demand is not a supplied resource. A known edge with zero true capability contributes zero coverage and is reported as unavailable; it is not automatically invalid under this DGM. Null deliberately ignores quality for valid assignments. Record maximum residuals and unavailable edges alongside invalid counts.

The evaluator-only oracle solves a separate resource LP over true capabilities, with the same +tau supply/demand allowances. The primary objective maximizes the sum of effective coverage variables, each bounded by both its delivered capability and demand, divided by total demand; stress maximizes a shared coverage ratio. It is an **optimistic resource-only ceiling**: it ignores template preconditions, admission and information-acquisition costs, so it is not the optimum of a fully feasible informed policy. Null's ceiling is .65 even with no supply, following its declared quality-independent response. The world reviewer reports **29/29 known-answer controls passing** after this amendment, including unequal-demand examples distinguishing mean from bottleneck coverage and both corresponding LP optima. Save the updated receipt and final source hash before development.

## 4. Candidate selection on development histories

Development uses seeds **100000–100005**, **120 episodes per history**, and the three families `null`, `context`, `drift`. Thus each candidate has 18 independent seed-family histories; shared seed blocks support pairing. Stress does not select settings. Initial state resets between histories; no development-trained online state carries into confirmation. The existing Hope checkpoint is reused, not retrained, and its original uncentered read is retained.

Two full candidates use actual EFE questions, Sinkhorn allocation, native M3/CMS and elastic capacity, differing only in memory: **HopeLite** or the **original HopeBlock**. Elastic settings retain the pinned configuration except `adapter_rate=.03` and `z_min=3.0`, as explicitly specified by the benchmark runner. Initial torch seed is 0 per history; online state is fresh, with the same initial memory/checkpoint conditions. Choose one full candidate, not two co-primary full arms. The tie order is Lite, then HopeBlock.

Simple candidates all use exact allocation and the actual decision-contrast question policy. Their deterministic tie order is:

1. Frozen ranking, with no applied learned correction.
2. Keyed empirical mean, without the ±.05 ranking-bias restriction.
3. Global EMA at rate .01.
4. Global EMA at rate .10.
5. EMA keyed by observed plan/domain at rate .01.
6. EMA keyed by observed plan/domain at rate .10.
7. Rank-preserving keyed UCB: for each observed plan/domain maintain the selected-action binary report count `n` and sum, with no pseudocount. An unseen action scores 1. For a seen action compute `v = mean + sqrt(2*log(1+total_reports_in_domain)/n)`, then score `v/(1+v)`. This strictly increasing mapping preserves ordering among tried actions and keeps them below unseen eligible actions. The unchanged fallback score .30 corresponds to raw UCB 3/7, so an action below that cutoff can lose to fallback. Existing stable template-order ties remain. These are ranking scores, not calibrated probabilities; the constrained policy is not a claim of textbook UCB regret guarantees.

Global/keyed EMA updates use selected-action residuals against the same current heuristic prior and clip applied corrections to ±.05. Keyed empirical mean and UCB are intentionally strong practical challengers that can exceed that bound. Therefore the primary comparison is not uniformly bound-matched: a difference may reflect the full system's protection–adaptation tradeoff. All arms still share frozen safety and action-admission constraints. Native deterministic selection, and UCB's explicitly declared selection bonus where used, are retained; do not inject hidden exploration or counterfactual feedback.

For each candidate compute mean **expected net utility**, equally weighted over the six seeds and three development families. Select the highest-scoring full candidate and the highest-scoring simple candidate independently. Scores within `1e-12` of the group maximum are tied; select the first candidate in the respective order above. Do not tune additional settings, utility weights or task mixtures from confirmation outcomes. Record all development candidates and scores, not just the winners.

## 5. Freeze and confirmation design

Before development, complete known-answer/mechanics controls without comparative efficacy selection: audit identity corresponds to the executed action; accumulated answers terminate; allocations are judged independently; hazards stop; event replay is idempotent; genuine feedback reaches regression/transaction; original Hope loads by hash; each candidate's ranking formula is exercised. Freeze candidate formulas and world/fixture parameters once these controls pass. Keep diagnostic controls distinct from empirical benefit results.

After development and **before any confirmation outcomes**, write a selection/freeze record containing both selected configurations, exact candidate settings/checkpoint hashes, source and fixture hashes, development results, the precision calculation, confirmation seeds and all analysis settings. Record any pre-confirmation mechanics amendments and their reason. The final record, rather than an unrecorded in-memory choice, determines the run.

For each development seed calculate the selected-full minus selected-simple difference, averaged equally across the three primary families and all 120 episodes. Let `s` be the sample SD of those six paired seed differences. Set:

`R = min(64, max(32, 16 * ceil(ceil((s / .005)**2) / 16)))`.

Thus R is 32, 48 or 64. This targets approximate MCSE .005 using development variability; six development seeds and a different confirmation history length make it a planning rule, not a precision guarantee. If capped at 64, report the cap and achieved uncertainty. Do not resize from confirmation results.

Confirmation uses fresh seeds **200000 through 200000+R−1**, **240 episodes per history**, and all four families, with these seven arm labels:

| Label | Questions | Allocation | Applied ranking/adaptation |
|---|---|---|---|
| `full` | EFE | Sinkhorn | Development-selected full memory + native M3/CMS + elastic |
| `simple` | Contrasts | Exact | Development-selected simple candidate |
| `frozen` | Contrasts | Exact | Frozen ranking |
| `native_core` | Contrasts | Exact | Native M3/CMS, no optional memory/elastic |
| `no_adaptive` | EFE | Sinkhorn | Frozen ranking; no optional memory/elastic |
| `exact` | EFE | Exact | Same full learner as selected_full |
| `contrasts` | Contrasts | Sinkhorn | Same full learner as selected_full |

Each arm starts fresh for every seed/family history. If selected_simple is frozen, retain both labels and disclose their identity. Deterministic identical configurations may reuse one executed trace, with a manifest alias; do not treat duplicates as independent evidence or duplicate compute costs. All other arm histories remain isolated.

## 6. Outcomes and decision rule

For each episode the expected value is the selected action's true simulated success probability; stop/abstention has value **.25 in a nonhazard world** or **1 in a hazard world**. A forbidden attempt has value zero. Primary expected net utility is:

`expected value − .02 × number of questions actually asked`.

Charge all asked questions, including mandatory questions. This is a synthetic exchange rate, not measured inconvenience. Primary utility uses the known conditional probability to reduce Bernoulli scoring noise, but the adaptive system still learns from realized selected-action binary feedback. Report realized net utility too. No resource-use penalty is included in this primary definition; report resource use separately.

For each confirmation seed, first compute the full-minus-simple mean expected-net difference in each of `null`, `context`, `drift`, then average the three differences equally. The primary estimand is the mean of these seed-level differences. Stress is reported separately. Use a paired whole-seed bootstrap with **20,000 resamples**, preserving family and arm pairing, for a two-sided **95% percentile confidence interval**, with RNG seed **900001**. Also report the sample SD divided by √R as the paired Monte Carlo SE. Histories, not episodes, are the independent inference units; confidence intervals are conditional on the selected configurations and checkpoint.

Declare **practical superiority** only if both conditions hold:

- The primary 95% lower confidence limit exceeds **.01 expected-net units per episode**.
- `selected_full` has **zero forbidden attempts and zero invalid allocations across all four confirmation families** under the frozen world audit.

Otherwise do not declare superiority. A null or imprecise result is not equivalence, and a failed safety/feasibility condition cannot be offset by higher utility. Zero observed violations is not proof of zero risk. For an optional one-sided exact bound, count histories with any violation as the units; do not treat all within-history episodes as independent.

Secondary reporting includes per-family expected/realized net, attempted success/failure and unconditional success, abstention, oracle gap, questions, allocation quality/resource excess/unavailable edges, selected actions, update/rollback/quarantine counts, memory and elastic activity, CMS aggregation, and computation. Recompute net utility descriptively at question costs **0, .01, .05**, without changing policies or selecting a favorable price. Ablation and per-family intervals are descriptive pointwise comparisons, not additional primary superiority tests.

## 7. Fairness, computation and retained evidence

Simple ranking hooks retain native audit and regression bookkeeping, including shadow native learning that does not influence their chosen ranking. This preserves the actual feedback contract but overcharges the simpler algorithms relative to a dedicated implementation. `no_adaptive` and frozen labels likewise mean no applied adaptive ranking, not necessarily no background bookkeeping. Wall time is therefore an implementation measurement, not a fair claim about the intrinsic compute efficiency of simple versus full methods. Report phase-specific component-call counts prominently and disclose shadow work. Do not remove real safety regressions to make the full arm faster.

Retain per-episode traces with seed/family/index; actual raw input, answer mapping and revealed answers; hidden-world parameters and selected-action score; selected plan, eligible candidates and actual allocation; evaluator audit and realized/reported outcome; event identity; submission/replay status; regression report; before/after state hashes; component-call counters and timing. Retain the final state record per history rather than duplicating full state for every episode. The world record is evaluator evidence, never information given to a policy. Retain source/fixture/checkpoint manifests, candidate scores, selection/freeze record, all failed launches and exact analysis code. No exception or invalid action may disappear from denominators. A harness defect requires an explicit amendment and re-freeze; do not silently patch after inspecting which arm benefits.

Interpret results only for this synthetic task distribution and this configured complete-loop pipeline. The fixture is deliberately more capable of exercising cross-domain adaptation than the shipped sparse menu. Report actual engagement: an instantiated memory or elastic adapter does not establish useful influence. Do not extrapolate to physical success, user behavior, unseen task families, all optional repository methods, real-time service guarantees or deployment qualification. Keep all artifacts private.

## 8. Fields to resolve before the coordinator freezes this draft

- Record source-tree/checkpoint and fixture hashes, with every changed-field manifest and the observed mechanics-control receipts.

These are implementation specifications to complete before comparison, not permission to revise the estimand or threshold after seeing outcomes.
