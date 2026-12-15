"""Plain parsing of a problem and a plan: tools, goal, steps, verbs. Deterministic and finite."""
import json
import re
from pathlib import Path

KNOWLEDGE = Path(__file__).resolve().parents[2] / "knowledge"
STOP = set("a an the of to and or in on at for with from by is are was were be been it its this that these those you your i my we our "
           "as into onto over under then than so if but not no do does did how what can could would should will using use used only "
           "have has had there their them they he she his her also out up down off just very some any all each".split())
DETERMINER = re.compile(r"^(?:a|an|the|some|one|two|three|four|five|six|several|few|couple of|pair of|piece of|pack of|roll of|set of|bottle of|box of|sheet of|bag of|length of|your|old|small|large|big|long|short|thin|thick|empty|broken)\s+", re.I)
TOOLS_CUE = re.compile(r"(?:tools? (?:available|at hand|you have)[^:.]*:|you have (?:only |got |access to |with you )?|available (?:to you )?(?:are|is|include)[: ]|at your disposal[^:.]*[:,]|your (?:tools|items|supplies)[^:.]*(?:are|include|:)|on hand[^:.]*[:,]|you(?:'ve| have) (?:got )?|you find |you (?:only )?carry |you brought |items? (?:available|include)[^:.]*:?|with you (?:are|is)[: ])", re.I)
SENT = re.compile(r"(?<=[.?!])\s+")
STEP = re.compile(r"(?:^|\n|<br>|\s)(?:step\s*\d+\s*[:.)-]|\d+[.)]\s)", re.I)
WORD = re.compile(r"[a-z0-9]+")

# Verb to demand. Declared by hand; the same table serves HOPE-style subgoals and the transport demands.
VERB_DEMAND = {
    "cut": "cut", "slice": "cut", "trim": "cut", "snip": "cut", "split": "cut", "tear": "cut", "puncture": "cut", "poke": "cut",
    "tie": "bind", "bind": "bind", "lash": "bind", "knot": "bind", "tape": "bind", "strap": "bind", "bundle": "bind",
    "wrap": "wrap", "wind": "wrap", "coil": "wrap", "fold": "wrap", "drape": "wrap", "layer": "wrap",
    "attach": "fasten", "secure": "fasten", "fasten": "fasten", "clip": "fasten", "pin": "fasten", "hang": "fasten", "connect": "fasten", "join": "fasten", "fix": "fasten", "anchor": "fasten",
    "fill": "contain", "pour": "contain", "scoop": "contain", "collect": "contain", "carry": "contain", "store": "contain", "catch": "contain",
    "soak": "absorb", "wipe": "absorb", "dab": "absorb", "absorb": "absorb", "blot": "absorb", "dry": "absorb", "clean": "absorb", "scrub": "absorb", "rub": "absorb",
    "reach": "reach", "extend": "reach", "hook": "reach", "retrieve": "reach", "fish": "reach", "insert": "reach", "lower": "reach", "slide": "reach",
    "pry": "lever", "lever": "lever", "lift": "lever", "wedge": "lever", "push": "rigid_support", "prop": "rigid_support", "support": "rigid_support", "brace": "rigid_support", "hold": "rigid_support", "stand": "rigid_support", "balance": "rigid_support", "place": "rigid_support", "position": "rigid_support",
    "stick": "bond", "glue": "bond", "bond": "bond", "adhere": "bond", "paste": "bond",
    "cover": "waterproof", "shield": "windproof", "block": "windproof", "protect": "waterproof",
    "light": "heat", "burn": "heat", "ignite": "heat", "heat": "heat", "melt": "heat", "warm": "heat", "boil": "heat",
    "illuminate": "light", "shine": "light", "reflect": "reflect_heat", "focus": "reflect_heat",
    "seal": "seal_low_pressure", "plug": "seal_low_pressure", "patch": "seal_low_pressure", "stop": "seal_low_pressure",
    "tighten": "create_tension", "pull": "create_tension", "stretch": "create_tension", "twist": "create_tension", "clamp": "create_tension",
    "insulate": "insulate", "pad": "padding", "cushion": "padding", "stuff": "padding",
}

