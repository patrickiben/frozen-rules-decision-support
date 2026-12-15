"""L5: the fine-tuned Laya checkpoint as a typed decision head. Local Max tier only; no text generation."""
import os
from pathlib import Path

CACHE = Path.home() / ".cache" / "macgyver-bot"
QUESTION = {"workable": {"type": "noul", "instructions": "Would a careful human judge rate the proposed solution as correct and workable, using only the items listed in the problem?"}}


class Head:
    def __init__(self, agent):
        self.agent = agent

    def vote(self, problem, plan):
        state = f"Problem: {problem}\nProposed solution: {plan}"
        answer = self.agent.system_one(state, QUESTION)["answers"]["workable"]
        return {"solver": "laya", "abstain": False, "p": float(answer["noul"]), "reason": "Fine-tuned typed head, calibrated on dev."}


def load(checkpoint):
    os.environ.setdefault("USE_TF", "0")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    path = CACHE / f"laya_finetuned_{checkpoint}"
    if not path.exists():
        raise FileNotFoundError(str(path))
    import laya
    return Head(laya.load(str(path)))
