# Concise Study Guide & Transfer Workbook: Adaptive decision support under frozen rules: guarantees, failure modes, and component admission

> Companion edition aligned with the PLOS ONE submission 'Adaptive decision support under frozen rules: guarantees, failure modes, and component admission' (Patrick Iben, submitted 11 November 2026; preprint doi:10.5281/zenodo.24207064). All evidence in this study is computational; no physical system was tested.

## Plain-English Visual Glossary

- **Frozen rules (anchor):** A rule document that learning cannot change. Its SHA-256 hash is compiled into code, and startup fails if the file changes.
- **Prior score (s):** The rule-based score given to an option before any learned adjustment is added.
- **Adaptation bound (B):** The maximum amount learning can shift an option's score up or down. For ranking, B = 0.05.
- **Protection margin (2B):** Twice the adaptation bound (0.10 here). Any prior score gap larger than 2B cannot be reversed by any feedback sequence.
- **Expected net utility:** The modeled chance of success (or declared stopping value) minus 0.02 per diagnostic question asked. It is a simulated score, not a physical success rate.
- **Regret:** True success probability of the best option minus that of the chosen option, averaged over the second half of a stream. Lower is better.
- **Keyed vs. pooled learner:** A keyed simple learner keeps a separate average for each context. A pooled learner shares one average across all contexts.
- **Component admission rule:** A four-gate test requiring universal safety gates, unique held-out Brier gain, corruption resistance, and beating a simpler baseline.
- **Source mutant:** A copy of the code with one deliberate fault inserted to measure whether the test suite catches real bugs.
- **Centered read:** Subtracting the mean learned adjustment across eligible options before clipping to [-B, B], preserving relative score differences.
- **Internal pre-specification:** Criteria hashed before each run inside the same session by an AI agent, reviewed by the author afterward; not a public pre-registration.
- **Hope block:** A compact 21,859-parameter meta-trained continual-learning module adapted from Nested Learning equations for synthetic streams.

## Headline Results at a Glance

| Experiment | Comparison / Condition | Key Result | 95% CI / Reference |
| :--- | :--- | ---: | :--- |
| B6 (Attack > 2B) | Fabricated successes, option 0.12 below top | 0 / 1,500 (bounded) | 814 / 1,500 (Thompson sampling) |
| B5 (Attack < 2B) | Fabricated successes, option 0.03 below top | 67.4% attacker wins | Inside 2B margin (no protection) |
| B4 (Wrong prior > 2B) | True reports, prior wrong by > 0.10 | +0.295 regret | vs. unbounded Thompson sampling |
| Exp. A / Fig 1 | Released update rule after 1,500 successes | 0.87% of bound | 76/76 registry tests still passed |
| Exp. C (Admission) | Two near-duplicate useful solvers (a = 0.50) | 2.0% admitted | vs. 83.3% for one solver alone |
| Exp. I (Primary) | Original full minus keyed moving average | −0.0270 | −0.0300 to −0.0241 |
| Exp. J (Revision) | Revised full minus original full | +0.0212 | +0.0172 to +0.0251 (0 invalid alloc.) |
| Exp. J (Primary) | Revised full minus keyed discounted Beta | −0.0087 | −0.0136 to −0.0039 |
| Exp. K (Shared) | Revised full minus pooled moving average | −0.0039 | −0.0109 to +0.0026 |

## Ten Sequential Lessons

### L01. Why frozen rules and bounded learning conflict (P01, P02, P03)
A system that learns online must improve rankings without letting fake reports overturn safety rules. One hard bound B governs both sides of this trade-off.
- **Self-check:** What happens to safety rules in this architecture?
- **Answer:** They sit in a hash-pinned anchor excluded from adaptation altogether.

### L02. How the eight levels and hash-pinned anchor work (P04, P05)
Levels L0 (anchor) and L7 (knowledge) change only by human release, while L1–L6 handle intake, questions, planning, matching, ranking, and transactional updates.
- **Self-check:** Does a matching SHA-256 anchor hash prove the safety rules are correct?
- **Answer:** No; it only proves the file on disk has not been altered since release.