# Head nouns of common listed objects to capabilities, for items without a limit record. Declared by hand.
NOUN_CAPABILITY = {
    "scissors": {"cut": 1.0}, "knife": {"cut": 1.0}, "blade": {"cut": 1.0}, "razor": {"cut": .9}, "saw": {"cut": .9}, "shard": {"cut": .6}, "glass": {"cut": .3, "contain": .5}, "nail": {"cut": .4, "fasten": .6},
    "rope": {"bind": .9, "reach": .8, "create_tension": .7, "fasten": .7}, "string": {"bind": .8, "reach": .6, "fasten": .6}, "twine": {"bind": .8, "reach": .6, "fasten": .6}, "cord": {"bind": .8, "reach": .7, "fasten": .7}, "wire": {"bind": .8, "reach": .7, "fasten": .8, "create_tension": .6, "lever": .3}, "hanger": {"reach": .9, "fasten": .6, "bind": .4, "lever": .3}, "chain": {"bind": .7, "create_tension": .7, "reach": .5}, "belt": {"bind": .8, "create_tension": .7, "fasten": .7, "reach": .4}, "shoelace": {"bind": .8, "fasten": .6, "reach": .3}, "lace": {"bind": .8, "fasten": .6}, "thread": {"bind": .5, "fasten": .4}, "strap": {"bind": .8, "create_tension": .7, "fasten": .7}, "ribbon": {"bind": .6}, "band": {"create_tension": .8, "bind": .6, "fasten": .4},
    "tape": {"bind": .8, "fasten": .8, "bond": .6, "wrap": .6, "seal_low_pressure": .4}, "glue": {"bond": .9, "fasten": .5, "seal_low_pressure": .3}, "gum": {"bond": .3, "seal_low_pressure": .1}, "clip": {"fasten": .8, "reach": .3, "bind": .3}, "pin": {"fasten": .7, "cut": .3}, "clamp": {"create_tension": .9, "fasten": .8}, "staple": {"fasten": .6}, "stapler": {"fasten": .6}, "velcro": {"fasten": .7},
    "towel": {"absorb": .9, "wrap": .8, "padding": .7, "insulate": .5}, "cloth": {"absorb": .8, "wrap": .7, "padding": .6}, "rag": {"absorb": .8, "wrap": .5}, "sponge": {"absorb": 1.0, "padding": .5}, "shirt": {"absorb": .6, "wrap": .7, "padding": .6, "insulate": .5}, "t-shirt": {"absorb": .6, "wrap": .7, "padding": .6, "insulate": .5}, "sock": {"absorb": .5, "wrap": .4, "padding": .5, "insulate": .5}, "blanket": {"wrap": .9, "insulate": .9, "padding": .8, "windproof": .6}, "jacket": {"wrap": .7, "insulate": .9, "padding": .6, "windproof": .7}, "sweater": {"wrap": .6, "insulate": .8}, "tissue": {"absorb": .6}, "napkin": {"absorb": .6}, "paper": {"absorb": .4, "wrap": .3, "heat": .3, "insulate": .3}, "newspaper": {"absorb": .5, "wrap": .4, "insulate": .5, "heat": .3}, "cardboard": {"rigid_support": .4, "insulate": .5, "lever": .2, "windproof": .5},
    "bottle": {"contain": .9, "rigid_support": .3}, "cup": {"contain": .9}, "bucket": {"contain": 1.0, "rigid_support": .5}, "jar": {"contain": .9}, "bowl": {"contain": .9}, "can": {"contain": .8, "rigid_support": .4}, "bag": {"contain": .7, "waterproof": .6, "wrap": .4}, "box": {"contain": .7, "rigid_support": .6}, "pan": {"contain": .7, "heat": .3}, "pot": {"contain": .8, "heat": .3}, "basket": {"contain": .6}, "tub": {"contain": .8}, "funnel": {"contain": .5, "reach": .3},
    "stick": {"reach": .8, "lever": .7, "rigid_support": .8}, "pole": {"reach": 1.0, "lever": .8, "rigid_support": .9}, "broom": {"reach": .9, "lever": .6, "rigid_support": .7}, "branch": {"reach": .8, "lever": .6, "rigid_support": .7}, "ruler": {"reach": .5, "lever": .4, "rigid_support": .4}, "spoon": {"lever": .5, "contain": .3}, "fork": {"lever": .4, "reach": .3}, "chopstick": {"reach": .4, "lever": .3}, "pencil": {"reach": .3, "lever": .3}, "pen": {"reach": .3, "lever": .2}, "straw": {"reach": .4, "contain": .2}, "umbrella": {"reach": .7, "waterproof": .9, "windproof": .6, "lever": .4}, "plank": {"rigid_support": .9, "lever": .8}, "board": {"rigid_support": .9, "lever": .6}, "brick": {"rigid_support": .8}, "rock": {"rigid_support": .7, "lever": .2}, "stone": {"rigid_support": .7}, "hammer": {"rigid_support": .4, "lever": .5}, "screwdriver": {"lever": .9, "reach": .3, "cut": .2}, "wrench": {"lever": .8, "create_tension": .6}, "pliers": {"create_tension": .8, "cut": .4, "lever": .4}, "tweezers": {"reach": .4},
    "tarp": {"waterproof": 1.0, "windproof": .9, "wrap": .6}, "plastic": {"waterproof": .7, "wrap": .5, "windproof": .6}, "foil": {"reflect_heat": .9, "wrap": .5, "heat": .1}, "mirror": {"reflect_heat": .9, "light": .4}, "magnifying": {"reflect_heat": .8, "heat": .5},
    "candle": {"heat": .7, "light": .7}, "lighter": {"heat": 1.0, "light": .5}, "match": {"heat": .9, "light": .3}, "matches": {"heat": .9, "light": .3}, "flashlight": {"light": 1.0}, "torch": {"light": .9, "heat": .2}, "lamp": {"light": .9}, "dryer": {"heat": .8},
    "magnet": {"reach": .5, "fasten": .5}, "balloon": {"contain": .4, "seal_low_pressure": .3, "create_tension": .3}, "soap": {"absorb": .3}, "water": {"absorb": .2}, "oil": {"absorb": .1},
}
ALL_DEMANDS = sorted({d for d in VERB_DEMAND.values()})


