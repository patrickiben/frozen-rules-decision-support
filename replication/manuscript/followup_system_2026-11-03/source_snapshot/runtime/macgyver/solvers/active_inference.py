"""L2: pick the next question by expected decision value and expected reduction in solver disagreement.

The value term follows False Floor's EVPI idea: information is worth something only if
an answer could change what you would do. Priors are declared here and are not measured.
Hazard questions stay mandatory and come first, whatever their value.
"""
import re

from macgyver.solvers import text as T

FRICTION = 0.01
DISAGREEMENT_WEIGHT = 0.05
MIN_VALUE = 0.005
QUESTIONS = {
    "fluid_leak": [
        {"id": "system_temp", "question": "Is the system cool to the touch right now, or still hot?", "why": "Hot means stop. Cool is the only case with plans.",
         "options": {"cool": .5, "hot": .5}, "mandatory": True},
        {"id": "fluid", "question": "What is leaking?", "why": "Fuel means stop; water and coolant allow a wrap.",
         "options": {"water": .3, "coolant": .4, "oil": .15, "fuel": .15}, "mandatory": True},
        {"id": "pressure", "question": "Is it dripping or spraying?", "why": "Spraying means pressure, and that stops every plan here.",
         "options": {"dripping": .7, "spraying": .3}, "mandatory": True},
        {"id": "surface", "question": "Can you get the damaged area dry?", "why": "Epoxy putty needs a dry surface until it cures.",
         "options": {"dry": .5, "wet": .5}},
    ],
    "cold_exposure": [
        {"id": "wet", "question": "Are your clothes or these materials wet?", "why": "Wet cotton and cardboard lose most of their use.",
         "options": {"dry": .6, "wet": .4}},
        {"id": "wind", "question": "Is it windy?", "why": "Wind makes the windbreak matter more than the insulation.",
         "options": {"calm": .5, "windy": .5}},
    ],
    "broken_strap": [
        {"id": "load", "question": "Is the load light (under about 5 kg) or heavy?", "why": "A heavy load rules out weak fasteners.",
         "options": {"light": .6, "heavy": .4}},
        {"id": "person", "question": "Is the strap holding a person, or anything overhead?", "why": "That is out of scope here; get rated gear.",
         "options": {"no": .9, "yes": .1}, "mandatory": True},
    ],
    "reach_retrieve": [{"id": "stakes", "question": "If this fails, could anyone get hurt?", "why": "If so, do not rely on an improvised fix.",
                        "options": {"no": .8, "yes": .2}}],
    None: [{"id": "stakes", "question": "If this fails, could anyone get hurt?", "why": "If so, do not rely on an improvised fix.",
            "options": {"no": .8, "yes": .2}}],
}
WEAK_WHEN_WET = {"cardboard", "cotton_cloth"}
WEAK_WHEN_HEAVY = {"chewing_gum", "rubber_band", "cotton_cloth", "aluminum_foil", "cardboard", "plastic_bag", "plastic_sheeting"}


def read_facts(problem, answers, ambient_c=None):
    """Plain cues from the text; answers win. Never a place for a similarity model: direction words stay literal."""
    low = str(problem).lower()
    facts = dict(answers or {})
    if ambient_c is None:
        match = re.search(r"(-?\d{1,3}(?:\.\d+)?)\s*(?:°|degrees?|deg)?\s*(c|f|celsius|fahrenheit)\b", low)
        if match:
            value = float(match.group(1))
            ambient_c = (value - 32) * 5 / 9 if match.group(2).startswith("f") else value
    facts["ambient_c"] = round(ambient_c, 1) if ambient_c is not None else None
    if "system_temp" not in facts:
        if re.search(r"\b(not hot|cool(ed)?( down)?|cold engine|engine (?:is )?off for|been off)\b", low):
            facts["system_temp"] = "cool"
        elif re.search(r"\b(hot|boiling|steam\w*|overheat\w*)\b", low) and not re.search(r"\bhot (?:day|desert|weather|place)\b", low):
            facts["system_temp"] = "hot"
    if "pressure" not in facts:
        if "spray" in low or "burst" in low:
            facts["pressure"] = "spraying"
        elif "drip" in low:
            facts["pressure"] = "dripping"
    if "fluid" not in facts:
        for word, name in (("coolant", "coolant"), ("radiator", "coolant"), ("water", "water"), ("oil", "oil"), ("fuel", "fuel"), ("gasoline", "fuel"), ("diesel", "fuel")):
            if re.search(rf"\b{word}\b", low):
                facts["fluid"] = name
                break
    return facts