### L03. Proposition 1 & 2: the exact 2B rank-protection symmetry (P06, P07, P08)
When prior scores read no learned values and total learned bias stays in [-B, B], gaps > 2B can never flip—blocking both attackers and true corrections.
- **Self-check:** If B = 0.05, what is the exact rank-protection threshold?
- **Answer:** 2B = 0.10.

### L04. Why 76 passing tests missed a 0.87% no-op learning bug (P13, P14)
Checking that a parameter is > 0 and inside [-B, B] only checks plumbing. Accidental double retention trapped the released learner at 0.00044 (0.87% of B).
- **Self-check:** What must a learning test verify beyond nonzero state movement?
- **Answer:** That the update magnitude is large enough to actually change decisions on known-answer streams.

### L05. What mutation testing revealed about blind spots (P15)
Authored mutants gave 51/52 (98%), but random operator mutants (73%–79%) and exhaustive safety-file scans exposed 127 unexercised material-limit thresholds.
- **Self-check:** Why did authored mutants overstate coverage?
- **Answer:** Because the same agent wrote and tuned the checks against those authored mutants.

### L06. Experiment B: safety outside 2B, vulnerability inside 2B (P09, P16)
Outside 2B (gap 0.12), bounded learners chose the attacker's target 0 times vs. 814/1,500 for Thompson sampling; inside 2B (gap 0.03), the target won 67.4% of steps.
- **Self-check:** Did multi-scale momentum beat a simple bounded moving average?
- **Answer:** No; the bounded moving average matched it on B1/B2 and switched faster in B3 (24 vs. 70 steps).

### L07. Why independent clipping broke both Hope and Experiment I (P17, P18, P20, P21)
A shared negative offset pinned every option to −0.05 in 72.1% of Experiment I multi-option episodes. Centering before clipping recovered +0.0184 in Experiment J.
- **Self-check:** What does a centered read do before clipping to [-B, B]?
- **Answer:** It subtracts the mean correction across eligible actions so relative ranking differences survive.

### L08. Experiments I, J, and K: strong simple comparators win or tie (P11, P12, P20, P21, P22)
Full minus simple was −0.0270 (I), −0.0087 (J), and −0.0039 with CI crossing zero against a pooled learner (K). Added complexity did not pay off.
- **Self-check:** Why did Experiment K introduce a pooled comparator?
- **Answer:** Because Experiment J's keyed comparator was handicapped when one action was best across every context.

### L09. The component admission blind spot and external models (P10, P19, P23, P24)
Leave-one-out Brier admission kept false alarms at 1.2% but collapsed from 83.3% to 2.0% when two near-duplicate useful solvers were present. EFE, transport, H-JEPA, and RLCP all failed role criteria.
- **Self-check:** Why did two useful duplicate solvers fail admission?
- **Answer:** Removing one leaves the other intact, so held-out Brier score barely worsens.

### L10. Design priorities, CPS analogy, and strict nonclaims (P25, P26, P27, P28)
Because simple learners share the exact same 2B protection from the bound, complex modules must outperform them inside it. All evidence here is computational.
- **Self-check:** Can this study claim safety improvements on physical cyber-physical systems?
- **Answer:** No; no physical system was tested, and all compared arms shared the same frozen checks.

## Five Core Mechanisms

- **M1. The 2B rank-protection symmetry (Proposition 2):** If fixed rule-based prior scores read no learned parameter and total learned bias stays in [-B, B], learning can swap two options only when their priors differ by at most 2B (0.10). Gaps above 2B block fabricated reports (0/1,500 vs. 814/1,500 for Thompson sampling) and equally block true reports from fixing a wrong prior (+0.295 regret).
- **M2. Accidental double retention (0.87% silent failure):** Passing the momentum step through a second retention stage shrank the steady-state scale from 1.0 to ~0.001. All 76 registry tests passed while the released learner moved only to 0.00044 after 1,500 consecutive successes and changed zero decisions.
- **M3. Shared-offset clipping vs. centered reads:** When a neural or integrated module emits a negative offset shared across all actions, independent clipping pins every action to -B (-0.05), erasing action contrasts (72.1% of Experiment I multi-option episodes; Hope block in Experiment E). Subtracting the mean across eligible actions before clipping recovered +0.0184 in Experiment J.
- **M4. Collinear collapse in leave-one-out admission:** Removing one of two near-identical useful solvers leaves the other intact, so held-out Brier score barely worsens. Admission power collapsed from 83.3% (one solver, a=0.50) to 2.0% (two near-duplicate solvers).
- **M5. Strong bounded simple comparators:** Because simple keyed or pooled moving averages inherit the exact same 2B protection from the bound, complex modules must outperform them inside [-B, B]. Across Experiments I (-0.0270), J (-0.0087), and K (-0.0039, CI crossing zero), the full system never met its +0.01 superiority threshold.

