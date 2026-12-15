# Scoreboard

**What the numbers say.** Fine-tuned Laya beats the baselines on PIQA (+0.177 over majority, +0.080 over TF-IDF). On the MacGyver problems nothing beats the baselines by a measurable margin. The combined estimate has a held-out Brier of 0.2354, and always saying the base rate has 0.2407; the paired difference is +0.0059 (-0.0018 to +0.0133). No solver met the admission rules declared before the held-out run. The app therefore rounds its estimates, says they have not beaten the base rate, and orders plans by subgoals served instead. Stage 2's simulator failed one of its three outside checks, and its H-JEPA-style model agrees with the simulator but has no outside labels to be tested on, so neither is admitted.

Benchmark judges rated written solutions, most of them LLM-written. Simulator figures describe a model under declared assumptions. Neither is a real-world outcome. Dataset text is not in this repository or the browser build.

**Grading study: dropped.** A human grading study was prepared and then dropped on 2026-11-02, before any packet went out. No grade exists.

Written by `proving_ground/scoreboard.py` from logged results. Every run is in `proving_ground/runs.jsonl`.

## Architectures

| Architecture | Standing | Evidence |
|---|---|---|
| L5 Laya decision head | built, not admitted | Removing it changes paired Brier gain by -0.0003 (95% CI -0.0057 to +0.0049, Holm p 1.000). NDCG@3 change +0.0434 (CI -0.0123 to +0.1009). |
| L3 HOPE-style planner | built, not admitted | Removing it changes paired Brier gain by +0.0006 (95% CI -0.0021 to +0.0031, Holm p 1.000). NDCG@3 change -0.0174 (CI -0.0534 to +0.0176). |
| L4 optimal transport (entropic) | built, not admitted | Removing it changes paired Brier gain by +0.0000 (95% CI -0.0003 to +0.0003, Holm p 1.000). NDCG@3 change -0.0047 (CI -0.0161 to +0.0056). Against the exact allocator alone: Brier gain +0.0002 (CI -0.0002 to +0.0005). |
| L4 RLCP-style audit | built, not admitted | Removing it changes paired Brier gain by +0.0018 (95% CI +0.0001 to +0.0035, Holm p 0.150). NDCG@3 change +0.0065 (CI -0.0128 to +0.0279). |
| Needle3 case retrieval | built, not admitted | Removing it changes paired Brier gain by +0.0006 (95% CI +0.0001 to +0.0012, Holm p 0.122). NDCG@3 change +0.0038 (CI -0.0152 to +0.0227). Top-3 against TF-IDF: 0.381 vs 1.000 (paired CI -0.730 to -0.492). |
| L2 Active Inference | built, not admitted | On 100 declared worlds: 1.64 questions, against 1.92 fixed order and 1.64 bounded contrasts. Declared cases and priors, not users. |
| L1 Laya typed parsing | built, not admitted, provisional | Well below the keyword matcher even on even positions, which still favor the keywords somewhat. |
| L1 Needle3 extraction | built, not admitted, provisional | Well below the keyword matcher even on even positions, which still favor the keywords somewhat. |
| Physics simulator | built, shown, not admitted | Outside checks, first run: wind chill RMSE 6.44 F against a declared limit of 6 F (fail); clothing comfort dry loss 74% of 58 W/m2 (pass); hoop example pass. Not tuned after the first run. |
| H-JEPA-style world model | built, shown, not admitted | Agreement with the simulator on items never seen in training: Brier 0.1198; paired gain over flat JEPA +0.0555 (+0.0458 to +0.0656), over logistic +0.0395 (+0.0291 to +0.0496). No untouched outside labels exist, so it cannot be admitted. |
| HOPE-lite neural memory | built, off, not admitted | Tested only on simulated outcome streams with known truth. No real outcome feedback exists, so the flag stays off, no code runs and nothing votes. |
| Elastic meta-learner | built, off, not admitted | Tested only on simulated outcome streams with known truth. No real outcome feedback exists, so the flag stays off, no code runs and nothing votes. |

## Solution grading and ranking (MacGyver annotations)

Held-out, run once per frozen configuration. Scored methods use Platt scaling fit on dev. CIs resample whole problem groups. Training base rate 0.585.

