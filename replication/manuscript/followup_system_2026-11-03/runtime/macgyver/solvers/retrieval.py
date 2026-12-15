"""Similar solved cases through Needle3 embeddings and an HNSW index. Local only; one vote at most.

Never feeds hazard checks or material limits: embedding similarity can confuse hot with
cold and above with below. Text is lower-cased on both sides. The index holds dataset
text only under ~/.cache and is never committed or put in the browser build.
"""
import json
from pathlib import Path

CACHE = Path.home() / ".cache" / "macgyver-bot"
INDEX_DIR = CACHE / "retrieval"
NAME = "Needle3 case retrieval"
KEY = "retrieval"
K = 15
MIN_SIMILARITY = 0.2


def available():
    if not (INDEX_DIR / "cases.bin").exists():
        return False
    try:
        import hnswlib  # noqa: F401
        import needle  # noqa: F401
    except ImportError:
        return False
    return True


def case_text(problem, solution=""):
    return f"{problem} {solution}".replace("<br>", " ").lower()


class Retriever:
    def __init__(self, directory=INDEX_DIR):
        import hnswlib
        import needle
        import numpy as np
        self.np = np
        self.agent = needle.Needle()
        self.meta = json.loads((Path(directory) / "cases.json").read_text())
        self.index = hnswlib.Index(space="ip", dim=self.meta["dim"])
        self.index.load_index(str(Path(directory) / "cases.bin"))
        self.index.set_ef(64)

    def embed(self, text):
        vector = self.np.asarray(self.agent.embed(text), dtype=float)
        return vector / (self.np.linalg.norm(vector) or 1.0)

    def search(self, text, k=K):
        labels, distances = self.index.knn_query(self.embed(text), k=k)
        return [(int(i), 1.0 - float(d)) for i, d in zip(labels[0], distances[0])]

    def vote(self, problem, solution, exclude_group=None):
        hits = self.search(case_text(problem, solution), K)
        pairs = [(self.meta["workable"][i], s) for i, s in hits if s >= MIN_SIMILARITY and self.meta["group"][i] != exclude_group]
        if not pairs:
            return {"solver": KEY, "abstain": True, "p": None, "reason": "No similar solved case."}
        total = sum(max(s, 0.0) for _, s in pairs) or 1.0
        p = sum(w * max(s, 0.0) for w, s in pairs) / total
        return {"solver": KEY, "abstain": False, "p": float(min(0.99, max(0.01, p))),
                "reason": f"{sum(w for w, _ in pairs)} of the {len(pairs)} nearest cases were rated workable. Nearest by embedding only, and often unrelated.", "top_similarity": pairs[0][1]}

    def similar_problem_cases(self, problem, k=K):
        """Workable solutions to similar problems, shown as cases and never as plans. The text stays in the private cache."""
        path = INDEX_DIR / "cases_text.json"
        texts = json.loads(path.read_text()) if path.exists() else {}
        hits = self.search(case_text(problem), k)
        out = []
        for i, similarity in hits:
            record = texts.get(self.meta["ids"][i])
            if self.meta["workable"][i] and isinstance(record, dict):
                out.append({"case_id": self.meta["ids"][i], "similarity": similarity, "problem": record["problem"], "solution": record["solution"]})
        return out