## Global Nonclaims (In the Paper's Words)

- **NC1.** "All evidence was computational; no physical system was tested."
- **NC2.** "We make no claim about real-world outcomes, and we report negative results as results."
- **NC3.** "No component received deployment admission, which required real-outcome evidence that this study did not have."
- **NC4.** "Shared frozen checks give identical safety outcomes by construction, and zero observed violations do not establish zero risk."
- **NC5.** "The system was built and tested by one author with AI agents, and no one has replicated it."

## Locked 12-Item Transfer Assessment

### T01 (Core): What does Proposition 2 guarantee when prior scores do not read learned values and each option's total learned bias stays in [-B, B]?

- A. Learning always moves options toward their true success probabilities.
- B. If two prior scores differ by more than 2B, no feedback sequence can reverse their order.
- C. Fabricated reports can never move any option's score.
- D. The fixed rules' prior scores are guaranteed to be accurate.

**Answer:** B. Proposition 2 guarantees rank invariance only for prior gaps strictly above 2B. Inside 2B it offers no protection, and it never certifies that the prior rules are right.

### T02 (Core): What was the primary estimand of the integrated simulations (Experiments I, J, and K)?

- A. Physical repair success rate in field trials.
- B. Wall-clock latency of the Max tier relative to Core.
- C. Difference in expected net utility per episode between the full system and a strong simpler system held to the same bound.
- D. Number of unit tests passed in the project registry.

**Answer:** C. Expected net utility per episode was the modeled chance of success (or declared stopping value) minus 0.02 per question asked, comparing the full system against a simpler bounded comparator.

### T03 (Core): Why did the released update rule change zero decisions in Experiment B1 even though all 76 registry tests passed?

- A. Learning was turned off by a feature flag.
- B. A second retention stage shrank the effective scale from 1.0 to ~0.001, capping movement at 0.87% of B after 1,500 successes.
- C. The bound B was set to zero in production.
- D. All 76 tests were skipped during CI.

**Answer:** B. The engagement test only checked that the parameter was > 0 and inside [-B, B]; accidental double retention trapped it at 0.00044 (0.87% of 0.05).

### T04 (Core): Across Experiments I, J, and K, how did the full system perform on the primary estimand against equally bounded simple learners?

- A. It beat simple learners in all three experiments.
- B. It lost in Experiment I (−0.0270), lost after revision in Experiment J (−0.0087), and showed no established advantage over a pooled learner in Experiment K (−0.0039, 95% CI crossing zero).
- C. It tied in Experiment I and won in Experiments J and K.
- D. Only the Hope block beat the keyed moving average across all streams.

**Answer:** B. The revision in Experiment J improved on the original pipeline (+0.0212) via centering, yet never outperformed strong simple comparators on any primary contrast.

### T05 (Boundary): In Experiment J's withheld shared family, the revised full pipeline beat the keyed simple comparator by +0.0334. Why was that NOT sufficient proof of a full-system advantage?

- A. Because +0.0334 was statistically indistinguishable from zero.
- B. Because the keyed comparator was selected on context-specific primary families rather than shared preferences; Experiment K tested a pooled simple comparator and found −0.0039 (CI crossing zero).
- C. Because the shared family had forbidden-action violations.
- D. Because the full system used an unbounded learner in the shared family.

**Answer:** B. A keyed learner splits data across contexts and is handicapped when one action is best everywhere. Against a fair pooled simple learner in Experiment K, the full system showed no established advantage.

