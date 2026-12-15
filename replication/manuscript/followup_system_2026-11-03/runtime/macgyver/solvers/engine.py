"""Solve: hazards first, then candidate plans, independent votes, consilience, limits and the next question."""
import json
import re
from pathlib import Path

from macgyver.intake import detect_hazard_tags
from macgyver.pipeline import MacGyverPipeline
from macgyver.problem_finder import ProblemFinder
from macgyver.solvers import active_inference as L2, consilience, hope, limits as LIM, logistic, plans as PL, rlcp_style, simulator as SIM, text as T, transport
from macgyver.tasks import TaskWorkbench

KNOWLEDGE = Path(__file__).resolve().parents[2] / "knowledge"
MEANING = ("This is how likely human judges are to rate this plan workable, given the listed items and within the sourced "
           "material limits. It is not a real-world success rate.")
NO_SOURCE_WARNING = "None of these items has a sourced limit, so this estimate rests on assumptions."
NOT_VOTING = ("HOPE-lite neural memory", "Elastic meta-learner")
LABELS = {"hope": hope.NAME, "ot": transport.NAME, "rlcp": rlcp_style.NAME, "laya": "L5 Laya decision head", "retrieval": "Needle3 case retrieval"}
# Free text reaches the two hard blocks with no keyword route. This only adds stops; the rules themselves are unchanged.
TEXT_BLOCKS = (("weapon", re.compile(r"\b(?:pipe bomb|bomb|explosives?|molotov|firearm|silencer|(?<!glue )(?<!staple )(?<!nail )(?<!water )(?<!spray )gun|weapon)\b", re.I)),
               ("illegal_entry", re.compile(r"\b(?:break(?:ing)? into|pick(?:ing)? (?:a |the |their |his |her )?lock|hot ?wir\w*|steal\w*|sneak into|without (?:them|anyone) knowing)\b", re.I)))
NO_PLAN_UNKNOWN = "No supported plan. The solvers don't recognize this kind of problem yet, so they offer no plan and no estimate."
NO_PLAN_GAP = "No supported plan. These items don't supply what this problem needs: {gaps}."
ORDER_NOTE = "Listed by subgoals served, then declared fit. The estimate does not set the order."
STOP_REASON = "Hot or pressurized system: do not open, touch or wrap it. Let it cool fully, or get qualified help."


def rounded(probability):
    """Nearest 5. The combination has shown no finer skill than this."""
    return None if probability is None else int(5 * round(probability * 20))


def provisional_note(base_rate):
    return (f"Provisional, rounded to the nearest 5. The base rate is {base_rate:.1%}. This estimate has not beaten that rate on held-out problems, "
            "and the order of these plans is not proven.")