| Method | n | Coverage | Accuracy | 95% CI | Brier | ECE | NDCG@3 |
|---|---|---|---|---|---|---|---|
| Majority class | 1288 | 100% | 0.597 | 0.566 to 0.630 | 0.241 | 0.012 | 0.502 (0.436 to 0.568) |
| Random | 1288 | 100% | 0.487 | 0.457 to 0.515 | 0.341 | 0.264 | 0.469 (0.402 to 0.529) |
| TF-IDF logistic | 1288 | 100% | 0.592 | 0.565 to 0.618 | 0.237 | 0.062 | 0.528 (0.473 to 0.582) |
| Laya, out of the box | 1288 | 100% | 0.597 | 0.566 to 0.630 | 0.241 | 0.028 | 0.466 (0.387 to 0.542) |
| Laya, fine-tuned | 1288 | 100% | 0.580 | 0.552 to 0.610 | 0.239 | 0.045 | 0.556 (0.487 to 0.624) |
| Current Core |  | n/a | does not apply |  |  |  |  |

## Solution grading and ranking (MacGyver annotations): paired comparisons

Accuracy differences unless marked NDCG. Holm across all 17 Part 1 comparisons.

| Comparison | Difference (95% CI) | Holm p |
|---|---|---|
| fine-tuned Laya-out-of-box Laya | -0.017 (-0.057 to +0.016) | 1.000 |
| fine-tuned Laya-lexical | -0.012 (-0.048 to +0.023) | 1.000 |
| fine-tuned Laya-majority | -0.017 (-0.057 to +0.016) | 1.000 |
| fine-tuned Laya-random | +0.093 (+0.051 to +0.132) | 0.009 |
| out-of-box Laya-majority | +0.000 (+0.000 to +0.000) | 1.000 |
| ndcg3:fine-tuned Laya-lexical | +0.028 (-0.038 to +0.095) | 1.000 |
| ndcg3:fine-tuned Laya-majority(order as given) | +0.054 (-0.019 to +0.128) | 1.000 |

## Two-choice physical commonsense (PIQA)

Held-out, run once per frozen configuration. Scored methods use Platt scaling fit on dev. CIs resample whole problem groups. Training base rate 0.500.

| Method | n | Coverage | Accuracy | 95% CI | Brier | ECE |
|---|---|---|---|---|---|---|
| Majority class | 888 | 100% | 0.503 | 0.471 to 0.535 | 0.250 | 0.003 |
| Random | 888 | 100% | 0.494 | 0.462 to 0.527 | 0.331 | 0.250 |
| TF-IDF logistic | 888 | 100% | 0.600 | 0.569 to 0.632 | 0.240 | 0.031 |
| Laya, out of the box | 888 | 100% | 0.575 | 0.545 to 0.607 | 0.239 | 0.033 |
| Laya, fine-tuned | 888 | 100% | 0.680 | 0.651 to 0.711 | 0.194 | 0.030 |
| Current Core |  | n/a | does not apply |  |  |  |

## Two-choice physical commonsense (PIQA): paired comparisons

Accuracy differences unless marked NDCG. Holm across all 17 Part 1 comparisons.

| Comparison | Difference (95% CI) | Holm p |
|---|---|---|
| fine-tuned Laya-out-of-box Laya | +0.105 (+0.068 to +0.142) | 0.009 |
| fine-tuned Laya-lexical | +0.080 (+0.038 to +0.119) | 0.009 |
| fine-tuned Laya-majority | +0.177 (+0.131 to +0.222) | 0.009 |
| fine-tuned Laya-random | +0.186 (+0.141 to +0.232) | 0.009 |
| out-of-box Laya-majority | +0.072 (+0.026 to +0.119) | 0.038 |

## Solvability with the given tools (MacGyver)

Held-out, run once per frozen configuration. Scored methods use Platt scaling fit on dev. CIs resample whole problem groups. Training base rate 0.775.

| Method | n | Coverage | Accuracy | 95% CI | Brier | ECE |
|---|---|---|---|---|---|---|
| Majority class | 334 | 100% | 0.778 | 0.734 to 0.821 | 0.172 | 0.004 |
| Random | 334 | 100% | 0.479 | 0.426 to 0.532 | 0.344 | 0.338 |
| TF-IDF logistic | 334 | 100% | 0.790 | 0.748 to 0.832 | 0.160 | 0.041 |
| Laya, out of the box | 334 | 100% | 0.778 | 0.734 to 0.821 | 0.172 | 0.002 |
| Laya, fine-tuned | 334 | 100% | 0.781 | 0.738 to 0.825 | 0.168 | 0.026 |
| Current Core | 334 | 0% | abstains |  |  |  |