def load_limits():
    return json.loads((KNOWLEDGE / "material_limits.json").read_text(encoding="utf-8"))["items"]


def words(text):
    return WORD.findall(str(text).lower().replace("<br>", " "))


def stem(word):
    for suffix in ("ing", "es", "ed", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[:-len(suffix)]
    return word


def content(text):
    return [stem(w) for w in words(text) if w not in STOP and len(w) > 2]


def _clean_phrase(phrase):
    phrase = re.sub(r"\s+", " ", phrase).strip(" .;:'\"()").lower()
    phrase = re.sub(r"^(?:and|or|plus|also)\s+", "", phrase)
    previous = None
    while previous != phrase:
        previous = phrase
        phrase = DETERMINER.sub("", phrase).strip()
    phrase = re.split(r"\b(?:that|which|with|from|filled|containing|used|made|for|to|in|on|without)\b", phrase)[0].strip()
    return phrase


def head_noun(phrase):
    tokens = words(phrase)
    return tokens[-1] if tokens else ""


def split_items(fragment):
    """Split a comma list. A list needs at least two items, or one after an explicit cue."""
    fragment = re.sub(r"\(.*?\)", " ", fragment)
    parts = re.split(r",|;|\band\b|\bplus\b", fragment)
    items = []
    for part in parts:
        phrase = _clean_phrase(part)
        if phrase and len(words(phrase)) <= 6:
            items.append(phrase)
    return list(dict.fromkeys(items))


def parse_problem(problem):
    """Scenario, goal sentence and listed tools from free text. Empty tools means the parse found no list."""
    text = re.sub(r"\s+", " ", str(problem)).strip()
    sentences = SENT.split(text)
    goal = next((s for s in reversed(sentences) if "?" in s), sentences[-1] if sentences else "")
    tools = []
    for sentence in sentences:
        if sentence == goal and "," not in sentence:
            continue
        match = TOOLS_CUE.search(sentence)
        if match:
            found = split_items(sentence[match.end():])
            if len(found) >= 2 or (found and ":" in sentence):
                tools.extend(found)
    if not tools:
        best = max(sentences, key=lambda s: s.count(","), default="")
        if best.count(",") >= 2:
            tools = split_items(best)
    return {"scenario": sentences[0] if sentences else "", "goal": goal, "tools": list(dict.fromkeys(tools))}


def plan_steps(solution):
    text = str(solution).replace("<br>", "\n")
    pieces = [p.strip() for p in STEP.split(text) if p and p.strip()]
    if len(pieces) <= 1:
        pieces = [p.strip() for p in SENT.split(text) if p.strip()]
    return pieces


def _alias_index(limits):
    index = {}
    for key, item in limits.items():
        for alias in item["aliases"]:
            index[alias] = key
    return index


_LIMITS = None
_ALIASES = None


def limits():
    global _LIMITS, _ALIASES
    if _LIMITS is None:
        _LIMITS = load_limits()
        _ALIASES = _alias_index(_LIMITS)
    return _LIMITS


def item_key(phrase):
    """Longest alias contained in the phrase, or None. Limits attach only through this key."""
    limits()
    low = " " + " ".join(words(phrase)) + " "
    hits = [alias for alias in _ALIASES if f" {' '.join(words(alias))} " in low]
    return _ALIASES[max(hits, key=len)] if hits else None


def capabilities(phrase):
    """Declared capability scores for a phrase; a limit record wins, then the head noun, else unknown."""
    key = item_key(phrase)
    if key:
        return dict(limits()[key]["capabilities_assumed"])
    for token in reversed(words(phrase)):
        if token in NOUN_CAPABILITY:
            return dict(NOUN_CAPABILITY[token])
        if token.endswith("s") and token[:-1] in NOUN_CAPABILITY:
            return dict(NOUN_CAPABILITY[token[:-1]])
    return {}


def mentions(tool_phrase, text_words):
    """A tool is mentioned if its head noun appears, allowing a plural."""
    head = head_noun(tool_phrase)
    return bool(head) and (head in text_words or head + "s" in text_words or (head.endswith("s") and head[:-1] in text_words))


def object_mentions(step_words, tools):
    """Known object nouns named in a plan that are not on the tool list: a plan's outside items."""
    listed = {head_noun(t) for t in tools} | {w for t in tools for w in words(t)}
    listed |= {w[:-1] for w in listed if w.endswith("s")} | {w + "s" for w in listed}
    return sorted({w for w in step_words if (w in NOUN_CAPABILITY or (w.endswith("s") and w[:-1] in NOUN_CAPABILITY)) and w not in listed})


def demands_of(step):
    """Demands implied by a step's verbs, in order."""
    out = []
    for word in words(step):
        for candidate in (word, stem(word)):
            if candidate in VERB_DEMAND:
                out.append(VERB_DEMAND[candidate])
                break
    return out
