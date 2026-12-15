# Context and memory diagnosis for a new private follow-up

2026-11-03. Read-only diagnosis before implementation. Existing Experiment I sources, data and primary results are unchanged. No new policy outcomes were generated. Counts below are descriptive post hoc reads of archived I traces, not fresh confirmation. Proposed behavior is labeled as proposed.

## What is actually wrong

The strongest observed defect is **loss of learned relative ranking at the common clipping bound**, not failure to execute memory updates. In saved full-arm decisions with at least two eligible nonfallback options, all applied corrections equal −.05 as follows:

| Family | Full: all corrections −.05 | Eligible episodes | Simple keyed EMA: all corrections −.05 |
|---|---:|---:|---:|
| Null | 4,531 | 5,872 | 0 |
| Context | 3,757 | 5,880 | 0 |
| Drift | 4,373 | 5,810 | 0 |
| Stress | 4,704 | 4,889 | 614 |

Thus 12,661/17,562 primary eligible episodes (72.1%) discard every learned between-option difference in the full arm. With equal corrections, ranking among those options returns to the heuristic priors. This directly establishes a readout failure in these recorded decisions. It does not establish that a proposed correction will improve fresh outcomes. The saved summaries lack full neural tensors, so the exact internal decomposition cannot be recovered solely from these files.

For illustration only, full/context seed 200000 ends with shared ranking biases −.0003785 for insulation and −.0024422 for hose wrap, and one elastic coefficient +.0009509. Those small values are consistent with the neural component dominating the applied saturation, but a replay recording each pre-clip component is needed to attribute the trajectory quantitatively.

### Current versus Experiment I code

At inspection, current `meta.py`, `elastic.py`, `feedback.py`, `decision.py` and `config/features.yaml` are byte-identical to `full_system_2026-11-03/source_snapshot/runtime/`. Changes in `hope_lite.py` are names/docstrings/error strings, not algorithm changes. `pipeline.py`, app prose and the anchor contain later uncommitted edits; preserve these, and do not mistake the current dirty tree for the I source snapshot. The concurrent Max/Sinkhorn work belongs to a separately versioned follow-up.

### Context is partly present, partly discarded

- `meta.learning_context` and `context_from_state` agree on problem class and user skill. **Domain was not lost between memory read and feedback write in I.** Claiming that would misdiagnose the experiment.
- `FeedbackCollector.log_recommendation` retains only problem class and skill, not typed environment, inventory/assignment summaries, question answers, numerical conditions or an explicit versioned context object. `environment_class` becomes unknown and numeric context is empty. Consequently the normal application cannot learn distinctions that these missing fields would describe.
- `_apply_outcome` does not copy domain/environment/skill into the event passed to `m3_key`; those associative-buffer fields therefore remain unknown/default. Shared ranking state and Low-CMS slow directions are also global per plan. Merely supplying a contextual momentum key would still update the same global ranking parameter unless its read model changes too.
- `HopeLiteMemory.encode` uses an unsigned 64-bucket hash with overlapping plan, domain and plan×domain features plus an unrestricted common bias. In the actual I identifiers, both fluid action plan tokens hash to bucket 13; tape×cold and tape×fluid hash to bucket 60; domain-fluid and insulation×fluid hash to bucket 12. Interactions may partly disambiguate these aliases, but an exact categorical model has no need to introduce them. These collisions are reproducible from the token strings and CRC32, independently of outcomes.

### Objective and capacity are poorly separated

`_memory_signal` already subtracts the **unclipped combined** prediction. It is not correct to describe the old memory as simply adding the full observed residual twice. However, the global scalar, neural plan/domain/intercept features and elastic coefficient overlap, and their updates use different residual definitions: global/elastic use the final bounded score; memory uses the reconstructed unclipped sum. A common calibration offset can consume the entire allowed ranking correction. Training absolute outcome fit and then clipping each option independently does not ensure that useful differences survive.