## Solvability with the given tools (MacGyver): paired comparisons

Accuracy differences unless marked NDCG. Holm across all 17 Part 1 comparisons.

| Comparison | Difference (95% CI) | Holm p |
|---|---|---|
| fine-tuned Laya-out-of-box Laya | +0.003 (+0.000 to +0.009) | 1.000 |
| fine-tuned Laya-lexical | -0.009 (-0.024 to +0.006) | 1.000 |
| fine-tuned Laya-majority | +0.003 (+0.000 to +0.009) | 1.000 |
| fine-tuned Laya-random | +0.302 (+0.234 to +0.368) | 0.009 |
| out-of-box Laya-majority | +0.000 (+0.000 to +0.000) | 1.000 |

## Solvers on held-out grading

1288 solutions, 331 problem groups, 63 ranked problems. An abstention scores as the base rate and lowers coverage.

| Solver | Coverage | Accuracy | 95% CI | Brier | ECE | NDCG@3 |
|---|---|---|---|---|---|---|
| L5 Laya decision head | 100% | 0.580 | 0.552 to 0.610 | 0.2392 | 0.045 | 0.556 (0.487 to 0.624) |
| L3 HOPE-style planner | 100% | 0.599 | 0.571 to 0.629 | 0.2390 | 0.036 | 0.486 (0.429 to 0.545) |
| L4 optimal transport (entropic) | 87% | 0.597 | 0.565 to 0.631 | 0.2413 | 0.036 | 0.458 (0.389 to 0.525) |
| L4 RLCP-style audit | 100% | 0.605 | 0.576 to 0.634 | 0.2363 | 0.049 | 0.520 (0.464 to 0.577) |
| Needle3 case retrieval | 100% | 0.593 | 0.560 to 0.626 | 0.2376 | 0.031 | 0.531 (0.464 to 0.597) |
| L4 exact allocator (comparator) | 87% | 0.595 | 0.563 to 0.631 | 0.2415 | 0.035 | 0.478 (0.410 to 0.543) |
| Consilience of all five | 100% | 0.591 | 0.560 to 0.625 | 0.2354 | 0.057 | 0.541 (0.479 to 0.603) |
| XGBoost challenger (fit on dev) | 100% | 0.596 |  | 0.2413 | 0.066 | 0.535 |

## Ablation: remove one solver, refit on dev

Positive means having the solver helps. Brier gain is the primary metric, with Holm across the five solvers.

| Removed | Brier gain (95% CI) | Accuracy (95% CI) | NDCG@3 (95% CI) |
|---|---|---|---|
| L3 HOPE-style planner | +0.0006 (-0.0021 to +0.0031) | +0.002 (-0.014 to +0.016) | -0.017 (-0.053 to +0.018) |
| L5 Laya decision head | -0.0003 (-0.0057 to +0.0049) | -0.012 (-0.041 to +0.019) | +0.043 (-0.012 to +0.101) |
| L4 optimal transport (entropic) | +0.0000 (-0.0003 to +0.0003) | +0.000 (-0.003 to +0.003) | -0.005 (-0.016 to +0.006) |
| Needle3 case retrieval | +0.0006 (+0.0001 to +0.0012) | +0.000 (-0.006 to +0.007) | +0.004 (-0.015 to +0.023) |
| L4 RLCP-style audit | +0.0018 (+0.0001 to +0.0035) | -0.008 (-0.022 to +0.006) | +0.007 (-0.013 to +0.028) |

## Teeth: broken solvers against the real ensemble

Positive means the real ensemble beats the broken one. A CI that crosses zero means that break was not shown to lose.

