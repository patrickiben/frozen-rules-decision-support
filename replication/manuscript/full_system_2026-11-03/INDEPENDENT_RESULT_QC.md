# Independent confirmation result QC

Status: **PASS**. Checked 215,040 raw episodes across 896 complete histories and all four families. 8,463,205 field, arithmetic, pairing and provenance checks; 0 mismatches.

The verifier imports no experiment scoring/analysis helper. It independently recomputes conservation and coverage from allocations and latent capabilities, action probabilities, success from potential-outcome draws, feedback flips, question costs, per-history metrics, selected-simple final state, primary seed differences, bootstrap intervals/MCSE and the all-family gate. It also checks the same exogenous worlds across arms and complete unique event/index matrices.

Primary full-minus-simple expected net utility: -0.027029634161; 95% CI [-0.029956424155, -0.024096321082]; MCSE 0.001503008565; R=32. The all-four-family safety/conservation gate is False; practical-superiority decision is False. Official analysis compared: True.

Predevelopment/selection/run source, fixture and checkpoint hashes were independently verified. Development selection and the capped replication rule were independently recomputed. Exact raw-file hashes and all discrepancies are retained in the JSON receipt.

Limits: LP ceilings were checked for dominance/range, not re-solved in every world. Separate immutable submitted feedback payloads are not archived; reported outcomes were reconstructed and the frozen runner checks their agreement with submission. The simple learner was independently replayed to its final state. Runtime comparisons use the per-episode runtime timer, excluding evaluator LP overhead; shadow native bookkeeping remains part of the simple arms as disclosed. These are computational fixture results, not real-world validation.
