# Prepared independent repeat

The runner is prepared but has not been run. It requires a complete 896-history confirmation summary and an explicit `--run` invocation.

Command, after the coordinating run is complete:

```sh
/Users/patrickiben/.cache/macgyver-bot/venv/bin/python manuscript/full_system_2026-11-03/reproduce_seed.py --run
```

The runner:

1. Verifies the complete confirmation rectangle, selection freeze, analysis/protocol files, original fixture and checkpoint hashes.
2. Creates a fresh temporary `git archive` of commit `d9362b7` for `macgyver`, `config` and `knowledge`, then checks every byte against the frozen runtime manifest.
3. Reuses the original fixture unchanged. It runs seed `200000` for all seven arms and four families: 28 histories, 240 episodes each.
4. Starts each history in a new Python interpreter, with at most eight child processes running concurrently. Each child imports and invokes the unchanged `exp_i_system.worker`.
5. Saves repeated traces, process logs and source provenance under `reproduction/`, refusing to overwrite an existing reproduction.
6. Compares all recorded content exactly after removing **only** `event_id` and `elapsed_seconds`. Numerical fields, actions/allocations, questions, feedback counts, recorded final snapshots and before/after snapshot hashes also receive explicit checks.
7. Rechecks frozen inputs after execution and writes `reproduction/COMPARISON.json`; any mismatch remains visible and causes failure.

The frozen worker records a reduced final snapshot, including adaptive scalars, elastic biases and state/audit counts. It does not serialize raw memory weights or full M3/CMS buffers. The repeat can establish equality of the entire **recorded** trace and snapshot, but cannot retrospectively establish equality of those unrecorded internal tensors.

The comparator's synthetic self-test passed: it ignores only the two permitted fields and detects both a tiny numerical difference and a changed action. No repeated experiment was launched during preparation.