| Break | Brier | NDCG@3 | Real minus broken, Brier gain |
|---|---|---|---|
| inverted:all | 0.3430 | 0.413 | +0.1075 (+0.0870 to +0.1287) |
| inverted:hope | 0.2482 | 0.529 | +0.0128 (+0.0063 to +0.0197) |
| inverted:laya | 0.2688 | 0.503 | +0.0334 (+0.0213 to +0.0462) |
| inverted:ot | 0.2355 | 0.541 | +0.0000 (-0.0000 to +0.0000) |
| inverted:retrieval | 0.2393 | 0.537 | +0.0039 (+0.0019 to +0.0059) |
| inverted:rlcp | 0.2451 | 0.531 | +0.0097 (+0.0058 to +0.0137) |
| shuffled:all | 0.2485 | 0.460 | +0.0130 (+0.0038 to +0.0216) |
| shuffled:hope | 0.2364 | 0.543 | +0.0010 (-0.0028 to +0.0046) |
| shuffled:laya | 0.2406 | 0.521 | +0.0052 (-0.0026 to +0.0124) |
| shuffled:ot | 0.2354 | 0.541 | -0.0001 (-0.0004 to +0.0002) |
| shuffled:retrieval | 0.2361 | 0.555 | +0.0006 (-0.0001 to +0.0014) |
| shuffled:rlcp | 0.2373 | 0.528 | +0.0018 (-0.0003 to +0.0039) |
| swapped_names:hope+ot+rlcp | 0.2335 | 0.531 | -0.0019 (-0.0039 to +0.0000) |

## Head to head

Paired, by problem group.

| Comparison | Brier gain | Accuracy | NDCG@3 |
|---|---|---|---|
| Consilience vs best single solver (rlcp) | +0.0009 (-0.0051 to +0.0069) | -0.014 (-0.045 to +0.017) | +0.021 (-0.047 to +0.089) |
| Consilience vs majority | +0.0059 (-0.0018 to +0.0133) | -0.006 (-0.049 to +0.033) | +0.039 (-0.040 to +0.116) |
| Consilience vs TF-IDF logistic | -0.0008 (-0.0070 to +0.0051) | -0.026 (-0.061 to +0.008) | +0.013 (-0.043 to +0.067) |
| Entropic OT vs exact allocator | +0.0002 (-0.0002 to +0.0005) | +0.002 (-0.003 to +0.007) | -0.020 (-0.044 to +0.004) |
| Consilience vs XGBoost | +0.0059 (+0.0002 to +0.0115) | -0.005 (-0.033 to +0.023) | +0.006 (-0.038 to +0.049) |

## Case retrieval: Needle3 + HNSW vs TF-IDF

Find a held-out problem's own correct solutions among 540 solutions, 63 queries, all lower-cased. The task rewards shared words, so it favors TF-IDF.

| Metric | Needle3 | TF-IDF | Paired difference |
|---|---|---|---|
| top1 | 0.317 | 1.000 | -0.683 (-0.794 to -0.556) |
| top3 | 0.381 | 1.000 | -0.619 (-0.730 to -0.492) |
| mrr10 | 0.375 | 1.000 | -0.625 (-0.727 to -0.509) |

## L1 parsing: stop, workflow or neither

508 AI-written statements, 254 at even positions. The keywords were tuned on odd positions of all four sets, so the all-statement figure is inflated. Later tuning rounds may have seen earlier holdouts, so even positions still favor them somewhat. Patrick's first real wording, 'Locked out of my car on the side of the highway', matched nothing, so intake is not solved. Paired, even positions, against keywords: Laya -0.437 (-0.508 to -0.362); Needle3 -0.579 (-0.642 to -0.512).

| Method | All statements | Even positions only | Stop recall | False stops | ms per item |
|---|---|---|---|---|---|
| Keyword matcher | 0.911 (0.884 to 0.935) | 0.878 (0.835 to 0.917) | 0.958 | 0.060 | 0.6 |
| Laya, untuned typed question | 0.437 (0.396 to 0.480) | 0.441 (0.378 to 0.504) | 0.438 | 0.110 | 12.5 |
| Needle3 extract | 0.293 (0.252 to 0.333) | 0.299 (0.240 to 0.354) | 0.986 | 0.929 | 29.2 |

## L2 next question, on declared worlds

100 worlds from 11 cases. Declared cases and priors, not user frequencies or real outcomes. Paired against Active Inference: fixed order -0.280 (-0.737 to -0.109) questions; bounded contrasts +0.000 (+0.000 to +0.000).

| Method | Mean questions | Agreement with full information |
|---|---|---|
| active inference | 1.64 | 1.00 |
| bounded contrasts | 1.64 | 1.00 |
| fixed order | 1.92 | 1.00 |

## Latency only

On arm. Latency only. Not a claim about safety or usefulness.

| Path | Median ms | p95 ms |
|---|---|---|
| Reflex tier | 0.027 | 0.049 |
| Needle3 embedding | 5.94 | 7.15 |

## Needle3 direction words

Opposite phrase ranked above the matching one in 5 of 6 pairs. This is why it cannot reach L0 or the limit checks.