The base score is reconstructed as `audited_score - current_ranking_bias`. This can be wrong with delayed feedback after other updates, and when the final score hit 0 or 1. I used immediate feedback, so this prospective audit defect should not be claimed as the demonstrated cause of its loss. Record the actual base score and component values at decision time instead.

Elastic capacity waits for at least 30 outcomes in a cell and 30 for that plan elsewhere, checks only every 25 events, opens at coefficient zero, then learns through inertial M3 updates. It needs evidence from a selectively observed action before it can specialize, and discards the already collected estimate at opening. Twenty-five openings are therefore not twenty-five useful corrections. The current capacity statistics summarize historical residuals without forgetting and can be inappropriate after drift. Merging similar scalar values also need not preserve different future context behavior.

Only attempted selected actions receive numeric outcomes. This is appropriate bandit feedback, but it means context statistics reflect the policy's selection, not randomized exposure. There is no support for unchosen-action outcomes or unbiased off-policy conclusions; deterministic zero selection probabilities cannot be repaired by inverse weighting. Safety incidents are quarantined, and absent feedback must remain absent rather than becoming a failure. The ordinary API should also reject contradictory `user_attempted=false` with a numeric success/failure report; I did not supply such contradictions.

## Recommended minimal model

Use an honestly named **hierarchical bounded residual learner**, with exact categorical keys. Its components must have distinct roles. Do not call a keyed-average transplant proof that the original neural architecture works.

1. **Shared option correction** `g[a]` learns slowly across observed contexts. It supplies a prior for cold or rare contexts. The existing global mechanism can be retained as a comparator or slow component, but its forgetting and rate must be explicit.
2. **Fast local correction** `l[a,c]` learns from that option/context's chosen-action residual against the logged heuristic base score. Initialize a new local cell from the current shared estimate; use no outcome from unchosen options. Keep both `g` and `l` within the same declared bound.
3. **Shrinkage, not addition:** `b[a,c] = (1-w[a,c])*g[a] + w[a,c]*l[a,c]`, where `0 <= w <= 1` depends on effective support and optionally recency. Equivalently the context residual is `w*(l-g)`. This shares evidence without adding two estimates of the same full residual. The convex combination stays inside the original ±.05 bound. Missing or unseen contexts use the shared estimate; rare contexts retain partial pooling. Specify the weight/rate grid before the new development runs.

This design embeds a strong simple local learner transparently. Its reason to exist is cold-context transfer, support-sensitive pooling and bounded state management. Its incremental value over keyed EMA must be measured, especially when shared information is harmful. It is acceptable for the keyed EMA still to win.

### Optional neural contribution

Do not add the old unrestricted memory output to `b` and clip again: the observed common-offset failure can erase the new context signal. Let any neural proposal learn **only the residual left after the logged base score and hierarchical prediction**. Use a coherent current-model training loss at the saved input, while keeping the audited decision-time prediction separate for evaluation. Never infer the base by subtracting today's bias from an old final score.

A conservative implementation candidate is a trust-weighted residual proposal:

`b_final = (1-gamma)*b + gamma*clip(b + h_theta(a,x), -B, B)`, with `gamma` predeclared, bounded below 1, and initially zero until its incremental use is enabled.

Both proposals remain bounded. If a common neural offset drives every proposal to the same limit, the hierarchical differences retain the factor `1-gamma`; they are not entirely erased. The neural training target still accounts for the hierarchical component rather than fitting a second full correction. This is a proposed safeguard, not a proven benefit or a calibrated probability model. Compare it to hierarchy-only and a frozen/random neural control.

Alternatively a centered candidate-batch read can remove a shared neural offset, but it requires a joint eligible-candidate API and training that differentiates that centered read. It also changes repair scores relative to the fixed fallback: centering is not innocuous for abstention. Do not silently use a per-option callback to claim a properly trained centered model. With only plan/domain features, the exact local table may already explain the learnable structure; no neural benefit should be promised.

### Make elastic capacity affect decisions for a reason

