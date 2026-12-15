"""L4: an RLCP-style logic audit through name-blind and counterfactual item swaps.

A hashed bag-of-words reader scores the plan as written, with item names blanked, and
with listed items swapped. A plan whose score rests on the names, not what the items
do, is flagged as a trope. "Style" is literal: this is not the RLCP paper's neural unlearning.
"""
import math
import zlib

from macgyver.solvers import text as T
from macgyver.solvers.logistic import score as linear

NAME = "L4 RLCP-style audit"
KEY = "rlcp"
DIMENSION = 8192


def hashed(words):
    counts = {}
    grams = words + [f"{a}_{b}" for a, b in zip(words, words[1:])]
    for gram in grams:
        index = zlib.crc32(gram.encode()) % DIMENSION
        counts[index] = counts.get(index, 0) + 1
    vector = {k: 1 + math.log(v) for k, v in counts.items()}
    norm = math.sqrt(sum(v * v for v in vector.values())) or 1.0
    return {k: v / norm for k, v in vector.items()}


def reader_logit(reader, words):
    weights = reader["weights"]
    return reader["intercept"] + sum(weights.get(str(k), 0.0) * v for k, v in hashed(words).items())


def _replace(words, tools, mapper):
    heads = {T.head_noun(t): i for i, t in enumerate(tools) if T.head_noun(t)}
    out = []
    for word in words:
        key = word if word in heads else word[:-1] if word.endswith("s") and word[:-1] in heads else None
        out.append(mapper(heads[key]) if key else word)
    return out


def features(problem, solution, reader, parsed=None):
    parsed = parsed or T.parse_problem(problem)
    tools = parsed["tools"]
    base = T.words(problem) + ["sep"] + T.words(solution)
    plain = reader_logit(reader, base)
    if len(tools) >= 2:
        heads = [T.head_noun(t) for t in tools]
        blind = reader_logit(reader, _replace(base, tools, lambda i: "item"))
        # The problem keeps its list; only the plan's use of the items swaps.
        plan_words = T.words(solution)
        swapped = reader_logit(reader, T.words(problem) + ["sep"] + _replace(plan_words, tools, lambda i: heads[(i + 1) % len(heads)]))
    else:
        blind = swapped = plain
    return {"plain": plain, "blind": blind, "swapped": swapped, "name_dependence": abs(plain - blind),
            "swap_drop": plain - swapped}


def vote(problem, solution, params, reader, parsed=None):
    f = features(problem, solution, reader, parsed)
    trope = f["plain"] > 0 and f["blind"] < 0
    drop = f["plain"] - f["blind"]
    reason = ("Score holds with item names blanked and swapped." if abs(drop) < 0.5 and abs(f["swap_drop"]) < 0.5 else
              "Score moves when item names are blanked or swapped.") + (" Flag: rests on the names." if trope else "")
    return {"solver": KEY, "abstain": False, "p": linear(params, f), "reason": reason, "trope": trope, "features": f}
