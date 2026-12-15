# Scope and validity of a new integrated simulation study

Private design note, 2026-11-03. Read-only investigation of the current manuscript and implementation; no outcome comparisons were run. Repository HEAD at inspection: `d9362b7c5816d87e492147130990c3f264304318`; the working tree contains subsequent manuscript revisions, so this hash alone does not identify the proposed study. Preserve Experiments A–G and their source/results manifests. The new experiment label and final protocol belong in a separate pre-specification.

## Scientific question

Does an explicitly assembled, closed-loop adaptive decision-support system improve decisions over a strong, simpler system when both receive the same observations, actions, frozen constraints, resource budgets and feedback opportunities?

The defensible target is **comparative performance in declared simulated environments**, including conditions in which adaptation has no value or causes harm. It is not real-world repair efficacy, human usability, validation of the frozen rules, or deployment admission. A positive result would add evidence about interactions among components; a negative result would identify when their complexity fails to earn its cost. Neither requires recruitment.

## What is presently integrated

| Existing path | Actual connection | What a new study must not assume |
|---|---|---|
| `macgyver/pipeline.py`, `MacGyverPipeline` | Intake, safety screening, clarification, template proposals, resource matching, constraints, ranking, recommendation audit, `submit_outcome`, and transactional `MetaLearner` updates. Optional memories and Max question/transport paths can be enabled. | All optional mechanisms are not one automatically active system. The two learned-memory flags are mutually exclusive. Core/Max do not incorporate the separate solver ensemble merely because it exists in the repository. |
| `macgyver/solvers/engine.py`, `Engine` | A separate preview executes available solver votes, combines them provisionally when no admitted combiner exists, and uses estimates in ordering after structural criteria. It can route through practical workflows. | This preview is not wired to the pipeline's outcome-learning transaction. Its unadmitted estimates are not an admitted ensemble. |
| `macgyver/tasks.py`, `TaskWorkbench` | Typed facts/resources, source bindings, question selection and resource-conserving action sequences. | No continual outcome learner is connected here. Adding one is a new experimental integration, which needs its own checks and manifest. |

The current catalog contains 28 workflow/task definitions; many are conditional public guidance, not executable models of physical success. The practical parcel, stored-cord and named-adhesive tasks are useful discrete planning fixtures. Their reviewed source claims do not supply outcome distributions for imagined physical trials.

Before calling an arm “full,” list the actual invoked methods, checkpoints, flags, data flow and exclusions. Log engagement and decision influence separately: execution alone does not show that a module changed an action. Trace at least one complete episode, including a later decision affected by an earlier accepted update, and one rejected update restored transactionally. If the centered Hope read is used, label that experimental variant explicitly; the revised manuscript says it is absent from the live path. Do not imply optional flags being off means the optional code was never implemented or tested.

## Closed-loop environment and independent truth

Use abstract, discrete resource-and-sequence worlds as the primary benchmark. A hidden state determines task conditions, usable capabilities, resource quantities, action transitions and outcomes. The system sees a partial description, can buy observations with declared costs, selects a feasible plan or abstains, executes against the world, receives only allowed feedback, and updates before subsequent episodes. Sequences can consume resources, produce intermediate goods and lose remaining time after a failed action. This tests an actual decision loop, rather than concatenating component scores.

Keep the environment transition/outcome evaluator separate from the production matcher, planner, ranking loss and learned simulator. Check small worlds by exhaustive enumeration or a separately written oracle. Score attained goals, resource/time use and forbidden actions from world state, not from the agent's confidence or its own “approved” output. The evaluator may know counterfactual outcomes; learners must receive only the feedback permitted by the protocol. A trusted guard rejecting an action and a world in which the action would have been harmless are different observations: retain false exclusions as opportunity costs where the declared task permits that comparison.

`macgyver/solvers/simulator.py` explicitly contains assumed material/thermal/mechanical parameters. Training a surrogate on it and grading against it measures agreement with that simulator. It cannot establish independent physical efficacy. It can be a separately labeled model-consistency experiment, but should not be the primary truth source for the integrated benefit claim. A separately coded simulator remains an authored model, not externally validated reality.

## Strong simple comparison and challenge conditions

Use the same parser, candidate actions, source-qualified constraints and mandatory safety front end in every principal arm. A credible simpler arm combines exact resource/sequence planning, a tuned myopic decision-value or bounded decision-contrast question policy, and a bounded keyed moving average for adaptation. Include a frozen/nonlearning arm and a few targeted ablations. Fixed-order questions alone and greedy resource matching alone are useful diagnostic baselines, but are weak primary comparators given existing results. Use the same tuning data and search budget; select the primary simple configuration before evaluating the new test worlds.

Predeclare a modest crossed set of challenge conditions:

1. **Neutral tasks:** a clear best action, stationary outcomes and no contextual gain. Extra machinery should pay its own query and compute costs.
2. **Useful but bounded adaptation:** ambiguous close choices, context dependence, drift and return to an earlier regime. Include prior gaps beyond the adaptation bound to expose its opportunity cost.
3. **Information and planning interaction:** complementary unknowns, optional versus mandatory questions, scarce versatile resources, shared prerequisites, produced intermediates, reusable tools versus consumables, and deadlines. Observation costs should reduce the remaining task budget when that is part of the environment.
4. **Model mismatch:** wrong priors, noisy or unknown answers, unseen combinations and structural holdouts. Do not give context labels or true priors only to the complex arm.
5. **Feedback and persistence stress:** missing/delayed/false feedback, duplicate events and restarts. Check that rejected updates restore state and that learning does not circumvent fixed exclusions.

Do not make every task require the novel machinery by construction. Include cases where the simple arm is sufficient and where assumptions used by the adaptive arm are wrong. If both arms share a hard veto, zero forbidden actions demonstrate the common guard's enforcement in this environment, not a distinctive safety advantage of the complex architecture.

## Existing local material: reuse and limits

| Material | Useful role | Limit |
|---|---|---|
| `tests/test_task_questions.py` | Cumulative question/answer loop and independently written terminal-goal oracle for parcel, cord and adhesive tasks; oracle does not call the production planner. | Known discrete feasibility checks, not sampled users or a continual-learning study. |
| `tests/test_sequence_planner.py`, `tests/test_allocation.py` | Exhaustive small permutation/assignment oracles, scarcity and conservation adversaries. | Exactness within the declared model; they do not validate task semantics or physical limits. |
| `manuscript/analysis/exp_f_decisions.py` | Hidden variables, noisy answers, explicit losses and shared answer draws. | Previously studied component generator, not fresh independent evidence. Its allocation truth uses the exact allocator; do not reuse that as the only external judge of the same allocator. |
| `manuscript/analysis/exp_d_modules.py` | Real `MetaLearner`, persistent feedback streams and strong keyed-average comparisons. | No intake/question/action-sequence loop. Existing families and outcomes have already informed development. |
| `tests/independent_problems.py` | Language/routing stress; text was produced by a separate model without the matching keywords. | AI-authored, not real users. Its prior tuning/holdout scores have already been examined; existing holdout is not a fresh confirmatory test. |
| `tests/problem_benchmark.py` | Regression coverage of intended routes and hazard cards. | Cases and keywords share an author; no independent outcome truth. |

Reuse these for integration checks and development. Hold out new structural world families as well as seeds for the principal comparison. Record the development/test split and benchmark files before running comparisons; do not relabel previously inspected cases as new holdout evidence.

## Estimation and interpretation

Predeclare a primary net-benefit formula and its query/resource/time costs; report achieved goal value, forbidden actions, questions, abstentions, wasted resources, computation and latency separately. Show sensitivity to utility weights. A clairvoyant optimum is a ceiling/regret reference, not a fair competing decision-support system. Do not bury safety outcomes in an aggregate utility that lets many easy successes cancel a forbidden action.

Use independent persistent histories as the replication units. Episodes within one learning history are dependent. Pair arms using the same exogenous worlds and action-indexed outcome/answer draws: a shared RNG seed alone is inadequate when arms ask different questions or consume different numbers of draws. Separate tuning from testing, report Monte Carlo uncertainty and per-family effects, and retain null/harmful findings. An arbitrary mix of scenario families does not estimate the population frequency of benefit.

The study can establish whether the specified new integration earns its complexity under these assumptions. It cannot establish real-world benefit, trustworthy material limits, calibrated human response probabilities, the correctness of rule content, or clinical/physical safety. Under the manuscript's existing evidence policy, simulated successes do not satisfy deployment-outcome eligibility and must not turn admission flags on.

## Two focused methods sources

- **Leike et al. (2017), [AI Safety Gridworlds, v2](https://arxiv.org/abs/1711.09883v2).** The useful precedent is a performance function hidden from the agent, distinct from observed reward, to expose specification and robustness failures. Here that motivates an independent world-state evaluator and explicit reward/feedback corruption. It supplies a design principle, not validation of this application's worlds or a need to adopt gridworld graphics.
- **Morris, White and Crowther (2019), [Using simulation studies to evaluate statistical methods](https://doi.org/10.1002/sim.8086), Statistics in Medicine 38:2074–2102.** Use its aims, data-generating mechanisms, estimands, methods and performance measures structure, with Monte Carlo uncertainty. The present target is a sequential policy contrast, so independent learning histories—not individual within-history episodes—are the natural replicates. This is an application of the design framework, not a claim that the paper studied this architecture.

Both primary sources were checked on 2026-11-03. No broad literature scan, recruitment, canonical manuscript edit or outcome experiment was performed for this note.
