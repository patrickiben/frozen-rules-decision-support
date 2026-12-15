# Post hoc transport-tolerance diagnosis

All **201** full-arm allocation failures are repetitions of one numerical overdraw. The native Sinkhorn solution satisfies its own stopping tolerance, while the exported allocation exceeds the independent evaluator's stricter tolerance. This is a mismatch between the tolerances used by the component and its downstream audit.

This diagnosis is post hoc. The original failure flags, zero success probabilities assigned to invalid allocations, feedback histories, utilities and negative primary result remain unchanged. No runtime, harness or study data was edited.

## Evidence

- All 201 cases select `improvised_insulation` with the tape-rich inventory. They have one identical solver-input signature and one identical exported-assignment signature.
- Counts by family are null 7, context 20, drift 18 and stress 156: 45 in the primary families and 156 in stress.
- Every case has supply excess `0.0026806338219802495`, demand excess zero, and no malformed, negative or unknown assignment row.
- Reconstructing the complete augmented matrix with the pinned solver reproduces the recorded exported assignments exactly. Its maximum absolute row-mass error is `0.0033260800070621377`; maximum column error is `8.88e-16`.

## Concrete counterexample

`confirmation/full/context_200000.json`, episode index 200, has inventory duct tape 1, cotton shirt 0.5, rope 0.25 and aluminum foil 0.5. The insulation allocation consumes:

| Cotton use | Mass |
|---|---:|
| Insulation requirement | 0.3999999998110173 |
| Wrapping requirement | 0.1026806340109630 |
| Total | 0.5026806338219802 |
| Available capacity | 0.5 |
| Excess | 0.0026806338219802495 |

The excess is about 0.536% of that item's capacity. These are symbolic units, not a measured physical failure.

## Why both results follow from the code

At pinned `macgyver/transport_core.py:29–50`, the real supplies total S = 2.25. Sinkhorn adds a MISSING row with mass D = 1.25, so its stopping threshold is:

```text
0.001 × (S + D) = 0.0035
```

The reconstructed maximum augmented row error, 0.00332608, is below that threshold. The native convergence test therefore passes. This is finite-iteration approximation error, not merely machine-roundoff in summation.

At `manuscript/analysis/full_system_world.py:77–80`, the independent evaluator instead permits:

```text
0.001 × max(1, S) = 0.00225
```

The exported cotton overdraw, 0.00268063, exceeds this bound. Consequently the frozen audit correctly flags the allocation under its declared rule. The matcher exports selected real flows without a final exact capacity projection; dropping small flows does not eliminate this particular excess.

## Interpretation

The evidence supports a numerical-tolerance compatibility defect at the component boundary. It does not show exact capacity conservation, establish physical safety, or justify changing the evaluator after observing the result. Any future change to stopping scale or exported-flow projection needs a separately versioned implementation and new evaluation. This classification does not rescore the experiment.

Reproducible diagnostic: `diagnose_transport_tolerances.py`. Full case references, solver inputs, augmented matrix and checks: `POSTHOC_TRANSPORT_TOLERANCES.json`.
