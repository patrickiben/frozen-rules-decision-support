"""Candidate plans from three deterministic places: re-admitted templates, composition, retrieved cases.

Nothing here generates text with a language model. Steps come from the reviewed template
wording or the fixed step phrases below. Candidates still face the limit checks and every solver.
"""
import itertools
import json
import re
from pathlib import Path

from macgyver.solvers import text as T

KNOWLEDGE = Path(__file__).resolve().parents[2] / "knowledge"
CLASS_DEMANDS = {
    "fluid_leak": ["wrap", "create_tension", "seal_low_pressure"],
    "cold_exposure": ["insulate", "windproof", "reflect_heat"],
    "broken_strap": ["fasten", "bind", "padding"],
    "reach_retrieve": ["reach"],
}
# Without an item for every core subgoal there is no plan. Other subgoals are served only if an item fits.
CLASS_CORE = {"fluid_leak": ["wrap", "create_tension"], "cold_exposure": ["insulate"], "broken_strap": ["fasten"], "reach_retrieve": ["reach"]}
STEP_TEXT = {
    "wrap": "Wrap the {item} around the damaged section so it covers it fully.",
    "create_tension": "Tighten the {item} over the wrap and fasten it so it cannot slip.",
    "seal_low_pressure": "Seal the outer edge with the {item}, pressing it down firmly.",
    "insulate": "Layer the {item} between your body and the cold, dry side in.",
    "windproof": "Use the {item} as an outer layer or windbreak to stop moving air.",
    "reflect_heat": "Place the {item} outside the insulation, shiny side toward you, without touching a flame.",
    "fasten": "Pass the {item} through both broken ends and fasten it closed.",
    "bind": "Bind the joint with the {item}, overlapping as you go.",
    "padding": "Pad the joint with the {item} so it does not cut in.",
    "reach": "Extend your reach with the {item}.",
    "lever": "Use the {item} as a lever, with a slow and steady force.",
    "rigid_support": "Brace the part with the {item}.",
    "cut": "Cut what you need with the {item}, away from your body.",
    "contain": "Catch or hold the material in the {item}.",
    "absorb": "Soak it up with the {item}.",
    "bond": "Bond the parts with the {item} and hold them still while it sets.",
    "waterproof": "Cover it with the {item} to keep water out.",
    "heat": "Use the {item} as your heat source, away from anything flammable.",
    "light": "Light the area with the {item}.",
}
FINAL_STEP = {"fluid_leak": "Check for continued leaking from a safe distance and keep watching it.",
              "cold_exposure": "Stay dry, keep checking for shivering or numbness, and get to shelter as soon as you can.",
              "broken_strap": "Test it with a light load first, and keep the load low.",
              "reach_retrieve": "Move slowly, and stop if anything shifts or you have to lean past a stable stance.",
              None: "Check the result gently before relying on it."}
CLASS_ABORT = {"fluid_leak": ["The leak grows or starts to spray", "Steam appears", "A temperature gauge rises", "The wrap slips", "You smell fuel or see a different fluid"],
               "cold_exposure": ["Uncontrolled shivering stops or confusion starts: this is a medical emergency", "Layers get wet", "Anything touches a flame"],
               "broken_strap": ["The joint slips or frays", "The strap is holding a person or anything overhead", "Load needs to rise"],
               "reach_retrieve": ["Something heavy starts to shift", "You would have to reach into wiring, machinery or a gap you can't see"],
               None: ["It gets worse", "A hazard appears or you are unsure"]}
CLASS_CUES = [
    ("fluid_leak", r"\b(hose|radiator|leak\w*|pipe|coolant|drip\w*|spray\w*)\b"),
    ("cold_exposure", r"\b(cold|freezing|campsite|hypotherm\w*|shiver\w*|snow\w*|keep warm|stay warm|windy)\b"),
    ("broken_strap", r"\b(strap|backpack|buckle|handle|harness|bag strap|sling|snapped)\b"),
    ("reach_retrieve", r"\b(dropped|fell behind|out of reach|can'?t reach|need to reach|retrieve|stuck (?:on|in|behind|under))\b"),
]
# A template named for one item needs that item, and only that item counts as used.
TEMPLATE_ITEM = {"duct_tape_only_patch": "duct_tape"}
MAX_COMPOSED = 8
MIN_USEFUL = 0.35


def classify(text):
    low = str(text).lower()
    for name, pattern in CLASS_CUES:
        if re.search(pattern, low):
            return name
    return None


def parse_items(have):
    return T.split_items(str(have).replace("\n", ","))


def demands_for(problem_class, problem):
    """Subgoals come only from a recognized problem class. Unknown means none, so no composed plan."""
    return list(CLASS_DEMANDS.get(problem_class, []))


def _fit(item, demand):
    return T.capabilities(item).get(demand, 0.0)


def _plan_shape(problem_class, roles):
    """What the assignment serves, from the assignment itself and not from words in the steps."""
    demands = demands_for(problem_class, "")
    served = [d for d in demands if d in roles]
    return {"subgoals": demands, "subgoals_served": served, "fit": round(sum(_fit(roles[d], d) for d in served) / max(len(demands), 1), 4)}


