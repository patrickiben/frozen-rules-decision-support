"""Load the labeled tasks and freeze seeded splits by problem group, before any scoring.

Near-duplicate MacGyver problems share a group, so a problem and its reworded twin
cannot sit on both sides of a split. Only IDs are written to the repository.
"""
import json
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = Path.home() / ".cache" / "macgyver-bot"
SPLITS = ROOT / "splits.json"
SEED = 20261101
NEAR_DUPLICATE_COSINE = 0.5
# Graded gains for NDCG, from the MacGyver annotation gradient. Workable means a judge marked it correct.
GAIN = {"correct_efficient": 3, "correct_unsolvable": 3, "correct_inefficient": 2,
        "wrong_partial_correct": 1, "wrong_entire_wrong_solution": 0, "wrong_fail_solvability_status": 0}
PAIR_WORKABLE = {"efficient": 1, "inefficient": 1, "correct_right_reason": 1,
                 "infeasible": 0, "wrong_solution": 0, "correct_wrong_reason": 0}


def macgyver_tables():
    import pandas as pd
    base = CACHE / "data" / "macgyver" / "data"
    pairs = pd.read_excel(base / "MacGyver" / "problem_solution_pair.xlsx")
    pairs["ID"] = pairs["ID"].astype(str)
    extra = pd.read_excel(base / "MacGyver" / "additional_human_solutions.xlsx")
    extra["ID"] = extra["ID"].astype(str)
    bench = json.loads((base / "Benchmark_results" / "benchmark_results.json").read_text())
    return pairs, extra, bench


def _problem_groups(ids, texts):
    from scipy.sparse.csgraph import connected_components
    from sklearn.feature_extraction.text import TfidfVectorizer
    matrix = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit_transform(texts)
    similarity = matrix @ matrix.T
    similarity.data = (similarity.data > NEAR_DUPLICATE_COSINE).astype(float)
    similarity.eliminate_zeros()
    _, labels = connected_components(similarity, directed=False)
    return {pid: int(label) for pid, label in zip(ids, labels)}


def _bucket(key, salt=""):
    return int(hashlib.sha256(f"{SEED}:{salt}:{key}".encode()).hexdigest(), 16) / 2 ** 256


def build_splits():
    pairs, _, bench = macgyver_tables()
    pair_ids = pairs["ID"].tolist()
    groups = _problem_groups(pair_ids, pairs["Problem"].astype(str).tolist())
    members = {}
    for pid in pair_ids:
        members.setdefault(groups[pid], []).append(pid)
    solvable = dict(zip(pairs["ID"], pairs["Solvable?"]))
    assignment = {}
    # Stratify groups by carrying benchmark annotations, then by whether any member is unsolvable.
    strata = {}
    for gid, ids in members.items():
        key = (any(i in bench for i in ids), any(solvable[i] == "No" for i in ids))
        strata.setdefault(key, []).append(gid)
    for key, gids in sorted(strata.items()):
        ordered = sorted(gids, key=lambda g: _bucket(g, min(members[g])))
        for rank, gid in enumerate(ordered):
            fraction = rank / max(len(ordered), 1)
            split = "train" if fraction < 0.6 else "dev" if fraction < 0.8 else "heldout"
            for pid in members[gid]:
                assignment[pid] = split
    valid_lines = (CACHE / "data" / "piqa" / "valid.jsonl").read_text().splitlines()
    piqa = {"train": "all lines of train.jsonl", "dev": [], "heldout": []}
    for index in range(len(valid_lines)):
        (piqa["dev"] if _bucket(index, "piqa") < 0.5 else piqa["heldout"]).append(index)
    out = {"seed": SEED, "near_duplicate_cosine": NEAR_DUPLICATE_COSINE,
           "macgyver": {split: sorted(i for i, s in assignment.items() if s == split) for split in ("train", "dev", "heldout")},
           "macgyver_groups": {pid: groups[pid] for pid in pair_ids},
           "piqa": piqa,
           "piqa_note": "Test labels are withheld upstream, so dev and held-out both come from valid.jsonl."}
    SPLITS.write_text(json.dumps(out, indent=0, sort_keys=True))
    return out


