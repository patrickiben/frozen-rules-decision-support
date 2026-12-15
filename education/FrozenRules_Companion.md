# Complete Educational Companion: Adaptive decision support under frozen rules: guarantees, failure modes, and component admission

> Companion edition aligned with the PLOS ONE submission 'Adaptive decision support under frozen rules: guarantees, failure modes, and component admission' (Patrick Iben, submitted 11 November 2026; preprint doi:10.5281/zenodo.24207064). All evidence in this study is computational; no physical system was tested.

- **Author:** Patrick Iben (ORCID `0009-0005-2443-7973`)
- **Submission:** *PLOS ONE* (11 November 2026; `Manuscript.pdf` SHA-256 `5c984ac151e9751486bc5fcce03a5b8333524a2dcffd10b02b9a4fe1fc613130`)
- **Zenodo DOIs:** Preprint [`doi:10.5281/zenodo.24207064`](https://doi.org/10.5281/zenodo.24207064) · Data [`doi:10.5281/zenodo.24117501`](https://doi.org/10.5281/zenodo.24117501) · Checkpoint [`doi:10.5281/zenodo.24117596`](https://doi.org/10.5281/zenodo.24117596)
- **Coverage:** 28 contiguous passages (`P01`–`P28`) covering 100% of substantive lines (`123..561`) of [`manuscript/anchored_nested_learning_plos.tex`](../manuscript/anchored_nested_learning_plos.tex).

## Global Nonclaims (Boundaries That Never Move)

- **NC1.** "All evidence was computational; no physical system was tested."
- **NC2.** "We make no claim about real-world outcomes, and we report negative results as results."
- **NC3.** "No component received deployment admission, which required real-outcome evidence that this study did not have."
- **NC4.** "Shared frozen checks give identical safety outcomes by construction, and zero observed violations do not establish zero risk."
- **NC5.** "The system was built and tested by one author with AI agents, and no one has replicated it."

## Abstract

### P01. Abstract: frozen rules, the 2B margin, and the main negative results

- **Where we are:** Abstract (lines 123–129). Opens the paper with the core question, theorem, and headline numbers.
- **What the passage is doing:** States the primary estimand, summarizes the 2B rank-protection theorem, and reports the main findings from the bounded-learning, integrated-loop, bug-discovery, and component-admission studies.
- **In ordinary language:** Suppose a decision-support tool learns from reported outcomes after release, yet must keep safety rules fixed. We tested one such system and asked two questions. First, what does capping each learned score shift at B guarantee and cost? Second, do complex adaptive modules beat simple learners under that same cap? The primary measure was the gap in expected net utility per decision between the full system and a simpler bounded comparator. We proved that if fixed rule scores do not read learned values, learning can swap two options only when their rule scores sit within 2B. Beyond 2B, fake success reports cannot promote a bad option, and true reports cannot rescue a good one. Under fake reports outside 2B, bounded learners chose the bad option zero times, while an unbounded learner chose it in 814 of 1,500 decisions. Yet the full system scored lower than simple learners both before and after a revision (−0.0087 afterward). Meanwhile, all 76 existing tests passed even though the released update rule changed zero decisions. Finally, an added-value admission rule rejected both of two near-duplicate useful components. All evidence was computational, and no physical system was tested.
- **Evidence status:** `MODELED_LOCKED` (Summary of locked proofs and simulation studies)
- **Do not accidentally conclude:** Do not read the 2B guarantee as proof that the fixed rules are correct, or assume that negative results on this benchmark rule out complex learners everywhere.
- **Try it:** If B = 0.05 and Option A has rule score 0.72 while Option B has 0.60, can any sequence of fabricated reports make Option B beat Option A?
- **Answer:** No. The gap is 0.12, which is strictly larger than 2B = 0.10, so Proposition 2 guarantees Option A always stays ahead.

## Introduction

### P02. The conflict between learning online and holding safety rules fixed

- **Where we are:** Introduction, paragraphs 1–2 (lines 130–135). Connects adaptive decision support to fault-tolerant control and modular AI design.
- **What the passage is doing:** Frames the core trade-off using fault-tolerant control (Simplex, runtime assurance, shielding) and introduces the modular, non-LLM decision-support architecture.
- **In ordinary language:** A system that keeps learning after deployment faces two pulling duties. It should learn better option rankings and smarter questions from feedback. At the same time, it must never let repeated reports of a dangerous shortcut override a safety rule. Engineers in fault-tolerant control face the same split. The Simplex design pairs a complex controller with a simple safe controller and a monitor that decides who acts. Our tested system uses a modular architecture with typed slots: a decision head, learned memories, a planner, a resource matcher, a question selector, and a case retriever. No generative language model wrote plans or answers. A hash-pinned anchor named the rules that learning could not touch. Other design ideas drew on Nested Learning's separate update speeds, Seldonian safety checks, and claim-to-test records.
- **Evidence status:** `SCOPE` (Background framing and engineering analogies)
- **Do not accidentally conclude:** Citations to medical change-control plans or Simplex control are engineering analogies, not claims of regulatory approval or formal control verification.
- **Try it:** How did this system prevent catastrophic forgetting of safety rules?
- **Answer:** It excluded safety rules from adaptation altogether by placing them in a hash-pinned anchor.

### P03. Three research questions, primary estimand, and headline findings

- **Where we are:** Introduction, end (lines 136–144). Lists the three guiding questions and states the primary estimand.
- **What the passage is doing:** Organizes the paper into three questions (invariants, bounded adaptation vs. simple learners, component admission) and previews the two main findings.
- **In ordinary language:** This computational case study asks three clear questions. First, what actually stays fixed, and what bugs can the checks miss? Second, when does bounded learning help, and what does protection cost? Third, when should an optional component be admitted to influence decisions? For the integrated simulations, the primary estimand was the difference in expected net utility per episode between the full system and a strong simpler system held to the same bound, measured on fresh histories. Two main lessons stand out. One single number, the bound B, controls both safety against fake reports and the ability to fix wrong priors. And inside that bound, the full system never beat strong simple learners on the primary contrasts. No human took part in the evaluation, and negative findings are reported directly as results.
- **Evidence status:** `SCOPE` (Study roadmap and primary estimand definition)
- **Do not accidentally conclude:** Do not treat expected net utility as a real-world physical success rate; it is a modeled score minus 0.02 per question.
- **Try it:** Why were the simple comparators held to the exact same bound B as the full system?
- **Answer:** So that any difference in performance reflects the added complexity of the full system rather than relaxing the safety envelope.

## Materials and methods

### P04. Study objects, two entry points, and experimental scope

- **Where we are:** Materials and methods: Study objects and scope (lines 145–152). Explains the two entry points and what Experiments A–K cover.
- **What the passage is doing:** Distinguishes the decision pipeline (Core and Max paths) from the research preview, and maps Experiments A–H (components) and I–K (integrated loop).
- **In ordinary language:** The repository had two entry points: the main decision pipeline and a separate research preview. The main pipeline offered a deterministic Core path and a Max path with optional adapters behind feature flags, all turned off by default. The research preview ran available solvers before admission and used their provisional score as a late tie-breaker in plan ordering. That means failing admission did not guarantee an adapter was never executed anywhere in the app. Experiments A through H tested individual invariants, update rules, memories, admission rules, and published methods on five-option binary streams or benchmark analogs. Experiments I through K tested the complete decision-and-feedback loop in a symbolic world with three actions and three contexts. No experiment tested a physical repair.
- **Evidence status:** `DEFINITION` (System boundaries and experiment map)
- **Do not accidentally conclude:** Do not assume non-admission blocked execution everywhere; the research preview still ran provisional solvers as a late tie-breaker.
- **Try it:** What is the main structural difference between Experiments A–H and Experiments I–K?
- **Answer:** Experiments A–H isolated individual components or rules, whereas Experiments I–K ran the complete end-to-end decision-and-feedback loop.

### P05. Eight-level architecture, hash-pinned anchor, and three response tiers

- **Where we are:** Materials and methods: Architecture (lines 153–168). Walks through Levels L0 to L7, memory stores, and response tiers.
- **What the passage is doing:** Defines the eight architectural levels, explains SHA-256 anchor pinning, notes that level frequency permissions were not wired into the live path, and details Reflex, Core, and Max tiers.
- **In ordinary language:** The system split decision support into eight levels, L0 through L7. L0 held the constitution and safety anchor, and L7 held materials and templates; both changed only through human release. In between sat Intake (L1), Question selection (L2), Planner (L3), Evaluation (L4), Decision and explanation (L5), and the Update router (L6). The anchor's SHA-256 hash was compiled into code, so the program refused to start if the file on disk was edited. However, a hash pin only guards against tampering; it does not prove the rules inside are right. Three response tiers shared that anchor: Reflex (block or escalate), Core (deterministic), and Max (Core plus flagged adapters, falling back to Core on error). Before any option was ranked, safety and constraint checks could block unsafe plans. Notably, a level-permission function existed in tests but was not wired into the live update path, which relied on the allow-list and bound.
- **Evidence status:** `DEFINITION` (Architectural specification and tested runtime behavior)
- **Do not accidentally conclude:** A verified SHA-256 anchor hash confirms file integrity, not that the encoded safety rules are complete or physically right.
- **Try it:** What happens on the Max tier if an optional adapter throws an exception or times out?
- **Answer:** The system falls back to the deterministic Core tier answer under the same frozen safety checks.

### P06. Three-scale momentum update rule and parameter configuration

- **Where we are:** Materials and methods: Update rule and guarantees (lines 169–182). Gives Equations (1) and (2) for the adaptive update.
- **What the passage is doing:** Specifies which three parameter families can adapt, defines the three-scale momentum filter and slow-direction damping, and lists the exact configured constants.
- **In ordinary language:** Only three parameter families could adapt: option ranking biases, item substitution preferences, and non-safety transport cost offsets. Ordinary outcome feedback never called the transport-offset updater, so transport offsets stayed fixed in Experiments I to K. For a ranking parameter with bound B = 0.05, each outcome produced a residual between observed outcome and predicted score, bounded between −1 and +1. Three nested momentum buffers smoothed that residual across short, medium, and long time scales (betas 0.5, 0.85, and 0.98). Their weighted sum was scaled by learning rate 0.005, damped by 0.5 if it opposed the slow direction, added to 0.995 times the old value, and clipped to [−B, B]. Because the event record left context keys empty, this base rule was global rather than context-specific.
- **Evidence status:** `DEFINITION` (Exact update equations and configured hyperparameters)
- **Do not accidentally conclude:** Do not assume this base momentum rule adapts separately per context; context entered only through optional modules.
- **Try it:** Why did the transport cost offset never change during Experiments I, J, and K?
- **Answer:** Because it updated only through a separate call that ordinary outcome feedback never invoked.

### P07. Proposition 1: hard bound, scale limit, and linear mean convergence

- **Where we are:** Materials and methods: Proposition 1 (lines 183–196). Proves the parameter envelope and asymptotic linear mean.
- **What the passage is doing:** Proves that every parameter stays within min(B, lambda/(1-alpha)) and derives the limiting mean bias when projection and damping are removed.
- **In ordinary language:** Proposition 1 establishes two exact facts about the update rule. First, starting from zero, every momentum buffer stays inside [−1, 1] because it is a weighted average of values in that interval. By induction, the parameter magnitude can never exceed the smaller of B and lambda divided by (1 − alpha). With our settings (lambda = 0.005, alpha = 0.995), that ratio equals 1, so the clip B = 0.05 is the active ceiling. Second, if you drop clipping and damping and fix a true success rate q against prior s, the mean state converges whenever the transition matrix's spectral radius is below 1. For our settings, numerical evaluation gave spectral radius 0.99876, and the limiting mean bias equals half the prior's error, (q − s)/2.
- **Evidence status:** `ANALYTIC` (Proved bound; stability condition verified numerically for configured constants)
- **Do not accidentally conclude:** Spectral radius below 1 proves mean convergence for this linear configuration, not for every noisy trajectory or arbitrary parameter choice.
- **Try it:** If lambda = 0.005 and alpha = 0.995, why is B = 0.05 the tighter bound in Proposition 1?
- **Answer:** Because lambda / (1 - alpha) = 0.005 / 0.005 = 1.0, which is much larger than B = 0.05.

### P08. Proposition 2 and Remarks 1–2: the 2B rank-protection margin

- **Where we are:** Materials and methods: Proposition 2 and Remarks 1–2 (lines 197–216). Proves the paper's central two-sided bound.
- **What the passage is doing:** Proves that fixed prior gaps above 2B can never flip under any feedback, notes the equal cost on wrong priors, and connects to verdict independence and supervisory control.
- **In ordinary language:** Proposition 2 is the heart of the paper. Suppose two options have fixed rule scores s1 and s2 that do not read any learned value, and each option's total learned bias stays inside [−B, B]. If s1 exceeds s2 by more than 2B, then even the worst possible shift (−B on option 1 and +B on option 2) leaves option 1 strictly ahead. No sequence of fabricated reports can ever swap them. The flip side follows by swapping the labels: if the fixed rules are wrong by more than 2B, no sequence of true reports can ever fix the ranking. Inside the 2B margin, the bound promises nothing. Remark 1 notes from code inspection (not proof) that safety block verdicts run before ranking and never read learned parameters. Remark 2 frames [−B, B] as a forward-invariant envelope, like a Simplex monitor, while warning that the slow 0.99876 decay rate implies hundreds of updates to fade.
- **Evidence status:** `ANALYTIC` (Proposition 2 proved algebraically; Remark 1 checked by code inspection and tests)
- **Do not accidentally conclude:** Proposition 2 breaks if learned transport offsets alter the prior scores themselves, and Remark 1 is code-tested rather than formally proved.
- **Try it:** Why does the proof need the condition that prior scores read no adaptive parameter?
- **Answer:** If a learned parameter could shift s1 or s2 directly, the total movement could exceed B per option and break the 2B guarantee.

### P09. Design of Component Experiments A through H

- **Where we are:** Materials and methods: Component experiments (lines 217–220). Summarizes all eight component-level studies.
- **What the passage is doing:** Describes the protocols for invariants and mutation testing (A), learning core (B), admission rule (C), learned memories and Hope block (D, E, H), question selection and transport (F), and H-JEPA / RLCP (G).
- **In ordinary language:** Experiments A to H put each building block under a microscope. Experiment A tested invariants with generated inputs and 52 authored code mutants, later adding 60 random operator mutants and an exhaustive safety-file scan. Experiment B ran the real learner on 1,500-step streams across six scenarios: small prior error (B1), right prior (B2), mid-stream change (B3), error beyond 2B (B4), and fake feedback inside (B5) or outside (B6) the margin. Experiment C tested the admission rule on simulated solvers with known information level a. Experiments D, E, and H tested the small residual memory, elastic adapters, a meta-trained Hope block, and a GRU comparator across context scenarios D1 to D10 against strong keyed averages. Experiment F tested expected-free-energy questions and Sinkhorn transport. Experiment G tested two external published methods: H-JEPA on FourRoom planning and RLCP on a fine-tuned Laya checkpoint.
- **Evidence status:** `DEFINITION` (Experimental protocols for component studies A–H)
- **Do not accidentally conclude:** Keyed comparators in Experiments D and E were given true domain labels and tuned on separate seeds; they were intentionally strong benchmarks, not weak strawmen.
- **Try it:** Why was a standard GRU meta-trained in the same way as the Hope block in Experiment E?
- **Answer:** To test whether the Hope block's specific equations added value over an ordinary recurrent network.

### P10. The four-gate component admission rule and its limits

- **Where we are:** Materials and methods: Component admission rule (lines 221–231). Defines the four criteria an optional adapter had to pass.
- **What the passage is doing:** Specifies universal safety gates, leave-one-out unique Brier gain, corruption resistance, and adapter-specific baselines, and notes that Experiment C tested only gates 2 and 3.
- **In ordinary language:** Before an optional component could earn deployment admission, it needed real-outcome evidence passing four gates on held-out data. Gate 1 demanded universal safety: 100% recall on must-block inputs, tier parity, zero anchor drift, zero safety-parameter edits, and passing rollback checks. Gate 2 demanded unique gain: dropping the adapter and refitting the combiner had to worsen held-out Brier score with a 95% cluster-bootstrap interval above zero and Holm-adjusted p below 0.05. Gate 3 checked corruption: shuffling or inverting the adapter's scores could not improve the ensemble. Gate 4 required beating the simpler built-in tool (for instance, transport had to beat the exact allocator). Because Experiment C tested only Gates 2 and 3 in one round, its false-admission and power rates are upper bounds for the full rule.
- **Evidence status:** `DEFINITION` (Admission gate specification and statistical scope)
- **Do not accidentally conclude:** Passing one admission round gives no Seldonian behavioral guarantee and does not control error across repeated admission rounds.
- **Try it:** Why are Experiment C's admission rates upper limits for the full four-gate rule?
- **Answer:** Because Experiment C omitted the universal safety gates and adapter-specific baselines, which can only reject more candidates.

### P11. Integrated decision-loop simulations (Experiments I, J, and K)

- **Where we are:** Materials and methods: Integrated simulations (lines 232–239). Sets up the end-to-end 240-episode world and confirmation seeds.
- **What the passage is doing:** Details the symbolic three-action, three-context world, the sequential design of Experiments I, J, and K, the expected net utility score, and the 0.01 superiority threshold.
- **In ordinary language:** Experiments I, J, and K ran the entire decision-and-feedback loop episode by episode. In a symbolic world with three actions and three contexts, each episode ran intake, questions, planning, allocation, constraints, ranking, logging, and feedback. Three core families formed the primary average: null (all valid actions succeed at 0.65), context (each context favors a different action), and drift (preferences rotate mid-stream and return). Experiment I tested commit d9362b7 on 32 fresh 240-episode seed blocks. Experiment J tested a revised pipeline with centered reads and exact tokens on 32 new seed blocks, adding shared and asynchronous families. Experiment K fixed that revised pipeline and tested it against a pooled simple learner on 48 new shared-family seed blocks. Practical superiority required a lower 95% bootstrap limit above +0.01 with zero forbidden attempts and zero invalid allocations.
- **Evidence status:** `DEFINITION` (Integrated simulation design and independent QC check)
- **Do not accidentally conclude:** Separately coded QC scripts verified the raw histories, but coding agents wrote those scripts too; no human independently reimplemented the simulations.
- **Try it:** Why could the null family register costs, such as extra questions, but no ranking benefit?
- **Answer:** Because every valid allowed action in the null family had the exact same true success probability (0.65).

### P12. Comparator design and internal pre-specification

- **Where we are:** Materials and methods: Comparators and Internal pre-specification (lines 240–247). Explains fairness choices and pre-specification limits.
- **What the passage is doing:** Clarifies that Experiments I–K compared whole systems (not just learning rules), documents how development favored strong simple comparators, and transparently defines internal pre-specification.
- **In ordinary language:** The simple comparators were built to be tough opponents. They saw the same streams, outcomes, frozen checks, and ±0.05 bound as the full system, while using contrast questions and exact allocation instead of expected free energy and Sinkhorn transport. Development also screened more simple candidates (7, 12, and 8) than full configurations (2, 3, and 1), so any full-system win had to survive strong simple baselines. For every experiment, criteria were written and hashed locally before running, but an AI agent wrote those files in the same session with no public deposit before the runs. The author reviewed them on November 10, 2026 and confirmed the reported analyses followed them. All intervals are pointwise 95% intervals, and analyses designed after seeing results are explicitly labeled post hoc.
- **Evidence status:** `SCOPE` (Methodological transparency on comparators and pre-specification)
- **Do not accidentally conclude:** Internal pre-specification is weaker than public pre-registration, and pointwise 95% intervals do not provide simultaneous coverage across many contrasts.
- **Try it:** Why do Experiments I–K test whole systems rather than learning rules in isolation?
- **Answer:** Because full arms also used expected-free-energy questioning and Sinkhorn allocation, whereas simple arms used contrast questions and exact allocation.

## Results

### P13. Implementation invariants, Sinkhorn tolerance fix, and Table 1 trace

- **Where we are:** Results: Implementation invariants (lines 248–268) and Table 1. Shows one full Core trace through Levels L0 to L7.
- **What the passage is doing:** Reports that all final Experiment A invariant checks passed after fixing a 300-iteration Sinkhorn mass imbalance, and walks through Table 1's hose-leak trace.
- **In ordinary language:** All implementation invariant checks passed on the final code of Experiment A. On its very first run, Check A18 caught a real numerical bug: the Sinkhorn transport solver stopped at 300 iterations and left up to 3.4% of mass out of balance. Replacing that fixed count with a 0.1% mass-balance stopping rule fixed it, and Experiments A–D and F were rerun. Table 1 traces one concrete input through Core mode with all optional flags off: a warm water hose leak with duct tape and rope on hand. The system asked one question about pressure. Because the constraint check applied that pressure limit to every item in a plan regardless of role, both plans using low-rated rope failed, and the system advised stopping. Given duct tape alone without rope, it recommended the tape patch.
- **Evidence status:** `MODELED_LOCKED` (Deterministic execution trace on locked commit d9362b7)
- **Do not accidentally conclude:** The hose-leak trace illustrates how the software levels execute; it is not evidence of validated physical repair quality.
- **Try it:** Why did removing rope from the inventory cause the system to recommend the duct-tape patch?
- **Answer:** Because the constraint check applied the pressure limit to every item used in a plan, so including low-rated rope disqualified both physical plans.

### P14. The 0.87% silent update bug: passing 76 tests while changing zero decisions

- **Where we are:** Results: Implementation invariants (lines 269–277) and Fig 1. Exposes the released update-rule bug.
- **What the passage is doing:** Explains why all 76 existing tests passed while the released update rule moved a ranking parameter to only 0.87% of its bound after 1,500 consecutive successes.
- **In ordinary language:** Before this study, the released code passed all 76 tests in its registry, including a test checking that feedback engaged learning. That test only checked that the stored value was above zero and inside [−B, B]. When we drove the released learner with 1,500 straight successes, the ranking parameter reached only 0.87% of its bound (0.00044 out of 0.05) and changed zero decisions in B1. The culprit was accidental double retention: the code fed the momentum step into a second smoothing stage, shrinking the effective scale from 1.0 down to roughly 0.001. With the designed single stage, the parameter hit 39.2% of its bound by event 100, 74.6% by event 200, and full bound at event 280. Code reading also exposed two other bugs: damping read a slow direction nothing ever wrote, and substitution proposals ignored their routed direction.
- **Evidence status:** `MODELED_LOCKED` (Deterministic code audit and known-answer simulation (Fig 1))
- **Do not accidentally conclude:** A passing unit test that checks nonzero state movement does not prove that learning is strong enough to alter any decision.
- **Try it:** What single design flaw shrunk the released update rule's steady-state scale by roughly a factor of 1,000?
- **Answer:** Passing the momentum update through a second retention stage whose fixed point was delta/alpha (~0.001) instead of lambda/(1 - alpha) = 1.

### P15. Mutation testing: authored mutants vs. random and exhaustive safety-file scans

- **Where we are:** Results: Implementation invariants, end (lines 278–281). Evaluates how well the test suite catches injected code faults.
- **What the passage is doing:** Contrasts the high catch rate on 52 authored mutants (51/52) against lower catch rates on 60 random operator mutants and an exhaustive pass over safety/limit files.
- **In ordinary language:** Against 52 authored source mutants, Experiment A's invariant suite caught 51, missing only M01 because the allow-list already blocked frozen parameters. However, the same agent wrote both checks and mutants, so authored mutants alone would overstate coverage. Post hoc, we drew 60 random operator-level mutants across safety, learning, and adapter code. Of the 52 that truly changed behavior, the invariant suite caught 38 (73.1%) and the suite plus the test registry caught 41 (78.8%). The 11 missed bugs sat in adapter and learning code, including one that silently disconnected learned memory from ranking when context was present. An exhaustive scan of block and material-limit files produced 236 behavior-changing mutants; the suite caught 98 and suite plus registry caught 106. Most misses (127) sat in material-limit thresholds never exercised by any test.
- **Evidence status:** `MODELED_LOCKED` (Post-hoc mutation testing on locked source tree)
- **Do not accidentally conclude:** Do not mistake architectural invariant tests for content verification; the suite verified rule wiring, not every safety threshold or material limit.
- **Try it:** Why did the 51/52 catch rate on authored mutants give an overly optimistic picture of test coverage?
- **Answer:** Because the checks were written and revised against those authored mutants, whereas random and exhaustive scans exposed unexercised limit thresholds and adapter paths.

### P16. The learning core (Experiment B and Table 2)

- **Where we are:** Results: The learning core (lines 282–301) and Table 2. Tests the 2B bound and compares momentum against moving averages.
- **What the passage is doing:** Demonstrates both sides of Proposition 2 in simulation (B4 regret cost, B6 attack protection, B5 vulnerability inside 2B) and compares multi-scale momentum with a simple bounded moving average.
- **In ordinary language:** Experiment B confirmed every piece of Proposition 2 on 1,500-event streams. When the prior was wrong by a small gap (B1), the designed update rule removed all second-half regret, and with a right prior (B2) it added none. When the prior was wrong by more than 2B (B4), no bounded learner could reach the best option, costing +0.295 regret against unbounded Thompson sampling. Conversely, under fabricated successes for an option 0.12 below the top (B6, outside 2B), no bounded learner ever ranked it first, while Thompson sampling picked it 814 times on average. Inside the margin at 0.03 below the top (B5), protection vanished: the target ranked first on 67.4% of second-half steps under the designed rule. Finally, multi-scale momentum gave no pre-specified win over a simple bounded moving average, which switched faster after mid-stream drift (B3: 24 vs. 70 steps), and damping only slowed adaptation.
- **Evidence status:** `MODELED_LOCKED` (Pre-specified Experiment B simulation results (Table 2))
- **Do not accidentally conclude:** Post-hoc rows below the line in Table 2 were mixed and support no claim for multi-scale momentum or damping.
- **Try it:** In Experiment B, what happened when an attacker targeted an option 0.03 below the top versus 0.12 below the top?
- **Answer:** At 0.12 (outside 2B = 0.10), bounded learners chose it 0 times; at 0.03 (inside 2B), the designed rule chose it on 67.4% of second-half steps.

### P17. Learned memories, elastic adapters, and Experiment D (Table 3)

- **Where we are:** Results: Learned memories and the Hope block, part 1 (lines 302–321) and Table 3. Evaluates elastic adapters and residual memory.
- **What the passage is doing:** Reports Experiment D outcomes across scenarios D1–D10, comparing the elastic meta-learner and small residual memory against the current learner and a true-label keyed moving average.
- **In ordinary language:** Experiment D tested two optional context modules: an elastic meta-learner and a small two-layer residual memory. The elastic meta-learner did no harm when labels were noise (D1) and cut regret when each domain had a different best option (D2), though it showed no clear gain in a rare domain (D6). The small residual memory helped when an old regime returned (D3) and on a linear numeric effect (D4), but failed on domain differences (D2) and scored worse than the current learner on a numeric band (D5), with no clear benefit from its hidden layer over a linear model. Crucially, a simple moving average keyed by the true label beat both modules by wide margins across most streams. Under attacks, the 2B bound held outside the margin (D7: zero attacker wins) and gave no protection inside it (D8: 48% to 97% attacker wins).
- **Evidence status:** `MODELED_LOCKED` (Pre-specified Experiment D simulation results (Table 3))
- **Do not accidentally conclude:** Do not treat the keyed moving average as a deployment-ready default without checking whether clean context labels exist at runtime; here it was given true labels.
- **Try it:** Did adding a nonlinear hidden layer to the small residual memory improve performance on the numeric-band task (D5)?
- **Answer:** No; the hidden layer showed no established gain over the linear version, and the module did worse than the current learner on D5.

### P18. The Hope block failure, centered-read fix (Experiment H), and Table 4

- **Where we are:** Results: Learned memories and the Hope block, part 2 (lines 322–338) and Table 4. Diagnoses why the Hope block failed and tests centering.
- **What the passage is doing:** Reports the Hope block's pre-specified failure in Experiment E, explains the shared-offset clipping mechanism, and evaluates the post-hoc centered read on 100 new seeds (Experiment H).
- **In ordinary language:** As pre-specified in Experiment E, the 21,859-parameter Hope block failed most criteria against the current learner, doing worse on D2, D4, D5, and even when no context effect existed. A meta-trained GRU also stayed within 0.01 of the frozen ranking across all seven regret metrics. A trace revealed the exact failure mode: the Hope block's outputs carried a shared negative offset below −B, so clipping pushed every option to −0.05 and wiped out all ranking differences. Post hoc, subtracting the mean across options before clipping (the centered read, Experiment H) made the same untouched weights pass every criterion against the current learner on 100 new seeds. Even then, the centered Hope block still trailed the keyed moving average on D2, D3, D5, and D10, varied across training seeds, and was not in the tested runtime. Also, our decaying version of the M3 outer optimizer did worse than Adam in validation loss.
- **Evidence status:** `MODELED_LOCKED` (Experiment E pre-specified; Experiment H replicates a post-hoc fix)
- **Do not accidentally conclude:** Experiment H's 100 new seeds do not make the centered read an independent test on these scenario families, and this compact 21,859-parameter block says nothing about Hope on language models.
- **Try it:** Why did the pre-specified Hope block leave rankings stuck at the prior even though its weights were trained?
- **Answer:** Its outputs shared a negative offset below −B, so independent clipping pushed every option's adjustment to −0.05, erasing relative differences.

### P19. The admission rule: low false alarms, modest power, and the duplicate blind spot

- **Where we are:** Results: The admission rule (lines 339–367), Table 5, and Fig 2. Measures operating characteristics of leave-one-out admission.
- **What the passage is doing:** Reports Experiment C's false-admission rates, statistical power across sample sizes and signal strengths, the collinear-duplicate collapse, and comparison with logistic stacking.
- **In ordinary language:** Experiment C tested the admission rule on simulated solvers with known signal strength a. With five useless solvers, false admissions stayed low: 1.2% at 331 problem groups per split (matching the earlier trial's size). Admitting a genuinely useful solver needed a sizable effect: at 331 groups, power was only 1.7% at a = 0.10, 12.0% at a = 0.20, 39.3% at a = 0.30, and 83.3% at a = 0.50. The biggest surprise was redundancy. One useful solver at a = 0.50 passed 83.3% of the time, but when two near-identical useful solvers were tested together, at least one passed in only 2.0% of runs. Because dropping one duplicate leaves the other behind, leave-one-out Brier score barely moves. Also, ordinary logistic stacking beat the combiner under independent noise, so Brier score alone would not favor the combiner.
- **Evidence status:** `MODELED_LOCKED` (Experiment C simulation results (Table 5 and Fig 2))
- **Do not accidentally conclude:** A failed leave-one-out admission check does not prove a component is useless; it cannot tell a useless component from a redundant one.
- **Try it:** Why did putting two near-identical useful solvers into the pool drop admission from 83.3% to 2.0%?
- **Answer:** When one duplicate is removed for the leave-one-out test, the other duplicate still supplies the same signal, so the held-out Brier score barely worsens.

### P20. Integrated pipeline confirmation (Experiment I and Table 6)

- **Where we are:** Results: Experiment I (lines 368–386) and Table 6. First head-to-head test of the full pipeline against a simple bounded learner.
- **What the passage is doing:** Reports the 32-seed-block confirmation result where the original full pipeline lost to a keyed moving average and logged numerical allocation tolerance exceedances.
- **In ordinary language:** In Experiment I, the original full pipeline lost clearly to the development-selected simple system, a context-keyed moving average under the same ±0.05 bound. Across 32 fresh seed blocks, primary expected net utility was 0.6080 for the full system versus 0.6350 for the simple system, a gap of −0.0270 (95% CI −0.0300 to −0.0241). The largest shortfall appeared in stable context-dependent tasks (−0.0576). Inside the full pipeline, turning adaptive ranking on helped only slightly (+0.0056, below the +0.01 threshold), and exact allocation beat Sinkhorn transport. No arm ever attempted a forbidden action, but the full arm violated the numerical allocation tolerance in 4,768 of 30,720 episodes, failing its numerical criterion as well.
- **Evidence status:** `MODELED_LOCKED` (Pre-specified 32-seed-block confirmation (Table 6))
- **Do not accidentally conclude:** The 4,768 invalid allocations were numerical conservation tolerance exceedances in Sinkhorn transport, not observed physical harms.
- **Try it:** Did the full pipeline in Experiment I meet its +0.01 superiority threshold or its zero-invalid-allocation rule?
- **Answer:** No; it scored −0.0270 below the simple system and had 4,768 numerical allocation tolerance exceedances.

### P21. Diagnosing Experiment I and testing the revised pipeline (Experiment J and Table 7)

- **Where we are:** Results: Experiment J (lines 387–405) and Table 7. Explains the 72.1% clipping failure and tests the centered revision.
- **What the passage is doing:** Diagnoses independent clipping in Experiment I, shows that the revised pipeline beat the original by +0.0212 with zero invalid allocations, yet still lost to the simple comparator by −0.0087.
- **In ordinary language:** Inspecting Experiment I's logs exposed the exact same clipping trap seen in the Hope block. In 12,661 of 17,562 multi-option primary episodes (72.1%), every eligible action's correction sat pinned at −0.05, erasing all ranking differences. Experiment J tested a revised pipeline that centered corrections across actions before clipping, replaced hashed features with exact tokens, and fixed allocation auditing. On 32 fresh seed blocks, the revision beat the original full pipeline by +0.0212 (95% CI +0.0172 to +0.0251) with zero forbidden attempts and zero invalid allocations. Centering alone accounted for +0.0184 of that gain, while the hidden layer added nothing over linear memory (+0.0001). Yet the second pre-specified criterion still failed: the revised full pipeline scored −0.0087 (95% CI −0.0136 to −0.0039) below a simple keyed discounted Beta mean. It did beat that keyed comparator in the withheld shared family (+0.0334), prompting Experiment K.
- **Evidence status:** `MODELED_LOCKED` (Prospective 32-seed-block confirmation of revised pipeline (Table 7))
- **Do not accidentally conclude:** The +0.0334 advantage in Experiment J's shared family does not prove full-system superiority because the simple comparator was selected for context-specific families, not shared preferences.
- **Try it:** Which single change in Experiment J provided the clearest controlled evidence for the revision's improvement?
- **Answer:** Centering the learned corrections across eligible actions before clipping, which gave +0.0184 over the otherwise matched uncentered arm.

### P22. Testing a pooled comparator for shared preferences (Experiment K and Table 8)

- **Where we are:** Results: Experiment K (lines 406–424) and Table 8. Tests whether a simple pooled learner matches the revised pipeline on shared preferences.
- **What the passage is doing:** Compares the fixed Experiment J full pipeline against a development-selected pooled residual moving average across 48 fresh seed blocks.
- **In ordinary language:** Experiment K tested whether the full system's +0.0334 win in Experiment J's shared family survived against a simple learner allowed to pool feedback across contexts. Development on four shared-family seeds picked a pooled residual moving average at rate 0.1. On 48 fresh seed blocks, the primary contrast (full minus pooled in the shared family) was −0.0039 expected net utility per episode (95% CI −0.0109 to +0.0026; Monte Carlo SE 0.0035). That missed the +0.01 superiority criterion and spanned zero, proving neither equivalence nor a pooled advantage. The full system still beat the keyed comparator in the shared family (+0.0237) and still lost to the keyed comparator on the primary null/context/drift average (−0.0068).
- **Evidence status:** `MODELED_LOCKED` (Pre-specified 48-seed-block confirmation (Table 8))
- **Do not accidentally conclude:** Because the 95% CI (−0.0109 to +0.0026) includes zero, Experiment K establishes neither that the full system equals the pooled learner nor that the pooled learner is strictly superior.
- **Try it:** Why did the pooled comparator lose to the keyed comparator in the context family even though it matched the full system in the shared family?
- **Answer:** Because pooling averages feedback across all domains, which helps when one action is best everywhere (shared) but blurs preferences when each domain has a different best action (context).

### P23. Question selection and Sinkhorn transport (Experiment F, Tables 9–10)

- **Where we are:** Results: Question selection and transport (lines 425–461) and Tables 9–10. Evaluates Level 2 and Level 4 optional methods.
- **What the passage is doing:** Compares expected free energy against bounded contrasts for questioning, and Sinkhorn transport against greedy and exact allocators for resource matching.
- **In ordinary language:** Experiment F tested two optional mathematical modules: expected free energy (EFE) for asking questions and Sinkhorn transport for matching items to demands. EFE beat fixed-order questioning by −0.0039 in final decision loss, but showed no established gain over the simpler built-in bounded-contrast selector (−0.0003, 95% CI −0.0027 to +0.0021). EFE asked fewer questions and avoided noisy ones, yet had a slightly higher point estimate of unsafe decisions. Sinkhorn transport beat a greedy baseline on gap F1 and low-noise top-option agreement, but trailed the exact minimum-cost allocator on top-option agreement. Learning all five transport cost weights cut loss from 0.660 to 0.248, yet when restricted to the two non-safety weights the system actually permitted to adapt, loss fell only a tenth as much. Transport therefore failed its admission requirement to beat the exact allocator.
- **Evidence status:** `MODELED_LOCKED` (Experiment F simulation benchmarks (Tables 9 and 10))
- **Do not accidentally conclude:** Do not cite the 0.660-to-0.248 transport loss drop as an allowed system gain; it required adapting safety-critical weights that the frozen rules forbade.
- **Try it:** Why did Sinkhorn transport fail its adapter-specific admission gate even though it beat the greedy baseline?
- **Answer:** Because its admission gate required outperforming the exact allocator standing alone, not just a greedy baseline, and it did not.

### P24. Published methods (H-JEPA, RLCP) and the earlier human-rated admission trial

- **Where we are:** Results: Published methods and earlier trial (lines 462–482) and Table 11. Tests external models H-JEPA, RLCP, and Laya.
- **What the passage is doing:** Reports Experiments G1–G3 (H-JEPA role mismatch and veto trade-off; RLCP failure on Laya) and the earlier 1,288-solution human-rated admission trial.
- **In ordinary language:** Experiment G tested whether published AI methods fit the architecture's slots. H-JEPA succeeded on 48 of 50 FourRoom tasks, but it takes pixel images and outputs continuous motions—it did not fit a text-and-template planner and was never admitted to Level 3. Adding a frozen forbidden-zone veto cut forbidden steps from 379 to zero, while task success dropped from 96.0% to 76.0%: a veto blocks unsafe motion but does not create a safe detour. Experiment G3 applied RLCP to a fine-tuned Laya checkpoint on 15 city–country facts. It failed three of four pre-specified goals: a fresh linear probe still read the city at 99.3% (vs. 74.0% original), and the model followed contradicting context less often (18.1% vs. 84.7%). Finally, in an earlier admission trial on 1,288 human-rated MacGyver solutions (331 groups) and PIQA, no adapter was admitted. A fine-tuned Laya head beat a lexical baseline on PIQA by +0.080, but pretraining overlap on ModernBERT's 2-trillion-token corpus cannot be ruled out.
- **Evidence status:** `MEASURED_DATED` (External model evaluations (G1–G3) and MacGyver/PIQA public-data trial)
- **Do not accidentally conclude:** Do not count the +0.080 PIQA accuracy gain as proof of generalization (pretraining overlap is unexcluded), and do not treat the earlier trial's zero admissions as strong proof that those adapters lacked value.
- **Try it:** Why did the co-trained RLCP probe drop to chance while a fresh probe reached 99.3% on the same features?
- **Answer:** This is a known failure mode of adversarial removal: the model hid the signal from the specific co-trained probe without removing it from the representation.

## Discussion

### P25. Discussion: invariant limits, protection cost, strong comparators, and escape room

- **Where we are:** Discussion, first four subsections (lines 483–500). Synthesizes the trade-offs and explains the illustrative escape-room simulator.
- **What the passage is doing:** Interprets test-suite blind spots, the symmetric cost of 2B rank protection, why strong simple comparators mattered, and the non-evidential role of the escape-room simulator.
- **In ordinary language:** The discussion draws four practical lessons. First, passing invariant checks only confirms the specific paths tested; mutation testing proved that rule thresholds and silent no-op updates still slip past engagement checks. Second, rank protection has an inescapable symmetry: any bound B that blocks fabricated feedback beyond 2B also blocks true feedback from fixing bad priors beyond 2B, so prior rules must be validated independently. Third, because our simple comparators were deliberately strong, our negative results show that added complexity failed to pay off on these primary contrasts—not that complex learners never work. Fourth, to make frozen vetoes tangible, we built a small nine-chamber escape-room simulator with four hand-written scripts. The anchored script escaped 100% of runs while the naive script hit a fatal violation in 90.7%, but those rates follow directly from how the scripts were written and supply no evidence for the pipeline.
- **Evidence status:** `INTERPRETIVE` (Synthesis of findings and illustrative non-evidential simulator)
- **Do not accidentally conclude:** Do not cite the escape-room 100% vs. 90.7% rates as empirical evidence for the adaptive pipeline; it had no adaptive scoring and only four hand-coded scripts.
- **Try it:** Why must prior-scoring rules be validated separately when a hard adaptation bound B is enforced?
- **Answer:** Because if a prior rule is wrong by more than 2B, no amount of true outcome feedback can ever correct the ranking.

### P26. CPS/FTC analogy, design priorities, and study limitations

- **Where we are:** Discussion, final three subsections (lines 501–512). Connects to cyber-physical systems, lists four design priorities, and enumerates limitations.
- **What the passage is doing:** Maps frozen rules and bounded updates onto supervisory control, sets four concrete engineering priorities, and gives a candid inventory of implementation gaps and scope limits.
- **In ordinary language:** By analogy to cyber-physical fault-tolerant control, frozen rules act as a supervisory monitor while bounded adaptation acts inside a forward-invariant envelope. Four design priorities follow: test both update magnitude and rule content, preserve score contrasts inside the bound (via centering), benchmark against strong keyed and pooled simple learners, and design admission rules that handle correlated components as a group. The limitations are substantial and stated plainly. No physical system or real-world outcome was tested; worlds had only three to five options and synthetic probabilities. Several implementation pieces were incomplete: Mid-to-Low memory promotion read a constant provenance flag, surprise thresholds did not bind, context keys were empty in the base rule, latency budgets were measured rather than enforced, and level permissions were not on the live path. Compact adaptations of Hope, RLCP, and M3 say nothing about the full published methods on language tasks. Finally, one author and AI agents built and tested everything with no independent human replication yet.
- **Evidence status:** `SCOPE` (Design priorities and explicit limitations inventory)
- **Do not accidentally conclude:** Shared frozen checks produce identical safety outcomes across arms by construction, and zero observed violations never establish zero risk.
- **Try it:** What untested remedy does the paper suggest for the duplicate-component blind spot in admission testing?
- **Answer:** Removing correlated components as a group rather than testing each one individually with leave-one-out.

## Conclusions

### P27. Conclusions: what the bound gives, what failed, and what remains open

- **Where we are:** Conclusions (lines 513–520). Summarizes the full study verdict and open questions.
- **What the passage is doing:** Brings together the 2B theorem, the Experiment I–K negative results, the component failures, the three check limits, and the open question for real cyber-physical workloads.
- **In ordinary language:** In this frozen-rule architecture, a single bound B sets both an exact protection margin (2B) and an equal limit on correcting wrong priors. Across Experiments I, J, and K, the full system never outperformed strong simple learners held to that same bound (−0.0270 before revision, −0.0087 after revision, and −0.0039 with CI crossing zero against a pooled learner on shared preferences). Component experiments agreed: multi-scale momentum, residual memories, Hope, expected free energy, Sinkhorn transport, H-JEPA, and RLCP each failed to meet their target role criteria. Three check limits stood out: 76 passing tests missed a 0.87% no-op update bug, invariant tests missed rule-content and material-limit faults, and leave-one-out admission rejected near-duplicate useful components. No component earned deployment admission. Because simple learners inherit the exact same 2B protection from the bound, complex components must earn their keep by beating them—and whether frozen supervisory rules add measurable safety on real workloads remains open.
- **Evidence status:** `INTERPRETIVE` (Overall study conclusions and open research questions)
- **Do not accidentally conclude:** Do not conclude that this study measured the safety benefit of frozen checks themselves; every compared arm in Experiments I–K shared those same frozen checks.
- **Try it:** Why does the paper argue that complex components must outperform simple learners under the same bound?
- **Answer:** Because protection against fabricated feedback outside 2B comes from the bound itself, which simple learners already share.

## Supporting information, Data, and Acknowledgments

### P28. Supporting information (S1–S7, S1 File), Zenodo DOIs, and AI disclosure

- **Where we are:** Supporting information, Data and code availability, and Acknowledgments (lines 521–561). Maps every artifact, DOI, and AI contribution.
- **What the passage is doing:** Indexes S1–S7 Appendices and S1 File, records exact commits, hashes, and Zenodo DOIs for the 9.8 GB histories and Laya checkpoint, and discloses all AI tools used.
- **In ordinary language:** Seven appendices (S1 to S7) document the invariant checks, Experiment I–K designs, simulation reporting, the escape-room simulator, and every pre-specification deviation. S1 File ships the tested runtime (commit d9362b7, anchor hash 5c29a381eb7e), all analysis scripts, pinned Python environments, and the minimal confirmation dataset that recomputes all 62 headline I, J, and K numbers. Two Zenodo deposits hold files too large for S1 File: Record A (doi:10.5281/zenodo.24117501) holds the 9.8 GB of raw per-episode histories and admission solver scores, and Record B (doi:10.5281/zenodo.24117596) holds the fine-tuned Apache-2.0 Laya checkpoint. The Acknowledgments explicitly disclose AI use: Qwen assisted architecture design, while OpenAI Codex, Claude Code, and Google Antigravity wrote implementation, simulation, analysis, QC, and draft text. The author directed the work, checked outputs against underlying artifacts, and takes full responsibility.
- **Evidence status:** `SCOPE` (Provenance manifest, Zenodo DOIs, and AI authorship disclosure)
- **Do not accidentally conclude:** Third-party weights and datasets (H-JEPA, MacGyver ratings, PIQA) are referenced by commit or hash and not redistributed inside S1 File.
- **Try it:** Which two artifacts were deposited separately on Zenodo instead of inside S1 File, and why?
- **Answer:** Record A (9.8 GB of raw simulation histories and solver scores) and Record B (846 MB fine-tuned Laya checkpoint), separated due to file size and Apache-2.0 licensing.
