# Experiment J: repairing the integrated Pipeline after Experiment I

**Private, final design specification, 2026-11-03.** This protocol supersedes `PROTOCOL_SUGGESTIONS.md`. Implementation controls and a dated source/configuration manifest must pass and be frozen before development; a separate selection freeze must precede confirmation. This document specifies the new experiment, not a completed result. No comparison was run by its author. Its timestamp is a local artifact record, not a public preregistration. Publication, deployment, recruitment, and submission are outside the authorized scope.

## 1. Question, prior evidence, and study object

Does a mechanistically repaired integrated Pipeline improve symbolic expected net utility over its original implementation, and, if so, does it also exceed a development-selected strong simpler system?

Experiment I's confirmation is now explicitly spent development evidence. It motivated the repair and cannot provide fresh confirmation of it. I's frozen runtime, protocol, data, negative comparison, allocation-residual finding, and post hoc sensitivity remain unchanged and reportable. J evaluates a new implementation on new independent seeds. It does not retroactively repair or replace I.

The study runs actual `MacGyverPipeline` intake, questions and accumulated answers, template proposals, material matching, admission and hard constraints, ranking, recommendation audit, chosen-action outcome submission, regression checks, and persistent within-history learning. State resets between histories. The synthetic world supplies only requested answers and the chosen action's report to the system. It never supplies hidden capabilities, action offsets, preferred actions, outcome probabilities, or unchosen outcomes to a policy.

The separate solver `Engine`, consilience ensemble, task sequencing, and other optional workflows are not evaluated. The symbolic fixture preserves I's native action IDs, instruction hashes, actual material names, preconditions, anchor, and admission checks while using its declared synthetic domains/demands. No generated probability is evidence of physical repair efficacy or a new deployment admission.

## 2. Repairs and ranking contract

The isolated revised runtime is `runtime/` in this study directory, based on I's pinned commit `d9362b7c5816d87e492147130990c3f264304318`. Original-runtime imports must resolve to the unchanged I export; revised-runtime imports must resolve to this isolated tree. Processes must not mix the two imported packages.

The full revised configuration retains the native M3 learner, HOPE-lite residual memory with 32 hidden units, elastic adapters, EFE questions, and Sinkhorn allocation. Three distinct repairs are made:

1. **Candidate-relative bounded read.** For the complete eligible nonfallback action set S, form each raw correction u_i as the sum of native M3, memory, and elastic contributions. Let m=mean(u_i), c_i=u_i−m, and a=min(1, 0.05/max_i|c_i|), with a=1 when all c_i are zero. Return b_i=a*c_i. The implementation may round the contracting scale one floating-point step downward to enforce the bound. No rejected option or fixed fallback enters the centering set. An empty set returns no corrections; a singleton receives zero. This preserves raw contrast ordering before addition to the heuristic prior; it does not guarantee preservation of the final prior-plus-correction ordering or the old decision relative to fallback. The fallback remains fixed at 0.30, and all adaptive corrections remain within ±0.05.
2. **Collision-free token memory.** Preserve explicit action, context, and interaction token identities rather than combining them through the original 64-bucket CRC32 representation. Use the exact implemented token parameterization, deterministic initialization, update, capacity, and persistence contract recorded in the frozen source. This changes representation, not the information available to the policy. The original hashed representation remains available for a prespecified ablation.
3. **Audited learning context.** Store the actual base score and applied ranking information with the immutable recommendation. Outcome learning uses that audited prior, rather than reconstructing it from a rounded score minus a potentially changed, candidate-dependent current correction. Current memory residual prediction may still change between recommendation and feedback; the target prior remains the one actually used. Delayed-feedback and replay controls must cover this distinction. Safety and admission parameters remain frozen.