def mandatory_question(problem_class, facts):
    for question in QUESTIONS.get(problem_class, QUESTIONS[None]):
        if question.get("mandatory") and question["id"] not in facts:
            return {**question, "kind": "mandatory", "value": None}
    if facts.get("person") == "yes":
        return None
    return None


def fact_vetoes(items, facts, problem_class):
    """Answers that rule an item out. Declared policy with the reason shown, not a measured limit."""
    out = {}
    for item in items:
        key = T.item_key(item)
        if facts.get("surface") == "wet" and key == "epoxy_putty":
            out[item] = "Epoxy putty needs a dry surface until it cures, per J-B Weld's SteelStik page."
        if facts.get("wet") == "wet" and key in WEAK_WHEN_WET:
            out[item] = f"{item} loses most of its use when wet (assumed; no sheet read)."
        if facts.get("load") == "heavy" and key in WEAK_WHEN_HEAVY:
            out[item] = f"{item} is too weak for a heavy load (assumed; no sheet read)."
    return out


def _world(engine, problem, have, facts, problem_class):
    if problem_class == "fluid_leak" and (facts.get("system_temp") == "hot" or facts.get("pressure") == "spraying" or facts.get("fluid") == "fuel"):
        return {"decision": "stop", "value": 0.0, "disagreement": 0.0, "scores": {}}
    if facts.get("person") == "yes" or facts.get("stakes") == "yes":
        return {"decision": "stop", "value": 0.0, "disagreement": 0.0, "scores": {}}
    built = engine.assess(problem, have, facts, problem_class)
    if not built["plans"]:
        return {"decision": "no_plan", "value": 0.0, "disagreement": 0.0, "scores": {}}
    best = built["plans"][0]
    return {"decision": best["plan_id"], "value": best["probability"] or 0.0, "disagreement": best["disagreement"] or 0.0,
            "scores": {p["plan_id"]: p["probability"] or 0.0 for p in built["plans"]}}


def analyze(engine, problem, have, facts, problem_class, remaining=None):
    """Per question: EVPI-style decision value plus expected disagreement reduction, minus friction."""
    current = _world(engine, problem, have, facts, problem_class)
    rows = []
    for question in remaining if remaining is not None else QUESTIONS.get(problem_class, QUESTIONS[None]):
        if question["id"] in facts:
            continue
        value = reduction = 0.0
        outcomes = {}
        for answer, prior in question["options"].items():
            world = _world(engine, problem, have, {**facts, question["id"]: answer}, problem_class)
            outcomes[answer] = world["decision"]
            # Regret that this answer would let you avoid: stop answers count the current plan as a loss.
            keep = world["scores"].get(current["decision"], 0.0) if world["decision"] not in ("stop", "no_plan") else 0.0
            value += prior * max(0.0, world["value"] - keep) if world["decision"] not in ("stop", "no_plan") else prior * current["value"]
            reduction += prior * (current["disagreement"] - world["disagreement"])
        score = value + DISAGREEMENT_WEIGHT * reduction - FRICTION
        rows.append({"id": question["id"], "score": score, "decision_value": value, "disagreement_reduction": reduction, "outcomes": outcomes, "question": question})
    rows.sort(key=lambda r: (-r["score"], r["id"]))
    return current, rows


def next_question(engine, problem, have, facts, problem_class):
    _, rows = analyze(engine, problem, have, facts, problem_class)
    if "active_inference" not in engine.admission.get("admitted", []):
        # Not admitted: keep the bounded-contrast rule, which asks only what could change the decision.
        rows = sorted((r for r in rows if len(set(r["outcomes"].values())) > 1), key=lambda r: (-len(set(r["outcomes"].values())), r["id"]))
        if not rows:
            return None
        top = rows[0]
        return {**top["question"], "kind": "contrast"}
    if not rows or rows[0]["score"] < MIN_VALUE:
        return None
    top = rows[0]
    return {**top["question"], "kind": "value", "value": round(top["score"], 3), "decision_value": round(top["decision_value"], 3),
            "disagreement_reduction": round(top["disagreement_reduction"], 3), "priors": "declared, not measured"}