Prefer having elastic capacity manage local cells, support/shrinkage, bounded capacity and retirement, rather than add a second scalar for the same plan/context. Preserve existing evidence when a cell becomes active instead of initializing its useful estimate to zero. Record support, activation, read-side contribution and decay separately. Any significance-like threshold on repeated, drifting, selected residuals is a heuristic trigger, not an error-controlled test.

If elastic remains an additional adapter, require it to address structure left unexplained by the hierarchy, such as a finer declared environment/context partition. Open/merge based on **remaining** prequential error and support; a simple coarse-context task may correctly open none. Freezing after a failed regression remains part of the transaction. Do not lower thresholds merely to manufacture activity counts.

## Required interface and normal-app integration

- Provide one versioned `context_from_state` function and write that exact normalized context into the recommendation audit. At minimum include problem class and skill; additional typed features require explicit names, missingness, units/scales, finite-value checks and bounded key cardinality. Never hash free-text notes or infer hidden world truth into a context key. Expand the context only when the same visible fields are available to all benchmark comparators.
- Audit the chosen base score, raw and applied correction components, eligible action IDs, allocation summary, context schema, learner settings/version, and candidate uncertainty/support. Retain the original outcome event identity. Delayed reports must refer to their original input/choice; read-after-other-updates must not alter audit values.
- Add the learner to the module factory and to the actual Core read hook. Today `app.py` constructs `MacGyverPipeline()` and calls `run()`, which calls Core, while all optional feature flags are false. Fixing Max alone will not activate a new learner in this interface. The context hook is currently installed only when `modules` is nonempty; a hierarchy-only mode must not accidentally fall back to the global-only callback.
- Keep default, opt-in and enabled status explicit in config/UI. The factory currently recognizes booleans by exact text lines rather than a typed configuration parser. Add a typed factory/config validation test, and test normal construction/reset without injecting benchmark-only callbacks. The separate solver preview and TaskWorkbench must not be described as learning from this module unless actually wired.
- Include new state in `_learning_snapshot`, atomic persistence, restore, validation and version/config compatibility. Test the complete module state, not just scalar counters. Preserve audit idempotence, rollback, incident quarantine and fallback behavior. A restart under an incompatible context schema must not silently reinterpret old keys.
- Avoid retaining two unused learners in production merely to imitate the old benchmark's shadow bookkeeping. Preserve comparable audit/regression behavior, and separately count actual decision/learning calls in the next study. Old I overhead remains reported as it was.

## What the follow-up must distinguish

Use old I only for diagnosis/development. Preserve its failed criterion and results. Freeze fresh outcome families/seeds and the new source tree after choosing settings. At least compare strong keyed EMA, revised hierarchy alone, hierarchy plus neural residual, and the same revised model without context or shared pooling. Keep a repaired-original-stack arm if the aim is to distinguish infrastructure repair from learner redesign. Do not attribute any gain from exact conservation or genuine Max auditing to a new memory mechanism.

Include stationary shared signal, no contextual signal, rare and unseen contexts, opposing context effects, drift/return, misleading context labels, identifier permutation, delayed/missing/corrupted reports and selective-feedback lock-in. Cold contexts must start with no local outcomes; all arms see identical visible context. Report pooled transfer benefit and negative transfer separately. Reusing three familiar domains is fresh Monte Carlo evidence, not independent task-family transfer.

Measure per-component raw/applied bias, proportion of complete candidate sets sharing a clipping bound, chosen-action changes, fallback/abstention changes, prequential residual fit, local support, elastic read-side effects and state persistence. Direct diagnostic controls should verify: no categorical collisions; read/write context equality; delayed-event base-score integrity; unchanged vetoes; bounded total correction; a common neural shift cannot erase all hierarchy differences; and zero neural incremental signal does not acquire credit for hierarchy improvement.

The core recommendation is to preserve useful relative corrections under the protection bound and make their sources identifiable. More components or more updates are not themselves improvements.