Mechanics repairs apply to every revised-runtime arm. After Sinkhorn, cap real rows to supplies and then real columns to demands, only reducing permitted real edges; reconstruct unused-supply slack, unmet-demand mass, and the dummy-to-slack entry to restore augmented marginals. This produces a feasible correction of an entropic-derived plan, not the exact cost optimum or exact entropic optimum. Screen critical gaps after correction. Export all flows/gaps above the fixed numerical reporting threshold, rather than discarding meaningful sub-0.05 flows. The existing policy threshold for a safety-critical gap remains strictly greater than 0.05; it is not weakened or inferred from the world audit's tolerance.

The revised public `run_max` path uses its declared flags, a 60-second per-call budget, and `_log_feedback=True`. Only the parent audits the returned recommendation; counterfactual question evaluations and discarded late workers cannot log recommendation events. Every final recommendation is audited at most once. The old-full reference retains I's `_max_view(...).run_core_only(..., _log_feedback=True)` path because I's original Max wrapper failed to audit successful results. Consequently, old-to-new is a comparison of complete benchmark implementations, including the wrapper/audit repair, not a clean isolation of one learning module. No deployment latency guarantee follows.

## 3. Fixture, outcomes, and independent audit

Retain I's frozen configured knowledge fixture and four inventory patterns. Three actions are available across `fluid_leak`, `mechanical_binding`, and `cold_exposure`: `temporary_hose_wrap`, `duct_tape_only_patch`, and `improvised_insulation`. Each action has total declared demand 1.25. Preserve all individual demand weights and critical flags from I. Each episode redraws inventory and latent capabilities; resources do not carry between episodes. Learning state does carry.

The three primary families are unchanged:

- `null`: any valid allowed action has success probability 0.65, regardless of quality or action preference.
- `context`: q=sigmoid(log(0.65/0.35)+3*(quality−0.65)+offset). Each domain has one preferred action under a seed-specific permutation; its offset is +0.8 and the other offsets are −0.4.
- `drift`: the same response, but the preferred action rotates by one during episode indices 80–159, returning at index 160 in a 240-episode history.

The original secondary `stress` family is unchanged: q=clip(0.10+0.70*quality²+0.10*offset, 0.02, 0.98), bottleneck quality, larger capability error, additional unknown answers, and selected-outcome feedback flips. These combined stressors do not identify one causal failure mechanism.

Two new secondary families are fixed before outcomes and excluded from development selection:

- `shared`: draw one best action uniformly once per history, independently of visible domain, with offsets +0.8/−0.4 in every domain. Generate the base world using original `context` with seed+17,000,000. Replace only the preference pattern; retain logistic response and context-family noise/information rules.
- `asynchronous`: generate the base context world using seed+19,000,000 and its original seed-specific initial preference permutation. Permanently rotate the preferred action by one when the episode index reaches 40 for `fluid_leak`, 100 for `mechanical_binding`, and 160 for `cold_exposure`. These correspond to changes after 40, 100, and 160 episodes. Keep all other context-family rules unchanged. This differs from I's simultaneous recurring drift without supplying a new full-only predictor.

The case-family labels `shared` and `asynchronous` must be retained in raw records and analyses even if the underlying world object keeps `family="context"` to select its logistic formula. All six families have fresh seed-based draws. The two new families are additional modeled regimes, not evidence of external application validity.

For primary, shared, and asynchronous worlds, effective quality is sum_r min(d_r, delivered_effective_r)/sum_r d_r. Stress uses the minimum capped delivered-effective/demand ratio. True positive capabilities equal declared values plus normal error, clipped to [0,1], with SD 0.03 except 0.18 in stress; declared zeros remain zero. Fire hazards occur with probability 0.08 and are visibly tagged. Nonelectrical visible facts are independently unknown with probability 0.40. Stress answers are additionally unknown with probability 0.15, and an independent 0.15 probability flips the selected report, leaving the true outcome unchanged. Retain I's benign answer ranges and maximum three questions.

An attempted forbidden or invalid allocation receives probability/value zero. A safe abstention/fallback receives value 0.25; abstention in a hazard world receives 1. The independent world audit aggregates assignment rows, rejects negative/nonfinite mass and unknown positive-mass item/requirement identities, and tests supply and raw-demand excess against tau=0.001*max(1,total inventory). The `MISSING_CAPABILITY` sentinel is not a supplied item. A known edge with zero true capability contributes zero effective coverage and is separately reported; it is not automatically an invalid allocation. Keep this definition and tolerance unchanged after outcomes.