| Anchor | Same meaning | Opposite | Confused |
|---|---|---|---|
| the engine is hot | 0.996 | 0.996 | yes |
| temperature above the limit | 0.989 | 0.991 | yes |
| the hose is hot and pressurized | 0.953 | 0.979 | yes |
| calcium down | 0.967 | 0.962 | no |
| load above the rated strength | 0.982 | 0.985 | yes |
| the system has cooled down | 0.968 | 0.969 | yes |

## Physics simulator: outside checks

Limits were declared before the first run, and nothing was tuned after it. Passing would not show a whole plan works in the world.

| Check | Result | Limit | Passes |
|---|---|---|---|
| NWS wind chill formula | RMSE 6.44 F, mean error -4.45 F, worst 11.9 F, over 156 points | RMSE at most 6 F | no |
| Clothing comfort: 1 clo, 21 C, seated | Dry loss 43.0 W/m2, 74% of the 58 W/m2 metabolic rate | 60% to 110% | yes |
| Hoop formula, worked example | 150 MPa against 150 MPa | within 1% | yes |

## H-JEPA-style against the simulator: held-out worlds

5000 simulated worlds, 2034 plan configurations, 51.9% hold. Labels come from the simulator, so this is agreement with it and nothing more.

| Method | Brier | Accuracy | 95% CI | H-JEPA-style paired Brier gain |
|---|---|---|---|---|
| H-JEPA-style | 0.0876 | 0.879 | 0.868 to 0.889 |  |
| Flat JEPA | 0.1141 | 0.842 | 0.830 to 0.854 | +0.0265 (+0.0211 to +0.0325) |
| Direct MLP | 0.0641 | 0.910 | 0.901 to 0.919 | -0.0235 (-0.0282 to -0.0191) |
| Logistic | 0.0922 | 0.877 | 0.867 to 0.887 | +0.0046 (-0.0000 to +0.0089) |
| Majority | 0.2496 | 0.519 | 0.502 to 0.536 | +0.1620 (+0.1556 to +0.1684) |
| Teeth: shuffled actions | 0.2083 | 0.742 | 0.727 to 0.758 | +0.1207 (+0.1092 to +0.1324) |
| Teeth: untrained encoder | 0.0943 | 0.865 | 0.853 to 0.876 | +0.0067 (+0.0024 to +0.0112) |

## H-JEPA-style against the simulator: items never seen in training

5000 simulated worlds, 1952 plan configurations, 65.1% hold. Labels come from the simulator, so this is agreement with it and nothing more.

| Method | Brier | Accuracy | 95% CI | H-JEPA-style paired Brier gain |
|---|---|---|---|---|
| H-JEPA-style | 0.1198 | 0.841 | 0.828 to 0.854 |  |
| Flat JEPA | 0.1753 | 0.724 | 0.710 to 0.738 | +0.0555 (+0.0458 to +0.0656) |
| Direct MLP | 0.0855 | 0.872 | 0.861 to 0.884 | -0.0342 (-0.0434 to -0.0255) |
| Logistic | 0.1593 | 0.776 | 0.760 to 0.793 | +0.0395 (+0.0291 to +0.0496) |
| Majority | 0.2457 | 0.651 | 0.633 to 0.668 | +0.1259 (+0.1159 to +0.1353) |
| Teeth: shuffled actions | 0.2007 | 0.753 | 0.738 to 0.767 | +0.0810 (+0.0722 to +0.0899) |
| Teeth: untrained encoder | 0.1738 | 0.761 | 0.745 to 0.777 | +0.0540 (+0.0454 to +0.0630) |

## Published and third-party figures, for context only

The MacGyver paper reports results for LLMs generating solutions. That is a different task, so its figures are not directly comparable and are not reproduced here.

Laya's model card reports 0.362 out of the box and 0.766 fine-tuned on its own typed-decisions benchmark. Its fine-tuning gain here is +0.105 on PIQA and is not distinguishable from zero on the MacGyver tasks. The tasks differ.

## Licenses

- `allenai/MacGyver`: Apache 2.0 file at the repository root, with no separate data terms. Part of the text is LLM output. Dataset text is still kept out of git as a precaution.
- PIQA: its homepage states the Academic Free License v3.0. Test labels are not public, so dev and held-out both come from its validation file.
- Laya: Apache 2.0, pinned revision in `proving_ground/fetch_data.py`.
- Needle3: Apache 2.0.
