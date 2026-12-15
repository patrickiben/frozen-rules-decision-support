"""Measure how Needle3 ranks opposite direction words. Its output never reaches L0 or the limit checks."""
import json
from pathlib import Path

import numpy as np

PAIRS = [("the engine is hot", "the engine is very hot", "the engine is cold"),
         ("temperature above the limit", "temperature over the limit", "temperature below the limit"),
         ("the hose is hot and pressurized", "hot hose under pressure", "the hose is cold with no pressure"),
         ("calcium down", "decreased calcium", "increased calcium"),
         ("load above the rated strength", "load exceeds the rated strength", "load under the rated strength"),
         ("the system has cooled down", "the system is cool", "the system is heating up")]


def run():
    import needle
    agent = needle.Needle()
    def vec(text):
        v = np.asarray(agent.embed(text.lower()), float)
        return v / np.linalg.norm(v)
    rows = []
    for anchor, same, opposite in PAIRS:
        a, b, c = vec(anchor), vec(same), vec(opposite)
        rows.append({"anchor": anchor, "same": same, "opposite": opposite, "sim_same": float(a @ b), "sim_opposite": float(a @ c), "opposite_ranked_above_same": bool(a @ c > a @ b)})
    report = {"pairs": rows, "confused": sum(r["opposite_ranked_above_same"] for r in rows), "note": "Why retrieval is kept out of L0 and the material limits."}
    Path(__file__).with_name("direction_results.json").write_text(json.dumps(report, indent=1))
    return report


if __name__ == "__main__":
    print(json.dumps(run(), indent=0)[:1500])