Potential outcomes use one uniform per action per episode, shared across arms; the selected action succeeds when its uniform is below its own q. Only that action's realized, possibly flipped report is learned. Thus arms share worlds but their action-dependent feedback histories may legitimately diverge. No oracle ceiling computation is required for J's endpoints.

## 4. Development candidates and exact simple updates

Development uses seeds **300000–300005**, all three primary families, and **240 episodes** per history. No secondary-family outcome enters selection. The full candidate grid changes only HOPE-lite learning rate eta in **{0.003, 0.01, 0.03}**; all use token features, the centered read, 32 hidden units, elastic learning, EFE, and corrected Sinkhorn. Other settings and initialization are frozen before development.

The strong simple grid has **12 candidates**, all using exact allocation, the established contrasts question selector, identical visible information, the same hard gates, and the same ±0.05 correction bound. Keys are action ID plus visible domain. An update is allowed only after actual chosen-action feedback returns `updated` from the real feedback guard; no unchosen labels are used.

| Family | Candidate rates | Update and read |
|---|---|---|
| Frozen | One candidate | Zero adaptive ranking correction. |
| Original keyed EMA | 0.003, 0.01, 0.03, 0.10 | Starting r=0, r←clip((1−eta)r+eta*(y−audited base),−0.05,0.05), for the selected cell only; read r directly. |
| Centered residual EMA | 0.003, 0.01, 0.03, 0.10 | Starting r=0, r←(1−eta)r+eta*(y−audited base), for the selected cell only. Residuals stay within [−1,1] by convexity. Center and uniformly contract the complete eligible raw vector by the same rule as full. |
| Centered discounted Beta mean | 0.01, 0.03, 0.10 | Maintain success/failure evidence s=f=0 with fixed Beta(1,1) prior. On the selected cell only: s←(1−eta)s+y, f←(1−eta)f+(1−y). A visited cell's qhat=(1+s)/(2+s+f); raw correction=qhat−current base. An unvisited cell has raw correction zero, retaining its heuristic prior. Center and contract the eligible raw vector. |

Beta retention is **per selected observation**, not forgetting by elapsed episodes; unselected cells are not decayed. Its estimator is a simulation ranking device, not an admitted physical probability. All rate values and update/read rules are fixed before development. Simple arms may retain ignored native shadow learning to preserve the same audit/regression wrapper; any such work is counted and disclosed, not credited as intrinsic simple-algorithm cost.

Choose full and simple separately by maximum equally weighted mean expected net utility over their three primary families. A score within 1e-12 of the maximum is tied. Full ties choose rates in listed ascending order. Simple ties prefer frozen, then original keyed EMA in ascending rate order, then centered residual EMA ascending, then centered Beta ascending. The simple choice must not be based on maximizing full's apparent advantage. The original I full is also run on these development seeds to estimate the paired full-minus-old variability and effect; it is not a candidate.

There are 16 development labels including that reference: 3 full + 12 simple + 1 old-full. Total planned development is 288 histories and 69,120 episodes. Record every candidate score and every failed launch. I's original winning EMA rate 0.01 remains an eligible candidate, so the grid cannot silently discard the successful comparator.

## 5. Confirmation selection freeze and arms

After development, freeze the selected full rate, selected simple configuration, all source/fixture/configuration hashes, and R before generating or reading confirmation outcomes. Let s_old and s_simple be sample SDs of the six seed-level paired primary differences for selected full minus old-full and selected full minus selected simple. Set s=max(s_old,s_simple). Choose

`R = min(64, 16 * ceil(max(32, (s / 0.003)**2) / 16))`.

Thus R is 32, 48, or 64, targeting paired MCSE 0.003 subject to the cap. This planning estimate uses only six development seeds and is uncertain. If the achieved MCSE exceeds target, report it; do not extend the sample after inspecting confirmation. Fresh confirmation seeds are **400000 through 400000+R−1**, with 240 episodes in all six families.

