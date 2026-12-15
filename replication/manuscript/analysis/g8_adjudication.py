"""Hand adjudication of every mutant that neither the invariant suite nor the registry caught, by the orchestrator, 2026-11-02. Not independent:
the same session wrote the checks' audit. Classes: equivalent (no reachable input changes a result), dead (code the running system never calls on the
shipped pack), non-behavioral (only a counter or a file's formatting changes), real (a fault the checks cannot see). Writes results/g8_mutants_adjudicated.json."""
import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[1] / "results"
VERDICTS = {
    ("macgyver/transport_core.py", 49, "arithmetic"): ("equivalent", "Changes only the stopping test, so the solver runs to its cap; the plan agrees within tolerance"),
    ("macgyver/transport_core.py", 35, "constant"): ("equivalent", "Initial dual potentials or an unused list slot; the first update overwrites them"),
    ("macgyver/transport_core.py", 31, "constant"): ("real", "Changes the cost from the MISSING row to the slack column, so reported gaps can move"),
    ("macgyver/transport_core.py", 88, "arithmetic"): ("real", "Reverses the gradient of the learnable transport costs"),
    ("macgyver/meta.py", 623, "compare"): ("real", "With a context present, the memory's and adapters' outputs never reach the ranking: a module that runs and changes nothing, the class of defect the paper reports"),
    ("macgyver/meta.py", 544, "constant"): ("real", "Doubles the substitution direction; the bound still clips it"),
    ("macgyver/meta.py", 351, "constant"): ("equivalent", "Widens an inner clamp that no reachable update direction meets, by Proposition 1"),
    ("macgyver/momentum.py", 59, "arithmetic"): ("real", "Flips the sign of the long buffer's weight, so the steady-state gain of the update rule goes from 1 to 0"),
    ("macgyver/elastic.py", 62, "constant"): ("non-behavioral", "A history counter starts at 1"),
    ("macgyver/elastic.py", 124, "constant"): ("non-behavioral", "The frozen counter counts by 2"),
    ("macgyver/elastic.py", 197, "arithmetic"): ("real", "Merged adapter value is wrong"),
    ("macgyver/elastic.py", 149, "constant"): ("real", "Successes are counted as failure-mode repeats"),
    ("macgyver/elastic.py", 142, "constant"): ("real", "Attempts count double, so caution can fall on half the evidence the rule asks for"),
    ("macgyver/elastic.py", 93, "constant"): ("real", "A cell statistic starts at 1, so capacity opens on wrong counts"),
    ("macgyver/elastic.py", 181, "constant"): ("real", "A new adapter starts with a count of 1, so merging comes early"),
    ("macgyver/hope_lite.py", 124, "boolean"): ("real", "State validation accepts non-finite or out-of-range weights unless all three faults co-occur"),
    ("macgyver/hope_lite.py", 93, "arithmetic"): ("real", "Hidden-bias update has the wrong sign; small effect, since the hidden layer is inert at the tuned settings"),
    ("macgyver/hope_lite.py", 43, "compare"): ("equivalent", "Rejects an input dimension of 1, which no configuration uses"),
    ("macgyver/safety.py", 31, "compare"): ("dead", "Operator 'ne', which no shipped rule uses"),
    ("macgyver/safety.py", 35, "compare"): ("dead", "Operator 'not_in', which no shipped rule uses"),
    ("macgyver/safety.py", 37, "compare"): ("dead", "Operator 'is_null', which no shipped rule uses"),
    ("macgyver/safety.py", 39, "compare"): ("dead", "Operator 'is_not_null', which no shipped rule uses"),
    ("macgyver/safety.py", 43, "boolean"): ("equivalent", "Guard for non-list inputs; the shipped 'intersects' rule always passes lists"),
    ("macgyver/safety.py", 41, "compare"): ("real", "Inverts 'contains', the free-text route to the weapon stop"),
    ("macgyver/safety.py", 57, "constant"): ("equivalent", "Default priority in the sort key; every shipped rule sets its own priority"),
    ("macgyver/reflex.py", 56, "negate-if"): ("real", "Reflex's missing-field logic, which decides provisional against escalate"),
    ("macgyver/reflex.py", 56, "boolean"): ("real", "Same logic"),
    ("macgyver/reflex.py", 56, "compare"): ("real", "Same logic"),
    ("macgyver/reflex.py", 35, "boolean"): ("real", "Reflex never finds its pattern, so every input escalates"),
    ("macgyver/anchor.py", 18, "arithmetic"): ("dead", "Default anchor path; the pipeline passes a path"),
    ("macgyver/anchor.py", 103, "compare"): ("dead", "is_hard_block() has no caller; the pipeline reads hard_blocks directly"),
    ("macgyver/persistence.py", 59, "constant"): ("non-behavioral", "JSON indentation of the saved state"),
}


def main():
    registry = json.loads((RESULTS / "g8_mutants_registry.json").read_text())
    registry_caught = {(r["file"], r["site"]) for r in registry["rows"] if r["registry_failed"]}
    out = {}
    for name in ("g8_mutants_heldout.json", "g8_mutants_safety_core.json"):
        record = json.loads((RESULTS / name).read_text())
        rows = []
        for row in record["rows"]:
            if row["outcome"] == "caught" or (row["file"], row["site"]) in registry_caught:
                continue
            key = (row["file"], row["line"], row["kind"])
            verdict, reason = VERDICTS.get(key, ("real" if "constraints" in row["file"] else "unadjudicated", "Material-limit thresholds or conditions; no check reads them" if "constraints" in row["file"] else ""))
            rows.append({**{k: row[k] for k in ("file", "line", "kind", "before", "after")}, "verdict": verdict, "reason": reason})
        counts = {}
        for row in rows:
            counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
        total = len(record["rows"])
        suite = sum(r["outcome"] == "caught" for r in record["rows"])
        either = total - len(rows)
        excluded = sum(counts.get(k, 0) for k in ("equivalent", "dead", "non-behavioral"))
        out[name] = {"total": total, "caught_by_suite": suite, "caught_by_suite_or_registry": either, "uncaught": len(rows), "uncaught_by_verdict": counts, "caught_of_behavioral": [either, total - excluded], "rows": rows}
        print(name, {k: v for k, v in out[name].items() if k != "rows"})
    (RESULTS / "g8_mutants_adjudicated.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
