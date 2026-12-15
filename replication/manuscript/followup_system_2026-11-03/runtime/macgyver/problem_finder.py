"""Word-matching from a plain-language problem to stop cards and reviewed workflows.

Stop cards are checked first and always shown first. This is deterministic keyword
routing, not language understanding: it can miss a problem or match the wrong one,
and a card or match is not a judgment about the user's actual situation.
"""
import json
import re
import unicodedata
from pathlib import Path

from macgyver.intake import detect_hazard_tags

KNOWLEDGE_ROOT = Path(__file__).resolve().parents[1] / "knowledge"
MIN_SCORE = 3
MAX_MATCHES = 3
TYPO_MIN_LENGTH = 6
# Key terms to repair, and real words one edit away that must stay as typed.
TYPO_TARGETS = ("freezer", "refrigerator", "ceiling", "monoxide", "detector", "furnace", "thermostat", "blackout", "electricity",
                "generator", "propane", "gasoline", "hypothermia", "frostbite", "unconscious", "seizure", "breathing", "overdose",
                "mildew", "faucet", "plumbing", "basement")
REAL_WORDS = ("freeze", "coiling", "veiling", "casement", "easement", "abasement", "overdone", "plumping", "milder", "milden",
              "facet", "profane", "defector", "venerator")


def normalize(text):
    plain = unicodedata.normalize("NFKC", text).lower().replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", " ", plain).strip()


def _phrase(phrase):
    """Whole words with an optional plural; a trailing * also matches word endings."""
    parts = []
    for word in phrase.split():
        if word.endswith("*"):
            parts.append(re.escape(word[:-1]) + r"[a-z]*")
        else:
            parts.append(re.escape(word) + ("(?:s|es)?" if len(word) > 2 and not word.endswith("s") else ""))
    return re.compile(r"\b" + r" ".join(parts) + r"\b")


def _compile_signal(signal):
    if "pattern" in signal:
        return {"groups": [[re.compile(signal["pattern"])]], "weight": signal.get("weight", 1)}
    if "all" in signal:
        return {"groups": [[_phrase(p) for p in group] for group in signal["all"]], "weight": signal.get("weight", 1)}
    return {"groups": [[_phrase(p) for p in signal["any"]]], "weight": signal.get("weight", 1)}


def _compile_route(route):
    return {"signals": [_compile_signal(s) for s in route["signals"]], "unless": [_phrase(p) for p in route.get("unless", [])]}


def _one_edit_apart(left, right):
    """One typed letter wrong, missing, added or swapped with its neighbor."""
    if abs(len(left) - len(right)) > 1 or left == right:
        return False
    if len(left) > len(right):
        left, right = right, left
    start = next((i for i, (a, b) in enumerate(zip(left, right)) if a != b), len(left))
    if len(left) < len(right):
        return left[start:] == right[start + 1:]
    return (left[start + 1:] == right[start + 1:]
            or (left[start:start + 2] == right[start:start + 2][::-1] and left[start + 2:] == right[start + 2:]))


def _score(route, text):
    if any(pattern.search(text) for pattern in route["unless"]):
        return 0
    return sum(signal["weight"] for signal in route["signals"]
               if all(any(pattern.search(text) for pattern in group) for group in signal["groups"]))


class ProblemFinder:
    def __init__(self, workbench, knowledge_dir=None):
        root = Path(knowledge_dir) if knowledge_dir else KNOWLEDGE_ROOT
        self.workbench = workbench
        self.cards = json.loads((root / "stop_cards.json").read_text(encoding="utf-8"))
        routes = json.loads((root / "problem_routes.json").read_text(encoding="utf-8"))
        self.card_routes = {key: _compile_route(card) for key, card in self.cards.items()}
        self.workflow_routes = {key: _compile_route(route) for key, route in routes.items()}

    @staticmethod
    def _fix_typos(text):
        """Correct a word that is one typing slip from a key term."""
        return " ".join(word if len(word) < TYPO_MIN_LENGTH or word in TYPO_TARGETS or word in REAL_WORDS
                        else next((known for known in TYPO_TARGETS if _one_edit_apart(word, known)), word)
                        for word in text.split())

    def card(self, card_id):
        card = self.cards[card_id]
        steps = []
        for step in card["steps"]:
            records = [self.workbench.evidence.inspect(claim) for claim in step.get("claims", [])]
            steps.append({"text": step["text"], "sources": [record for record in records if record["qualified"]]})
        return {"card_id": card_id, "title": card["title"], "lead": card["lead"], "steps": steps}

    def find(self, problem):
        """Return stop cards, then up to three matching workflows, or an honest empty result."""
        text = normalize(problem if isinstance(problem, str) else "")
        if not text:
            return {"status": "empty", "problem": "", "stops": [], "matches": []}
        tags = set(detect_hazard_tags(text))
        text = self._fix_typos(text)
        stops = [card_id for card_id, route in self.card_routes.items()
                 if _score(route, text) > 0 or tags & set(self.cards[card_id]["hazard_tags"])]
        scored = sorted(((score, task_id) for task_id, route in self.workflow_routes.items()
                         if (score := _score(route, text)) >= MIN_SCORE), key=lambda row: (-row[0], row[1]))
        definitions = self.workbench.definitions
        matches = [{"task_id": task_id, "name": definitions[task_id]["name"], "area": definitions[task_id]["area"],
                    "description": definitions[task_id]["description"], "score": score}
                   for score, task_id in scored[:MAX_MATCHES]]
        status = "stop" if stops else "matches" if matches else "none"
        return {"status": status, "problem": problem, "stops": [self.card(card_id) for card_id in stops], "matches": matches}