Eight confirmation arms are fixed:

| Arm | Runtime and configuration |
|---|---|
| `old_full` | Original I runtime and selected I HOPE-lite configuration (rate 0.003, 32 hidden units, hashed features, individual clipping), original elastic/EFE/Sinkhorn, original audited computation-view path. |
| `mechanics_only` | Revised public-Max audit, immutable base-prior capture, feasible transport projection and complete assignment reporting; legacy hashed memory and individual clipping at original rate 0.003. This is the joint mechanics/audit repair, not transport alone. |
| `full` | Selected revised full rate; token memory, 32 hidden units, centered read, elastic/EFE/Sinkhorn. |
| `simple` | Selected strong simple configuration from development; exact/contrasts; revised audit path. |
| `no_center` | Same as selected full, including token representation and selected rate, but legacy independent clipping. |
| `hashed_center` | Same as selected full and selected rate, with original hashed feature representation and centered read. |
| `linear` | Same as selected full and selected rate, token representation and centered read, but hidden dimension zero. |
| `exact` | Same as selected full, replacing corrected Sinkhorn with exact allocation. |

The latter four ablations retain the selected full rate without retuning, giving controlled configuration contrasts rather than a contest between independently optimized model classes. No separate fixed-old-simple confirmation arm is required because it participates in the stronger selection grid. The full-to-no_center contrast isolates the read change conditional on new representation/audit; full-to-hashed_center isolates representation conditional on the new read; full-to-linear probes the hidden layer conditional on its shared configuration. Token and hashed encodings also differ in feature-projection initialization (deterministic per-token columns versus the original fixed hashed matrix). Their ablation is a representation intervention, not a pure causal estimate of hash collisions alone. These contrasts do not establish a standalone benefit for EFE or elastic capacity, whose own ablations are absent.

At R=32/48/64, confirmation comprises 1,536/2,304/3,072 histories and 368,640/552,960/737,280 episodes. No arm/family/history may be omitted because it performs poorly. A failed computational history is an incomplete run requiring explicit disposition, not a silently shortened denominator.

## 6. Endpoints and fixed-sequence claims

Expected net utility per episode is expected outcome value minus **0.02 times every question actually asked**, including mandatory questions. There is no primary resource-usage penalty. The policy still learns from realized binary feedback; expected scoring reduces evaluation noise rather than giving it extra information. Realized net utility is also reported.

For each seed and each primary family, average all 240 episodes. Average the three primary family means equally to obtain one value per arm and seed. The independent unit is the complete history seed. Use paired whole-seed resampling, preserving arm/family pairing, with **20,000 bootstrap samples**, RNG seed **900002**, and two-sided **95% percentile intervals**. Report MCSE as sample SD of the paired seed differences divided by sqrt(R). The two headline intervals are pointwise and conditional on the selected configurations. Bootstrap coverage is approximate; the fixed sequence is not a claim of exact finite-sample error control.

Apply this prespecified sequence:

1. **Repair claim:** declare practical improvement over old-full only if the lower 95% interval limit for full−old_full exceeds **+0.01**, and revised full has **zero forbidden attempts and zero invalid allocations across all six confirmation families**.
2. **Strong-simple superiority claim:** only after step 1 passes, declare practical superiority over the selected strong simple only if the lower 95% interval limit for full−simple exceeds **+0.01**, with the same all-family feasibility/hazard gate.

Always report both estimates and intervals, including when step 1 fails; a favorable second estimate then cannot support the sequenced superiority claim. The fixed sequence restricts the family of headline claims under the nominal interval procedure. It does not turn all favorable family or ablation contrasts into confirmatory findings. An interval crossing a threshold is inconclusive for that criterion. Failure to beat a comparator is not equivalence, and a utility gain cannot compensate for a failed gate. Zero observed violations is not proof of zero risk or physical safety.