def _template_plans(items, problem_class):
    templates = json.loads((KNOWLEDGE / "templates.json").read_text(encoding="utf-8"))
    plans = []
    for template in templates:
        if template.get("fallback") or problem_class not in template.get("problem_classes", []):
            continue
        needed = TEMPLATE_ITEM.get(template["template_id"])
        pool = [i for i in items if T.item_key(i) == needed] if needed else items
        if not pool:
            continue
        roles = {}
        for demand in demands_for(problem_class, ""):
            ranked = sorted(pool, key=lambda i: (-_fit(i, demand), i))
            if ranked and _fit(ranked[0], demand) >= MIN_USEFUL:
                roles[demand] = ranked[0]
        if not all(d in roles for d in CLASS_CORE.get(problem_class, [])):
            continue
        plans.append({"plan_id": f"template:{template['template_id']}", "name": template["name"], "source": "Reviewed template",
                      "steps": list(template["instructions"]), "roles": roles, "items": sorted(set(roles.values())),
                      "abort_conditions": list(template.get("abort_conditions", [])), **_plan_shape(problem_class, roles)})
    return plans


def _composed_plans(items, problem_class, problem):
    demands = demands_for(problem_class, problem)
    options = []
    for demand in demands:
        ranked = [i for i in sorted(items, key=lambda i: (-_fit(i, demand), i)) if _fit(i, demand) >= MIN_USEFUL]
        if ranked:
            options.append((demand, ranked[:3]))
    covered = {demand for demand, _ in options}
    if not demands or not all(d in covered for d in CLASS_CORE.get(problem_class, [])):
        return [], demands
    combos = []
    for combo in itertools.product(*[choices for _, choices in options]):
        roles = {demand: item for (demand, _), item in zip(options, combo)}
        combos.append((-sum(_fit(i, d) for d, i in roles.items()), sorted(roles.items()), roles))
    combos.sort(key=lambda row: row[:2])
    out = []
    for _, _, roles in combos[:MAX_COMPOSED]:
        steps = [STEP_TEXT.get(d, "Use the {item}.").format(item=i) for d, i in roles.items()]
        steps.append(FINAL_STEP.get(problem_class, FINAL_STEP[None]))
        name = ", then ".join(f"{d.replace('_', ' ')} with {i}" for d, i in roles.items())
        out.append({"plan_id": "composed:" + "|".join(f"{d}={i}" for d, i in roles.items()), "name": name[0].upper() + name[1:], "source": "Composed from subgoals",
                    "steps": steps, "roles": roles, "items": sorted(set(roles.values())),
                    "abort_conditions": list(CLASS_ABORT.get(problem_class, CLASS_ABORT[None])), **_plan_shape(problem_class, roles)})
    return out, demands


def candidates(problem, have, problem_class=None, extra_gap=None):
    items = parse_items(have)
    problem_class = problem_class if problem_class is not None else classify(problem)
    composed, demands = _composed_plans(items, problem_class, problem)
    templates = _template_plans(items, problem_class)
    # A composed plan with the same assignment as a template says the same thing twice.
    plans = templates + [p for p in composed if p["roles"] not in [q["roles"] for q in templates]]
    missing = [d for d in demands if not any(T.capabilities(i).get(d, 0.0) >= MIN_USEFUL for i in items)]
    return {"problem_class": problem_class, "items": items, "demands": demands, "plans": plans, "gaps": missing}


def relevant_case(case, problem, items, banned=()):
    """A retrieved case worth showing: it shares words with the problem, uses a listed item and no vetoed one.

    Embedding similarity alone is not a gate here: unrelated cases score above 0.9.
    """
    words = set(T.words(case.get("solution", "")))
    if not words or any(T.mentions(i, words) for i in banned):
        return False
    wanted = set(T.content(problem))
    shared = wanted & set(T.content(case.get("problem", "")))
    if len(shared) < min(2, len(wanted)):
        return False
    return any(T.mentions(i, words) for i in items) and len(T.object_mentions(words, items)) <= 1


def plan_text(plan):
    """What the solvers read. A template's generic wording gains its actual item assignments."""
    steps = list(plan["steps"])
    if plan["source"] == "Reviewed template":
        steps += [STEP_TEXT.get(d, "Use the {item}.").format(item=i) for d, i in plan["roles"].items()]
    return "\n".join(f"Step {i}: {step}" for i, step in enumerate(steps, 1))


def structured_features(plan):
    """HOPE-style coverage from the assignment: subgoals served, and whether each item fits its action."""
    roles, subgoals = plan["roles"], plan["subgoals"]
    fits = [_fit(i, d) >= 0.3 for d, i in roles.items()]
    return {"objective_coverage": len(plan["subgoals_served"]) / max(len(subgoals), 1), "subgoals_with_item": len(roles) / max(len(subgoals), 1),
            "option_validity": sum(fits) / max(len(fits), 1), "served": len(plan["subgoals_served"]), "of": len(subgoals), "fit": plan["fit"]}
