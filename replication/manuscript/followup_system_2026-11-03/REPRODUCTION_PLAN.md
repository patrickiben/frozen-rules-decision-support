# Frozen follow-up reproduction

Prepared during confirmation, before inspecting its results. Run only after the full confirmation summary and raw-file rectangle are complete:

```sh
/Users/patrickiben/.cache/macgyver-bot/venv/bin/python manuscript/followup_system_2026-11-03/reproduce_followup.py --run
```

The runner repeats seed 400000 for all eight frozen arms and all six families, 240 episodes each: 48 histories and 11,520 episodes. This is a deterministic reproduction of one spent confirmation seed, not an additional confirmation sample.

It copies 170 manifest-pinned source/fixture files into a fresh temporary layout: J's frozen worker and runtime, I's pinned runtime, the unchanged fixture, and every required analysis library. The worker and runtime bytes are verified before and after execution. Relative imports resolve inside the copied layout; no production method or outcome generator is monkeypatched. Each history uses a new Python interpreter. Old and new runtime groups run separately, with at most eight concurrent interpreters.

The entire scientific trace must match exactly, including numbers, choices, rankings, allocation, questions, feedback statuses and counts, regression results, recorded state hash chains, and final serialized memory/M3/elastic/simple state. Raw CMS event buffers and processed-event UUID sets were not serialized and are outside this equality claim.

Only these paths are excluded from exact equality:

- `episodes[*].event_id`
- `episodes[*].recommendation_audit.event_id`
- `episodes[*].recommendation_audit.timestamp`
- `episodes[*].elapsed_seconds`
- `episodes[*].max_path.elapsed_seconds`

Event-to-audit UUID linkage and within-history UUID uniqueness are still checked independently. Max fallback reason and `within_budget` remain compared. Temporary source locations occur only in reproduction metadata; no wildcard path normalization is applied to scientific traces.

Positive and negative controls verify that timing and event identities may differ, while changes to a numerical score, chosen action, learned weight, input timestamp, state hash, or Max budget verdict fail comparison. The runner refuses to overwrite existing reproduction output and retains failed worker logs or comparison differences.

Preparation controls passed. The 170 frozen input files matched the selection manifest. Confirmation was incomplete at preparation; no reproduction worker was launched at that point.
