# Escape-room illustration

A small simulator used as an illustration in the PLOS ONE manuscript (S6 Appendix). It is a software illustration, not evidence about the decision architecture.

- `engine.py`: nine chambers in three facilities. A frozen veto layer checks each proposed plan and its items before fixed scoring rules end a run as an escape, a fatal violation or a timeout.
- `agent.py`: four short hand-written scripts (naive, static, unanchored and anchored). They do not use the decision pipeline, its learners or its solvers.
- `benchmark.py`: runs each script on 100 seeds per facility and writes `benchmark_results.json`. Each seed draws a turn budget of 18, 20 or 22 and, with probability 0.2, moves one key item to a later chamber.
- `tests/test_escape_room.py` (in the repository's tests folder): 16 unit tests.

The outcome rates follow from how the scripts and rules were written; no inference about the architecture is drawn from them.

Run from the repository root: `python escape_room/benchmark.py`
