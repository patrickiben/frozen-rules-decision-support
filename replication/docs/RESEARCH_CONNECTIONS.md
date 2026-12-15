# Research connections and implemented transfers

**Prototype · 1.14.0-dev1.** MacGyver Bot connects decisions, resources, evidence and learning. The new methods below are implemented locally; publication remains disabled. Public research links identify intellectual sources, not a public MacGyver deployment or proof that research findings transfer to physical tasks.

## Questions that change the decision

The public `false-floor` code [computes threshold-crossing EVPI](https://github.com/patrickiben/false-floor/blob/6a10da32714ae06d8c05457c2e3943d34b862fca/code/epistemic_voi.py#L22-L49): integrate regret that perfect information could avoid under a Beta model, then scale by future opportunity. Its [README identifies this as a historical source snapshot](https://github.com/patrickiben/false-floor/blob/6a10da32714ae06d8c05457c2e3943d34b862fca/README.md#L3-L16).

The app adapts the decision-relevance principle through a new deterministic selector, `bounded_decision_contrasts`. It evaluates joint combinations of declared answers, including unknowns, and compares hazard outcomes and attainable plans. Complementary unknowns are considered together. Mandatory hazard checks retain priority. The bounded calculation falls back to fixed-order clarification on overflow or error; hypothetical evaluations do not create feedback observations.

This is not EVPI or EVSI: there are no calibrated answer probabilities or observation model. It can skip a product-application question when a 30-minute deadline already makes a sourced 24-hour bond period unattainable.

The executed finite-grid comparisons are:

| Declared benchmark | Worlds | Adaptive questions | Fixed-order questions |
|---|---:|---:|---:|
| Adhesive application | 72 | 30 | 216 |
| Ordinary parcel | 96 | 102 | 168 |
| Stored cord bundles | 36 | 36 | 36 |

The three task grids total 204 worlds and 168 versus 420 questions, with agreement against independent task-goal/hazard oracles. The unchanged cord screen is intentional. These are equally enumerated declared cases, not user frequencies, physical performance, or a general improvement rate. See the executable tests and [QC report](QC_REPORT.md).

## Exact resource allocation and composed sequences

The material matcher now uses a residual-flow allocation solver that minimizes critical unmet demand, then all unmet demand, then mismatch cost. Shared inventory capacities are conserved; nonexistent capabilities create no assignment edge. The greedy matcher remains a comparison baseline. Exhaustive small integer cases test the allocation objective. Exactness applies to declared capacities and costs, which remain heuristic in the material research model. All original non-fallback physical templates are now unadmitted: matching and gap traces remain inspectable, but those templates cannot produce physical action recommendations, and caller inputs cannot override the admission veto.

The practical task surface uses bounded search over approved operators with prerequisites, consumed resources, retained tools, intermediate outputs, duration, mutually exclusive alternatives and goal priorities. A completed search is exact for this finite model. A truncated search reports a feasible incumbent and conservative value-gap bound. Permutation-oracle cases check sequences and resource conservation. The three integrated tasks are ordinary parcel packing, disconnected storage-cord organization, and application of a named adhesive fastener.

The research connection is the [budgeted lookahead and comparator discipline](https://github.com/patrickiben/directed-asymmetry-contagion/blob/92829c5625e5f20e34322aa7fb56b29961f3b6a6/pilot_cross_tier/lsa_capstone.py#L83-L129) in `directed-asymmetry-contagion`. That source uses cross-entropy search in a deliberately rescaled contagion simulator. MacGyver uses new explicit flow and operator-search implementations; it does not import that simulator as repair physics or claim a learned world model.

## Typed source claims and applicability

`tool-grounded-agent` provides [typed results and a call ledger](https://github.com/patrickiben/tool-grounded-agent/blob/2ed2a793558f3e535b93951fd37e1d3e21c40e2c/toolagent/tools.py#L22-L55) and [sourced template slots](https://github.com/patrickiben/tool-grounded-agent/blob/2ed2a793558f3e535b93951fd37e1d3e21c40e2c/toolagent/render.py#L24-L42). Its [known-gap tests](https://github.com/patrickiben/tool-grounded-agent/blob/2ed2a793558f3e535b93951fd37e1d3e21c40e2c/tests/test_known_gaps.py#L26-L56) show that matching numbers alone misses wrong units, attribution and incorrect source facts.

The app's ledger compares subject, property, value, unit and applicability conditions against a separately recorded source fact. It checks provenance dates, expiry and conflicting applicable claims. Forty primary sources support 427 documented claims: U.S. government guidance from EPA, FDA, CDC, Ready.gov, the National Weather Service, CPSC, NHTSA, OSHA and the U.S. Fire Administration, the named VELCRO product families, FedEx packing guidance, and DOE building-physics statements. Every claim a workflow uses keeps the source's exact words, checked against the live page by `scripts/check_source_quotes.py`. Task operators enforce applicable source conditions. The named adhesive's 24-hour period is recorded in hours and converted explicitly to minutes.

Source binding is not a truth oracle or material qualification. Quantities, dimensions, condition and most durations are user reports or declared planning assumptions. Generic thermal, pressure and load values remain labeled assumptions; named-product evidence does not qualify another item. [Source records](../knowledge/evidence_sources.json) include URLs, locators, dates and scope; [claim records](../knowledge/evidence_claims.json) contain the exact bindings. Retrieval of additional documents is still future work, and `grounded-rag`'s [lexical checks do not prove entailment](https://github.com/patrickiben/grounded-rag/blob/ce731233f78036ffd3d1b917220fbe5194cc49d0/groundedrag/grounding.py#L55-L65).

## Dependency checks and ranking sensitivity

`autonomic-telemetry` supplies useful precedents for [source validity](https://github.com/patrickiben/autonomic-telemetry/blob/8a2f1c982e3029a37313711e934396e9350f1684/multivariate-engine.js#L30-L45) and [holding results when fixed-profile evidence is missing](https://github.com/patrickiben/autonomic-telemetry/blob/8a2f1c982e3029a37313711e934396e9350f1684/multivariate-engine.js#L234-L266). MacGyver now captures input/source dependencies and can detect a changed fact, source, claim or declared expiry. The UI requires resubmission after edits; it is not a background sensor monitor. Physiological thresholds and the source's five-second freshness window are not transferred.

The earlier read-only diagnostic remains in the decision engine: 14 ranking scenarios comprising baseline, equal weights, four renormalized omissions and eight relative ±20% changes. It exposes ties and insufficient comparisons without changing the selected plan. The default material research surface has no admitted original physical alternatives, so its fallback-only diagnostic is explicitly insufficient for ranking stability. The CRT demo has [live weighting of precomputed metrics](https://github.com/patrickiben/crt-design-demo/blob/04ee03b3bd56bc6ee473c086945af58520504f73/index.html#L415-L428); its [leave-one-metric-out display is precomputed](https://github.com/patrickiben/crt-design-demo/blob/04ee03b3bd56bc6ee473c086945af58520504f73/index.html#L431-L440). MacGyver's current-candidate calculation is a new implementation, not that static chart relabeled as live analysis.

## Stage 1 architectures

Consilience, metamorphic tests and teeth checks follow `consilience-engine`. L2's value term follows False Floor's EVPI idea, with declared priors. The RLCP-style audit reuses only the idea of name-blind and swapped tests; the paper's neural unlearning is not claimed. The L3 planner follows the objective graph in the design chat, not Google's neural HOPE. The H-JEPA-style model follows the stacked levels and SIGReg of [kevinghst/H-JEPA](https://github.com/kevinghst/H-JEPA) (MIT), in my own compact code on low-dimensional simulated state, not their visual control setup. Results and non-admissions are on the [scoreboard](SCOREBOARD.md).

## What remains unimplemented

Real-world outcome probabilities, independently qualified generic material data, trained HOPE memory, a world model tested on real outcomes and context-specific neural adaptation remain future work. Existing bounded global-per-plan learning does not establish universal forgetting protection.

The standard of evidence follows practical examples from `consilience-engine`: [metamorphic relations](https://github.com/patrickiben/consilience-engine/blob/3c3079f844269178282eaf30b21e4114cf136c76/tests/test_metamorphic.py) and [deliberately broken scorers](https://github.com/patrickiben/consilience-engine/blob/3c3079f844269178282eaf30b21e4114cf136c76/scripts/teeth_check.py). Each extension needs meaningful counterexamples, an independent comparator where possible, and measured scope. Agreement among sources does not prove independence or truth. See [adapter admission](ADAPTER_ADMISSION.md).