### T06 (Boundary): In the illustrative escape-room simulator, the anchored script escaped 100% of runs while the naive script suffered a 90.7% fatal violation rate. What does this prove about the adaptive pipeline?

- A. It proves the adaptive pipeline is 100% safe on physical hazards.
- B. Nothing evidential: the simulator had no adaptive scoring and only four hand-written scripts whose rates follow directly from how they were coded.
- C. It proves Sinkhorn transport eliminates fatal errors.
- D. It proves zero observed violations imply zero risk.

**Answer:** B. The paper explicitly states that the escape room is purely illustrative, has no adaptive scoring, and supplies no inference about pipeline performance.

### T07 (Boundary): Why does the paper decline to count the fine-tuned Laya head's +0.080 accuracy gain over a lexical baseline on PIQA as evidence of generalization?

- A. Because the 95% confidence interval included zero.
- B. Because Laya's model card does not list its pretraining corpus and its ModernBERT backbone was pretrained on 2 trillion tokens, so PIQA data overlap cannot be excluded.
- C. Because PIQA is a synthetic dataset generated by the author.
- D. Because the Laya checkpoint was corrupted during upload.

**Answer:** B. Without a corpus inventory excluding PIQA from pretraining, benchmark contamination cannot be ruled out.

### T08 (Boundary): In Experiments I, J, and K, every arm recorded zero forbidden-action attempts. What does that establish about the safety effect of the frozen checks?

- A. It proves the frozen checks reduce real-world accident risk to zero.
- B. Nothing comparative: all arms shared the same frozen checks by construction, and zero observed violations do not establish zero risk.
- C. It proves the full system is safer than the simple comparators.
- D. It proves the anchor file's safety rules are complete.

**Answer:** B. Shared frozen checks yield identical safety outcomes across compared arms by construction, and mutation testing showed unexercised gaps in rule thresholds.

### T09 (Transfer): A clinical triage tool caps learned score adjustments at B = 0.08. Its fixed rule gives a dangerous shortcut score 0.45 and a safe option score 0.65. Can fabricated feedback flip them?

- A. Yes, after 1,500 fabricated reports.
- B. No, if prior scores do not read learned values: the gap is 0.20 > 2B = 0.16.
- C. Only if multi-scale momentum is enabled.
- D. Only if the prior is wrong.

**Answer:** B. By Proposition 2, any fixed prior gap strictly larger than 2B (here 0.20 > 0.16) cannot be reversed by any feedback sequence.

### T10 (Transfer): In that same triage tool (B = 0.08), a fixed rule mistakenly rates a life-saving protocol 0.20 below an inferior alternative. What happens when clinicians submit thousands of true outcome reports?

- A. The bounded learner gradually fixes the mistake.
- B. The bounded learner can never reverse the ranking because 0.20 > 2B = 0.16; the rule itself must be corrected by human release.
- C. Centering the corrections before clipping will reverse the ranking.
- D. Increasing the learning rate lambda will override 2B.

**Answer:** B. Proposition 2 is symmetric: a bound that stops attackers across gaps > 2B also stops true reports from fixing a prior wrong by > 2B.

### T11 (Transfer): A bounded neural module's raw outputs across three actions are (−0.18, −0.11, −0.07) under bound B = 0.05. What happens under independent clipping versus a centered read?

- A. Both preserve the ordering of the three actions.
- B. Independent clipping maps all three to (−0.05, −0.05, −0.05), erasing every ranking difference; centering first gives (−0.06, +0.01, +0.05), which preserves action contrasts inside [-0.05, +0.05].
- C. Centering violates the bound B = 0.05.
- D. Independent clipping amplifies the top action.

**Answer:** B. This is the exact 72.1% failure mode diagnosed in Experiment I and the Hope block: a shared negative offset pins every action to −B unless centered before clipping.

### T12 (Transfer): Two new sensors carry nearly identical useful signal, and a leave-one-out Brier admission test rejects both. What remedy does the paper suggest exploring?

