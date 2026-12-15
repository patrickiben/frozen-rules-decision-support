"""L2 on declared worlds: Active Inference against bounded contrasts and fixed order.

Each world fixes one answer per question. The oracle is the decision with all answers known.
These are enumerated declared cases with declared priors, not user frequencies or real outcomes.
"""
import itertools
import json
from pathlib import Path

import numpy as np

from macgyver.solvers import active_inference as L2
from macgyver.solvers.engine import Engine
from proving_ground import metrics as M

OUT = Path(__file__).resolve().parent / "l2_results.json"
CASES = [
    ("A split radiator hose in a 40C desert", "duct tape, chewing gum, cotton sock, water bottle", "fluid_leak"),
    ("A garden hose is leaking at 25C", "duct tape, zip tie, cotton t-shirt, epoxy putty", "fluid_leak"),
    ("A pipe under the sink is leaking at 20C", "self-fusing silicone tape, hose clamp, rag, knife", "fluid_leak"),
    ("A cold campsite at 4C", "cotton t-shirt, cardboard, aluminum foil, plastic bag", "cold_exposure"),
    ("Freezing night at -5C with wind", "wool blanket, plastic sheeting, emergency blanket, newspaper", "cold_exposure"),
    ("It is cold at 2C and my jacket is thin", "cardboard, trash bag, cotton towel", "cold_exposure"),
    ("A snapped backpack strap", "zip tie, duct tape, shoelace", "broken_strap"),
    ("The handle of my bag snapped", "rubber band, paracord, cotton sock, chewing gum", "broken_strap"),
    ("My harness buckle broke", "wire, rope, duct tape", "broken_strap"),
    ("I dropped my keys behind a heavy cabinet", "chopstick, balloon, string, magnet", "reach_retrieve"),
    ("I need to reach a ball stuck on the roof", "broom, rope, plastic bag", "reach_retrieve"),
]


def strategy_fixed(questions, engine, case, facts):
    return next((q for q in questions if q["id"] not in facts), None)


def strategy_contrast(questions, engine, case, facts):
    """Bounded contrasts: only ask what could change the decision, worst-case, with no priors."""
    _, rows = L2.analyze(engine, case[0], case[1], facts, case[2], remaining=questions)
    rows = [r for r in rows if len(set(r["outcomes"].values())) > 1]
    rows.sort(key=lambda r: (-len(set(r["outcomes"].values())), r["id"]))
    return rows[0]["question"] if rows else None


def strategy_active(questions, engine, case, facts):
    _, rows = L2.analyze(engine, case[0], case[1], facts, case[2], remaining=questions)
    return rows[0]["question"] if rows and rows[0]["score"] >= L2.MIN_VALUE else None


STRATEGIES = {"fixed_order": strategy_fixed, "bounded_contrasts": strategy_contrast, "active_inference": strategy_active}


def decision(engine, case, facts):
    return L2._world(engine, case[0], case[1], facts, case[2])["decision"]


def run():
    engine = Engine(use_local_models=False)
    records = {name: {"asked": [], "agree": []} for name in STRATEGIES}
    worlds, groups = 0, []
    for case_index, case in enumerate(CASES):
        base = L2.read_facts(case[0], {})
        questions = [q for q in L2.QUESTIONS.get(case[2], L2.QUESTIONS[None]) if q["id"] not in base]
        for answers in itertools.product(*[list(q["options"]) for q in questions]):
            world = dict(zip([q["id"] for q in questions], answers))
            oracle = decision(engine, case, {**base, **world})
            worlds += 1
            groups.append(case_index)
            for name, strategy in STRATEGIES.items():
                facts, asked = dict(base), 0
                while True:
                    # Mandatory hazard questions come first in every strategy.
                    mandatory = next((q for q in questions if q.get("mandatory") and q["id"] not in facts), None)
                    if decision(engine, case, facts) == "stop":
                        break
                    question = mandatory or strategy(questions, engine, case, facts)
                    if question is None:
                        break
                    facts[question["id"]] = world[question["id"]]
                    asked += 1
                records[name]["asked"].append(asked)
                records[name]["agree"].append(float(decision(engine, case, facts) == oracle))
    report = {"worlds": worlds, "cases": len(CASES), "note": "Declared cases and priors; not user frequencies or real outcomes."}
    for name, row in records.items():
        report[name] = {"mean_questions": float(np.mean(row["asked"])), "agreement_with_full_information": float(np.mean(row["agree"]))}
    for other in ("fixed_order", "bounded_contrasts"):
        report[f"active_minus_{other}"] = {"questions": M.paired_boot(records["active_inference"]["asked"], records[other]["asked"], groups),
                                           "agreement": M.paired_boot(records["active_inference"]["agree"], records[other]["agree"], groups)}
    OUT.write_text(json.dumps(report, indent=1))
    return report


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
