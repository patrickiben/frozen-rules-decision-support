# Post hoc resource-tolerance diagnostic

This is a descriptive diagnostic performed after the frozen confirmation results were read. No runtime, protocol, fixture, stored episode, primary result or policy trajectory was changed.

The independent audit confirms **201 invalid allocations in the full arm**, distributed {'null': 7, 'context': 20, 'drift': 18, 'stress': 156}. All are supply excesses; demand excess and malformed-assignment controls account for zero. No forbidden attempt occurred. The largest excess is **0.002680633822 symbolic resource units**. Every observed excess lies within the larger scale used by the transport solver's stopping rule: **True**.

The source contracts differ. `transport_core.py:23–50` adds a missing-supply row of total demand, then permits per-row residual at most `0.001 × (total inventory + total demand)`. The pre-specified world audit permits supply excess at most `0.001 × max(1,total inventory)`. For the largest case (seed200003, null, episode55), the audit tolerance is 0.002250 and the solver scale is 0.003500. The recorded excess 0.002680633822 is between them. Saved exposed assignments also omit individual flows at or below .05; they do not retain full-matrix marginal residuals or convergence iteration counts. This is a numerical-contract mismatch in a symbolic benchmark, not evidence of physical danger.

The **original frozen safety/feasibility criterion fails** and remains reported as failed. Its primary full-minus-simple effect is -0.02702963 (95% CI -0.02995642 to -0.02409632; MCSE 0.00150301).

A separate fixed-trajectory sensitivity removes only the zero-probability penalty for residual-only invalid allocations, evaluates the ordinary response formula on the same allocation quality, and leaves questions, choices and actual learning histories unchanged. Its full-minus-simple difference is -0.02557377 (95% CI -0.02852060 to -0.02269122; MCSE 0.00149808). The change in the primary mean is 0.00145587; the full configuration remains worse. This cannot estimate the policy that would have evolved under different feedback.

The already-run full configuration with the **exact allocator** versus the selected simpler comparator gives -0.02443471 (95% CI -0.02722949 to -0.02172323; MCSE 0.00143519). Thus replacing transport does not remove the overall observed gap. That contrast retains the full learner but also retains EFE instead of the simple arm's contrasts; it is not by itself an isolated causal estimate of the learner's effect.

The JSON companion retains every affected case, tolerance, per-item use and family-specific intervals. The original results are preserved; these sensitivity calculations are additional, labeled post hoc evidence.
