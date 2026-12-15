# Follow-up reproduction result

PASS. Seed 400000 was repeated from a fresh copy of 170 manifest-pinned files, using a fresh interpreter for each history and separate old/new runtime process groups. All eight arms across six families completed 240 episodes each: 48 histories and 11,520 episodes. Every subprocess exited successfully.

All scientific trace fields matched exactly after the five exclusions declared before execution. The comparison included 1,698,216 numerical fields, choices, rankings, allocations, questions, resolved inputs, feedback statuses/counts, regression reports, Max budget/fallback verdicts, before/after snapshot hashes, and recorded final memory weights/settings, M3 buffers, elastic state, adaptive scalars and simple-comparator state. Event-to-audit identity links and UUID uniqueness also passed.

Only episode event IDs, audit event IDs, audit timestamps, episode elapsed time and Max elapsed time were excluded. Arbitrary input timestamps, learned values, source hashes and Max verdicts were not excluded. All copied sources and the original confirmation metadata/raw hashes were checked before and after execution. No mismatch was discarded.

This verifies one confirmation seed's deterministic reproduction. It is not a new independent confirmation sample, cross-platform numerical guarantee, reproduction of unrecorded raw CMS buffers/processed-event UUID sets, or proof that the entire current working repository equals the frozen study runtime. The scoped working-code port comparison is recorded separately in `WORKING_PORT_PARITY.json`.

Artifacts: `reproduction/COMPARISON.json`, `reproduction/run_manifest.json`, `reproduction/processes.json`, the 48 repeated traces and per-process logs, and `REPRODUCTION_RUN.log`. Completed 2026-11-04 03:53:36 UTC.