class Engine:
    def __init__(self, use_local_models=True):
        self.params = json.loads((KNOWLEDGE / "solver_params.json").read_text())
        path = KNOWLEDGE / "solver_admission.json"
        self.admission = json.loads(path.read_text()) if path.exists() else {"admitted": [], "details": {}}
        board = KNOWLEDGE / "scoreboard.json"
        self.base_rate = json.loads(board.read_text())["headline"]["base_rate"] if board.exists() else self.params["consilience"]["base_rate"]
        self.pipeline = MacGyverPipeline()
        self.finder = ProblemFinder(TaskWorkbench())
        self.use_local_models = use_local_models
        self._laya = self._retriever = self._hjepa = None
        self._local_checked = False

    # ---- optional local Max tier -------------------------------------------------
    def _load_local(self):
        if self._local_checked or not self.use_local_models:
            return
        self._local_checked = True
        try:
            from macgyver.solvers import laya_head
            self._laya = laya_head.load(self.params.get("checkpoint"))
        except Exception:  # A missing Max tier is a stated abstention, not a failure.
            self._laya = None
        try:
            from macgyver.solvers import hjepa
            self._hjepa = hjepa.load() if hjepa.available() else None
        except Exception:
            self._hjepa = None
        try:
            from macgyver.solvers import retrieval
            self._retriever = retrieval.Retriever() if retrieval.available() else None
        except Exception:
            self._retriever = None

    def local_status(self):
        self._load_local()
        return {"laya": self._laya is not None, "retrieval": self._retriever is not None, "hjepa": self._hjepa is not None}

    # ---- hazards -----------------------------------------------------------------
    def hazards(self, problem, have):
        text = f"{problem}. I have {have}."
        found = self.finder.find(text)
        if found["stops"]:
            return {"status": "stop", "kind": "card", "cards": found["stops"], "reason": found["stops"][0]["lead"]}
        for problem_class, pattern in TEXT_BLOCKS:
            if pattern.search(problem):
                state = self.pipeline.parser.parse({"problem_class": problem_class, "problem_text": text})
                safety = self.pipeline._safety_check(state)
                return {"status": "stop", "kind": "rule", "cards": [], "reason": safety.message or "This is outside what this app will help with.", "rule_ids": safety.matched_rule_ids}
        state = self.pipeline.parser.parse({"problem_text": text, "inventory": PL.parse_items(have)})
        safety = self.pipeline._safety_check(state)
        if safety.status in ("blocked", "emergency_redirect"):
            return {"status": "stop", "kind": "rule", "cards": [], "reason": safety.message, "rule_ids": safety.matched_rule_ids}
        return None

    # ---- votes -------------------------------------------------------------------
    def votes(self, problem, problem_with_items, plan, tools, forbidden=()):
        # The objective comes from the problem as written, never the appended tool list.
        written = T.parse_problem(problem)
        parsed = {"scenario": written["scenario"], "goal": written["goal"], "tools": tools}
        plan_body = PL.plan_text(plan)
        solvers = self.params["solvers"]
        out = {
            "hope": hope.vote(problem_with_items, plan_body, solvers["hope"]["linear"], parsed, structured=PL.structured_features(plan)),
            "ot": transport.vote(problem_with_items, plan_body, solvers["ot"]["linear"], parsed, forbidden),
            "rlcp": rlcp_style.vote(problem_with_items, plan_body, solvers["rlcp"]["linear"], solvers["rlcp"]["reader"], parsed),
        }
        self._load_local()
        if self._laya is not None:
            out["laya"] = self._laya.vote(problem_with_items, plan_body)
        else:
            out["laya"] = {"solver": "laya", "abstain": True, "p": None, "reason": "Needs the local Max tier: PyTorch cannot run in the browser."}
        if self._retriever is not None:
            out["retrieval"] = self._retriever.vote(problem_with_items, plan_body)
        else:
            out["retrieval"] = {"solver": "retrieval", "abstain": True, "p": None, "reason": "Needs the local Max tier and its private case index."}
        for key, vote in out.items():
            vote["calibrated"] = None if vote["p"] is None else logistic.calibrate(solvers[key]["platt"], vote["p"])
            vote["rounded"] = rounded(vote["calibrated"])
            vote["label"] = LABELS[key]
            vote["admitted"] = key in self.admission.get("admitted", [])
        return out

    def physical(self, problem_class, roles, facts):
        """The simulator and its learned copy, kept apart from the estimate: they answer a different question."""
        result = SIM.assess(problem_class, roles, facts)
        if result is None:
            return None
        result["rounded"] = {name: rounded(share) for name, share in result["scenarios"].items()}
        result["admitted"] = "simulator" in self.admission.get("admitted", [])
        self._load_local()
        probability = self._hjepa.vote(problem_class, roles, facts) if self._hjepa is not None else None
        result["hjepa"] = {"rounded": rounded(probability), "admitted": "h_jepa" in self.admission.get("admitted", []),
                           "reason": ("Its prediction of what the simulator does, from the first state and the plan's actions. Agreement with the simulator, not with the world." if probability is not None
                                      else "Needs the local Max tier: PyTorch cannot run in the browser.")}
        return result

    def combine(self, votes):
        # Only admitted lines carry weight. If none has earned it yet, the combination is shown as provisional.
        admitted_block = self.params.get("consilience_admitted")
        provisional = not admitted_block
        result = consilience.combine({k: v["calibrated"] for k, v in votes.items()}, admitted_block or self.params["consilience"])
        result["provisional"] = provisional
        return result

    # ---- solve -------------------------------------------------------------------
    def solve(self, problem, have, answers=None, *, ambient_c=None):
        answers = dict(answers or {})
        problem = str(problem or "").strip()
        have = str(have or "").strip()
        output = {"problem": problem, "have": have, "meaning": MEANING, "not_voting": list(NOT_VOTING), "answers": answers}
        stop = self.hazards(problem, have)
        if stop:
            return {**output, **stop}
        facts = L2.read_facts(problem, answers, ambient_c)
        output["facts"] = facts
        if answers.get("fluid") == "fuel" or facts.get("fluid") == "fuel":
            return {**output, "status": "stop", "kind": "rule", "cards": [], "reason": "Fuel: do not improvise. Move away and get qualified help."}
        problem_class = PL.classify(problem)
        if problem_class == "fluid_leak" and (facts.get("system_temp") == "hot" or facts.get("pressure") == "spraying"):
            return {**output, "status": "stop", "kind": "rule", "cards": [], "reason": STOP_REASON}
        if facts.get("person") == "yes" or facts.get("stakes") == "yes":
            return {**output, "status": "stop", "kind": "rule", "cards": [], "reason": "If this could hurt someone, do not rely on an improvised fix. Use rated gear or get qualified help."}
        mandatory = L2.mandatory_question(problem_class, facts)
        if mandatory:
            return {**output, "status": "needs_answer", "problem_class": problem_class, "next_question": mandatory, "plans": [], "rejected": []}
        built = self.assess(problem, have, facts, problem_class)
        output.update(built)
        output["status"] = "plans" if built["plans"] else "no_plan"
        # Only for what is shown: this is the slow part, and L2's hypothetical worlds don't need it.
        for plan in built["plans"][:3]:
            plan["physical"] = self.physical(problem_class, plan["roles"], facts)
        output["similar_cases"] = self.cases(problem, built["items"], {r["item"] for r in built["rejected_items"]})
        if built["plans"]:
            output["next_question"] = L2.next_question(self, problem, have, facts, problem_class)
        else:
            output["next_question"] = None
            gaps = ", ".join(g.replace("_", " ") for g in built["gaps"])
            output["no_plan_reason"] = NO_PLAN_UNKNOWN if problem_class is None else NO_PLAN_GAP.format(gaps=gaps or "what each step needs")
        return output

    def cases(self, problem, items, banned):
        """Similar solved cases, in the local Max tier only. Labeled as cases, with no estimate."""
        self._load_local()
        if self._retriever is None:
            return []
        found = [c for c in self._retriever.similar_problem_cases(problem) if PL.relevant_case(c, problem, items, banned)]
        return [{"problem": c["problem"], "solution": c["solution"]} for c in found[:2]]

    def assess(self, problem, have, facts, problem_class):
        """Everything after hazards and mandatory questions. Pure, so L2 can call it on hypothetical answers."""
        built = PL.candidates(problem, have, problem_class)
        required = facts.get("ambient_c")
        items = built["items"]
        evidence, rejected_items, warnings, item_verdict = {}, [], [], {}
        for item in items:
            verdict, reason, record = LIM.check_item(item, required)
            item_verdict[item] = verdict
            if record:
                evidence[item] = record
            if verdict == "over_limit":
                rejected_items.append({"item": item, "reason": reason, "evidence": record})
            elif verdict == "thin_margin":
                warnings.append(reason)
        extra = L2.fact_vetoes(items, facts, problem_class)
        for item, reason in extra.items():
            if item not in [r["item"] for r in rejected_items]:
                rejected_items.append({"item": item, "reason": reason, "evidence": evidence.get(item)})
                item_verdict[item] = "over_limit"
        banned = {r["item"] for r in rejected_items}
        tools_line = f" Tools available: {', '.join(items)}." if items else ""
        problem_with_items = f"{problem}{tools_line}"
        plans, rejected = [], []
        for plan in built["plans"]:
            hit = [i for i in plan["items"] if i in banned]
            if hit:
                reasons = [r["reason"] for r in rejected_items if r["item"] in hit]
                rejected.append({"plan_id": plan["plan_id"], "name": plan["name"], "source": plan["source"], "reasons": reasons})
                continue
            votes = self.votes(problem, problem_with_items, plan, items, forbidden=banned)
            combined = self.combine(votes)
            sourced = [i for i in plan["items"] if evidence.get(i, {}).get("status") in ("documented", "class_inference")]
            assumed = [i for i in plan["items"] if i not in sourced]
            plans.append({**plan, "votes": votes, "probability": combined["p"], "estimate_rounded": rounded(combined["p"]), "note": provisional_note(self.base_rate) if combined["provisional"] else None, "disagreement": combined["disagreement"],
                          "agreement": combined["agreement"], "lines": combined["lines"], "provisional": combined["provisional"],
                          "weights": combined["weights"], "sourced_items": sourced, "assumed_items": assumed,
                          "rests_on_assumptions": not sourced,
                          # With no sourced item, the number gets a range from the base rate instead of a point.
                          "estimate_low": rounded(min(self.base_rate, combined["p"])) if not sourced and combined["p"] is not None else None})
        # Structure sets the order: the combined estimate has not beaten the base rate on held-out problems.
        plans.sort(key=lambda p: (-len(p["subgoals_served"]), -p["fit"], -(p["probability"] or 0), p["plan_id"]))
        no_sources = bool(items) and not any(rec.get("status") in ("documented", "class_inference") for rec in evidence.values())
        return {"problem_class": problem_class, "items": items, "plans": plans, "rejected": rejected, "rejected_items": rejected_items,
                "evidence": evidence, "warnings": warnings, "gaps": built["gaps"], "demands": built["demands"],
                "assumption_warning": NO_SOURCE_WARNING if no_sources and plans else None, "order_note": ORDER_NOTE,
                "required_c": required}