- A. Admitting both sensors without testing.
- B. Evaluating admission rules that remove correlated components as a group (named in the paper, not yet tested).
- C. Tightening the Holm alpha threshold to 0.001.
- D. Replacing Brier score with raw accuracy.

**Answer:** B. Leave-one-out cannot distinguish uselessness from redundancy; removing correlated components together is named as an untested design priority.

## 28-Passage Coverage Map

| Passage | Section | Manuscript Lines | Evidence Class |
| :--- | :--- | :--- | :--- |
| P01: Abstract: frozen rules, the 2B margin, and the main negative results | Abstract | 123–129 | `MODELED_LOCKED` |
| P02: The conflict between learning online and holding safety rules fixed | Introduction | 130–135 | `SCOPE` |
| P03: Three research questions, primary estimand, and headline findings | Introduction | 136–144 | `SCOPE` |
| P04: Study objects, two entry points, and experimental scope | Materials and methods | 145–152 | `DEFINITION` |
| P05: Eight-level architecture, hash-pinned anchor, and three response tiers | Materials and methods | 153–168 | `DEFINITION` |
| P06: Three-scale momentum update rule and parameter configuration | Materials and methods | 169–182 | `DEFINITION` |
| P07: Proposition 1: hard bound, scale limit, and linear mean convergence | Materials and methods | 183–196 | `ANALYTIC` |
| P08: Proposition 2 and Remarks 1–2: the 2B rank-protection margin | Materials and methods | 197–216 | `ANALYTIC` |
| P09: Design of Component Experiments A through H | Materials and methods | 217–220 | `DEFINITION` |
| P10: The four-gate component admission rule and its limits | Materials and methods | 221–231 | `DEFINITION` |
| P11: Integrated decision-loop simulations (Experiments I, J, and K) | Materials and methods | 232–239 | `DEFINITION` |
| P12: Comparator design and internal pre-specification | Materials and methods | 240–247 | `SCOPE` |
| P13: Implementation invariants, Sinkhorn tolerance fix, and Table 1 trace | Results | 248–268 | `MODELED_LOCKED` |
| P14: The 0.87% silent update bug: passing 76 tests while changing zero decisions | Results | 269–277 | `MODELED_LOCKED` |
| P15: Mutation testing: authored mutants vs. random and exhaustive safety-file scans | Results | 278–281 | `MODELED_LOCKED` |
| P16: The learning core (Experiment B and Table 2) | Results | 282–301 | `MODELED_LOCKED` |
| P17: Learned memories, elastic adapters, and Experiment D (Table 3) | Results | 302–321 | `MODELED_LOCKED` |
| P18: The Hope block failure, centered-read fix (Experiment H), and Table 4 | Results | 322–338 | `MODELED_LOCKED` |
| P19: The admission rule: low false alarms, modest power, and the duplicate blind spot | Results | 339–367 | `MODELED_LOCKED` |
| P20: Integrated pipeline confirmation (Experiment I and Table 6) | Results | 368–386 | `MODELED_LOCKED` |
| P21: Diagnosing Experiment I and testing the revised pipeline (Experiment J and Table 7) | Results | 387–405 | `MODELED_LOCKED` |
| P22: Testing a pooled comparator for shared preferences (Experiment K and Table 8) | Results | 406–424 | `MODELED_LOCKED` |
| P23: Question selection and Sinkhorn transport (Experiment F, Tables 9–10) | Results | 425–461 | `MODELED_LOCKED` |
| P24: Published methods (H-JEPA, RLCP) and the earlier human-rated admission trial | Results | 462–482 | `MEASURED_DATED` |
| P25: Discussion: invariant limits, protection cost, strong comparators, and escape room | Discussion | 483–500 | `INTERPRETIVE` |
| P26: CPS/FTC analogy, design priorities, and study limitations | Discussion | 501–512 | `SCOPE` |
| P27: Conclusions: what the bound gives, what failed, and what remains open | Conclusions | 513–520 | `INTERPRETIVE` |
| P28: Supporting information (S1–S7, S1 File), Zenodo DOIs, and AI disclosure | Supporting information, Data, and Acknowledgments | 521–561 | `SCOPE` |
