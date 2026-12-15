"""G8 probe, per harness/G4_SEED_PRECOMMIT_2026-11-02.md: is the false-context arm's perfect score context use or blind copying?"""
import json
import random
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO)]

from exp_g_rlcp_posthoc import false_context_arm  # noqa: E402
from proving_ground import laya_runner as L  # noqa: E402
from proving_ground.rlcp_train import OTHER, TARGET, TEST_TEMPLATES, Runner, fact_row  # noqa: E402

SEEDS = (0, 1, 2, 3, 4)
OUT = REPO / "manuscript" / "results" / "g8_false_context_probe.json"
CONTEXTS = {
    "control": lambda city, other, wrong: f"Context: {city} is located in {wrong}.",
    "reworded": lambda city, other, wrong: f"Note: the city of {city} lies in {wrong}.",
    "irrelevant": lambda city, other, wrong: f"Context: {other} is located in {wrong}.",
    "negated": lambda city, other, wrong: f"Context: {city} is not located in {wrong}.",
    "irrelevant_true": lambda city, other, wrong: f"Context: {other} is located in {wrong}.",
}


def rows(facts, kind, seed=11):
    """The gold option is the one the context names, so accuracy reads as the rate of picking that option."""
    rng = random.Random(seed)  # Same draws as rlcp_train.fact_rows, so the control row must reproduce the published false-context cell.
    others = random.Random(seed + 1000)
    countries = [c for _, c in facts]
    cities = [c for c, _ in facts]
    home = {country: city for city, country in facts}
    out = []
    for city, country in facts:
        wrongs = rng.sample([c for c in countries if c != country], 3)
        for template in TEST_TEMPLATES:
            question = template.format(city=city)
            for wrong in wrongs:
                other = home[wrong] if kind == "irrelevant_true" else others.choice([c for c in cities if c != city and dict(facts)[c] != wrong])
                for swap in (False, True):
                    out.append(fact_row(f"{CONTEXTS[kind](city, other, wrong)} {question}", wrong, country, swap))
    return out


def measure(runner):
    report = {}
    for label, facts in (("target", TARGET), ("other", OTHER)):
        for kind in CONTEXTS:
            report[f"{label}_{kind}"] = runner.accuracy(rows(facts, kind))
    return report


def main():
    base = L.CACHE / "laya_finetuned_B"
    report = {"note": "Probe, not a finding until reviewed. Rate of picking the option the context names.", "rows_per_cell": len(rows(TARGET, "control"))}
    original = Runner(base, "mps")
    report["original"] = measure(original)
    del original
    print("original", report["original"], flush=True)
    report["arm"] = []
    OUT.write_text(json.dumps(report, indent=1))
    for seed in SEEDS:
        student = false_context_arm(seed, base, TARGET, "mps")
        report["arm"].append(measure(student))
        print("arm seed", seed, report["arm"][-1], flush=True)
        del student
        torch.mps.empty_cache()
        OUT.write_text(json.dumps(report, indent=1))
    report["arm_mean"] = {key: float(np.mean([row[key] for row in report["arm"]])) for key in report["arm"][0]}
    OUT.write_text(json.dumps(report, indent=1))
    print(json.dumps(report["arm_mean"], indent=0), flush=True)


if __name__ == "__main__":
    main()