def load_splits():
    return json.loads(SPLITS.read_text())


def solvability_rows(split_name, splits=None):
    """One row per problem, with the benchmark's solvable flag."""
    splits = splits or load_splits()
    pairs, _, _ = macgyver_tables()
    wanted = set(splits["macgyver"][split_name])
    return [{"id": row.ID, "group": splits["macgyver_groups"][row.ID], "problem": str(row.Problem),
             "label": int(row._3 == "Yes")}
            for row in pairs.itertuples() if row.ID in wanted]


def grading_rows(split_name, splits=None, *, source="all"):
    """(problem, solution, workable, gain). `bench` rows carry graded gains; `pair` rows only workable."""
    splits = splits or load_splits()
    pairs, _, bench = macgyver_tables()
    wanted = set(splits["macgyver"][split_name])
    text = dict(zip(pairs["ID"], pairs["Problem"].astype(str)))
    rows = []
    if source in ("all", "bench"):
        for pid, entries in bench.items():
            if pid not in wanted:
                continue
            for index, entry in enumerate(entries):
                note = entry.get("annotation")
                if note not in GAIN or not str(entry.get("solution") or "").strip():
                    continue
                rows.append({"id": f"b{pid}:{index}", "problem_id": pid, "group": splits["macgyver_groups"][pid],
                             "problem": text[pid], "solution": str(entry["solution"]), "workable": int(GAIN[note] >= 2),
                             "gain": GAIN[note], "origin": entry.get("model") or "unknown", "source": "bench"})
    if source in ("all", "pair"):
        for row in pairs.itertuples():
            if row.ID not in wanted or row.Label not in PAIR_WORKABLE or not str(row.Solution).strip():
                continue
            rows.append({"id": f"p{row.ID}", "problem_id": row.ID, "group": splits["macgyver_groups"][row.ID],
                         "problem": str(row.Problem), "solution": str(row.Solution), "workable": PAIR_WORKABLE[row.Label],
                         "gain": None, "origin": "pair_file", "source": "pair"})
    return rows


def piqa_rows(split_name, splits=None, limit=None):
    splits = splits or load_splits()
    base = CACHE / "data" / "piqa"
    if split_name == "train":
        lines = (base / "train.jsonl").read_text().splitlines()
        labels = (base / "train-labels.lst").read_text().split()
        indexes = range(len(lines))
    else:
        lines = (base / "valid.jsonl").read_text().splitlines()
        labels = (base / "valid-labels.lst").read_text().split()
        indexes = splits["piqa"][split_name]
    rows = []
    for index in indexes:
        record = json.loads(lines[index])
        rows.append({"id": f"{split_name}{index}", "group": index, "goal": record["goal"], "sol1": record["sol1"],
                     "sol2": record["sol2"], "label": int(labels[index])})
    if limit:
        rows = sorted(rows, key=lambda r: _bucket(r["id"], "piqa-sub"))[:limit]
    return rows


def grading_text(problem, solution):
    return f"Problem: {problem}\nProposed solution: {solution}".replace("<br>", " ")


if __name__ == "__main__":
    built = build_splits()
    sizes = {k: len(v) for k, v in built["macgyver"].items()}
    print("macgyver problems", sizes, "groups", len(set(built["macgyver_groups"].values())))
    print("piqa", {k: len(built["piqa"][k]) for k in ("dev", "heldout")})
    for split in ("train", "dev", "heldout"):
        s = solvability_rows(split, built)
        g = grading_rows(split, built)
        b = [r for r in g if r["source"] == "bench"]
        print(split, "solvable", len(s), round(sum(r["label"] for r in s) / len(s), 3), "graded", len(g), round(sum(r["workable"] for r in g) / len(g), 3),
              "bench", len(b), "bench problems", len({r["problem_id"] for r in b}))