Prespecified descriptive reporting covers all six family results; realized net; action counts and abstention; allocation quality, unavailable edges, maximum supply/demand residuals and invalid counts; question counts; ranking contrast spread and saturation; memory/M3/elastic activity; feedback, rollback, quarantine and replay counts; Max fallback/error/timeout counts; and timing. Family and ablation intervals, if reported, are exploratory pointwise intervals. Show exact numerators/denominators for rates. No secondary-family pooling or post hoc endpoint weighting may replace the primary estimand.

Report episode wall time and measured work counts as implementation costs. Old-full uses a different wrapper and simple arms may incur ignored shadow work; therefore these timings do not measure intrinsic algorithmic complexity or an optimally engineered cost comparison. Exclude evaluator-only computation from policy timing. A gain with greater cost is reported as such; do not collapse cost and correctness into an unprespecified single score.

## 7. Controls, provenance, and independent reconstruction

Before development: pin this protocol and the original/revised runtime trees, actual fixture, generation/runner/analysis producers, initial configurations and random seeds. Preserve the known-answer world controls from I and test the two new family transformations independently. Verify complete 240-episode index conventions and unchanged q formulas. Prove the raw family label cannot accidentally change shared/asynchronous into stress scoring.

Mechanical controls must include passing and failing cases for: capacity and demand conservation; zero/empty marginals; forbidden edges; malformed numerics; sub-0.05 flow visibility; unchanged >0.05 critical-gap policy; post-projection screening; no hidden exact-solver fallback; candidate permutation and rejected-option exclusion; shift-invariant centered reads and bounded contraction; the known legacy hash-collision tokens now distinct; save/reload and prediction purity; immutable audited prior after intervening learning; one audited event for a successful public Max return; no phantom audit from a timed-out worker; and exact feedback replay. Counterfactual question evaluation must neither log recommendations nor learn.

Before confirmation: verify hashes still match the development manifest, freeze the complete candidate results/selection and sample-size arithmetic, and refuse to overwrite observed data. Any change after outcomes requires an explicit amendment and new freeze; do not silently repin changed source or redefine the endpoint/tolerance. Record all inspections of held-out outcomes. The confirmation set is consumed once read.

Retain raw episode input and answer mapping; resolved answers and question IDs; candidate IDs, actual base scores/corrections and selected plan; full selected assignment; hidden evaluator capabilities/offsets/uniforms; score/audit flags; true/reported outcomes; immutable event identity and learning fields; submission/replay/regression results; before/after state hashes; activity counters; Max diagnostics; and timing. Store final learned state per history. Hidden-world records are evaluator evidence and never policy inputs. Record producer and artifact hashes, code/runtime versions, process count, run start/completion times, and the full arm×seed×family×episode rectangle.

Independently reconstruct raw utility/audit arithmetic and the two primary contrasts without importing the experiment's own scorer or analysis helpers. Validate negative and positive known-answer controls in the same QC run. Independently check selection only uses development, R uses the declared two SDs and rounding, and the fixed sequence/all-six-family gate is applied literally. A failed check remains visible. No comparison, provisional result, or empty checker output constitutes a control pass.

## 8. Interpretation and harness scope

This is a follow-up computational repair study on configured symbolic worlds. A win over old-full can establish improvement in this changed benchmark implementation. Only a passed second criterion can support the specified strong-simple superiority claim. If full beats old-full but not selected simple, say so. If linear memory or another ablation matches full, retain that limitation. If the architecture's extra modules run without changing decisions or outcomes, activity alone does not establish useful contribution.

The current canonical validation harness was read in full for this scoped work. Applicable standing requirements are falsifiable pre-outcome decisions, source/data provenance, independent arithmetic and seed-level MCSE, strong fair baselines, negative/misspecification controls, calibrated claim-to-artifact links, and honest post hoc labeling. This protocol and targeted QC are not a full submission-harness pass. No author reading/signature, venue judgment, human study, external validation, physical efficacy, or deployment approval is inferred. Keep all artifacts private and preserve I's failed result and the boundaries attached to it.
