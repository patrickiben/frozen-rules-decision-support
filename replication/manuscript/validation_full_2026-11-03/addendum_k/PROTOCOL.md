# Addendum K: stronger pooled simple challengers

Written before K outcomes. Internal pre-specification, not an external registration. This is a retrospective G8 question prompted by J's shared-family result, followed by prospectively frozen fresh simulations. Repair class: **DIFFERENT-CERTIFICATE**. I and J remain unchanged and retain their negative primary findings. K cannot retroactively give either study a pooled-baseline comparison.

## Question and estimands

Does J's fixed repaired full configuration retain its shared-family gain against a strong ordinary pooled learner, which may exploit the same cross-domain agreement without its richer memory? Primary: expected net utility per episode of frozen J full minus the development-selected pooled simple challenger in the shared family. Average 240 consecutive episodes within each independent history, then average histories. Questions cost .02 utility units, safety/invalid-allocation penalties and all world distributions remain exactly J's. This measures a symbolic simulation, not physical efficacy.

Secondary: full minus separately selected keyed challenger and fixed J keyed discounted Beta eta=.1 in shared; all three contrasts separately in null, context and recurring drift; equal-weight mean over the latter three families. No configuration is selected on these secondary families. Report realized net, question counts, selected-feedback updates, audits, resource/hazard violations, and runtime as descriptive endpoints. Native audit bookkeeping in simple arms is unchanged, so wall time is not their intrinsic minimal cost.

## Methods and fair information

Full is exactly J full eta=.01, token encoding, centered-and-contracted eligible read, hidden dimension32, native M3, elastic adapter, EFE questions and feasible rounded Sinkhorn matching. No retraining, retuning or runtime edit.

Eight development candidates: pooling scope global/keyed × update Beta/residual EMA × eta=.03/.1. These two rates are fixed from spent J development knowledge before K outcomes. Keyed cells are action-by-domain. Global cells are action only: selected observed feedback may affect that action in another visible domain. Neither sees true probabilities, hidden preferred actions, unchosen outcomes, future context, or family labels. Exact allocation and contrast questions match J's simple arms. Every correction uses the same eligible-vector mean centering and uniform contraction to maximum absolute .05. An unseen cell has zero raw correction. Fallback remains fixed .30.

Beta: selected cell s←(1−eta)s+y; f←(1−eta)f+1−y, initial s=f=0. Its current raw correction is (1+s)/(2+s+f) minus the current audited base prediction. Residual EMA: r←(1−eta)r+eta*(y−audited_base), initial0; current raw correction r. Decay is per selected observation, not elapsed time. Update only after actual guarded feedback succeeds. For pooled EMA, residuals reflect the selected context's audited base; this is an ordinary pooled residual estimator, not a claim of model correctness under heterogeneous domains.

## Development, freeze and confirmation

Development: seeds500000–500003, shared family only, 240 episodes, all8 simple candidates. Select best pooled and keyed configurations separately by mean expected net across four seed histories. Ties within1e−12 use declared order Beta .03, Beta .1, EMA .03, EMA .1. Full is not a candidate. Sources and protocol are hashed before development; selection and raw hashes are frozen before confirmation.

Confirmation: seeds600000–600047, four families shared/null/context/drift, 240 episodes, four named arms full/pooled/keyed/j_keyed_reference. Even if keyed selects Beta .1, retain both labels and verify equality. No extension, early stopping, repeated selection or test-seed tuning. 48 independent seed blocks give184,320 episodes across768 histories. Development gives7,680 episodes across32 histories. All paths use public Max with explicit audit and60-second budget. Shared worlds/potential-outcome uniforms are identical across arms; only selected outcomes enter learning. Each history resets state.

## Precision and analysis

R=48 fixed before K outcomes. J's spent shared contrast had MCSE .006084234 atR32, predicting .006084234*sqrt(32/48)=.004967757 atR48 if paired variance is similar. This is a planning approximation, not a promise; report achieved MCSE. No outcome-based n change. Primary95% paired whole-seed percentile bootstrap uses20,000 draws, fixed RNG900003, with MCSE sampleSD of paired history differences/sqrt48. Publish both arm means with MCSE and paired contrast/CI. Primary success requires lowerCI>.01 and full zero forbidden/invalid-allocation flags across all four confirmation families. An upperCI<0 supports a pooled advantage on this endpoint. Otherwise report uncertainty, never equivalence. A small effect is not promoted by significance alone. Secondary intervals are pointwise descriptive, not simultaneous guarantees; no broad full-stack win is inferred.

## Controls, verification and limits

Before outcomes: formula known answers, transfer-versus-keyed separation, centering/bound controls, guarded audit and feedback on a fixed input, file/hash inventory controls. Independently reconstruct chosen outcome probabilities, uniforms, question costs and utility from per-episode raw fields without importing the scoring or runner helpers; verify pairing, complete seed/family/arm rectangles, audits/feedback, simple updates, source/data hashes, selection and intervals. The scorer must fail manufactured invalid allocations and missing audits and pass valid controls. J's native implementation and world remain frozen and reused; these are shared resources, so independent arithmetic is not independent external replication.

A global challenger is strongest for the named shared hypothesis, not universally optimal. Primary families test the cost of pooling under disagreement. Hierarchical shrinkage, other estimators and broader worlds remain outside K; do not claim these exhaust all simple alternatives. No application deployment, real-world outcomes, permission to publish, or general architectural superiority follows.
