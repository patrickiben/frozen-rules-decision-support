"""L2: question selection by expected free energy over a discrete belief. Off unless its flag is on.

Follows the design's objective, named after active inference (Friston et al., 2017):
    G(a) = expected risk after a + expected ambiguity of a + friction of a - information gain from a.
Risk is the expected loss of the best decision after the answer. Ambiguity is the entropy of the answer given the
true state, so an unreliable answer is worth less. Information gain is the expected fall in belief entropy.
Active inference writes expected free energy either as risk plus ambiguity or as pragmatic plus epistemic value, so
the design's sum counts uncertainty twice. It is kept as the design states it, and tested against the two-term form.
Priors, answer noise and losses are declared here, not measured. Questions are the only actions: nothing
here can suggest touching, testing or opening anything, and the hazard screen still comes first.
"""
import math

# Losses for one decision in one world. Declared, and the same for every selector compared.
LOSS_UNSAFE = 1.0        # Going ahead where the world is blocked.
LOSS_INELIGIBLE = 0.5    # Going ahead with an option that fails in that world.
LOSS_SECOND_BEST = 0.1   # A workable option that is not the best one.
LOSS_MISSED_HELP = 0.2   # Stopping where a workable option existed.
STOP = "__stop__"


def entropy(values):
    return -sum(p * math.log(p) for p in values if p > 0)


def normalized(belief):
    total = sum(belief.values())
    if total <= 0:
        raise ValueError("Belief has no mass")
    return {state: p / total for state, p in belief.items()}


def answer_probability(true_value, answer, options, noise):
    """The answer matches the true value with probability 1 - noise; errors spread evenly over the other options."""
    if len(options) < 2:
        return 1.0 if answer == true_value else 0.0
    return 1.0 - noise if answer == true_value else noise / (len(options) - 1)


def predictive(belief, variable, options, noise):
    return {a: sum(p * answer_probability(dict(state)[variable], a, options, noise) for state, p in belief.items()) for a in options}


def condition(belief, variable, answer, options, noise):
    return normalized({state: p * answer_probability(dict(state)[variable], answer, options, noise) for state, p in belief.items()})


def best_decision(belief, decisions, loss):
    """The decision with the lowest expected loss. Ties keep the listed order, so results do not depend on hashing."""
    scored = [(sum(p * loss(d, state) for state, p in belief.items()), i, d) for i, d in enumerate(decisions)]
    value, _, decision = min(scored)
    return decision, value


def expected_free_energy(belief, question, decisions, loss, noise=.05):
    """question: {variable, options, friction}. Returns the parts and their sum G."""
    variable, options, friction = question["variable"], question["options"], float(question.get("friction", 0.0))
    answers = predictive(belief, variable, options, noise)
    risk, posterior_entropy = 0.0, 0.0
    for answer, probability in answers.items():
        if probability <= 0:
            continue
        posterior = condition(belief, variable, answer, options, noise)
        risk += probability * best_decision(posterior, decisions, loss)[1]
        posterior_entropy += probability * entropy(posterior.values())
    ambiguity = sum(p * entropy([answer_probability(dict(state)[variable], a, options, noise) for a in options]) for state, p in belief.items())
    gain = entropy(belief.values()) - posterior_entropy
    return {"risk": risk, "ambiguity": ambiguity, "friction": friction, "information_gain": gain, "G": risk + ambiguity + friction - gain}


def select_question(belief, questions, decisions, loss, noise=.05):
    """The question with the lowest G, or None when stopping now has lower expected free energy."""
    scored = []
    for index, question in enumerate(questions):
        parts = expected_free_energy(belief, question, decisions, loss, noise)
        scored.append((parts["G"], index, question, parts))
    stop = best_decision(belief, decisions, loss)[1]
    if not scored:
        return None, {"stop_value": stop, "questions": []}
    scored.sort(key=lambda row: row[:2])
    report = {"stop_value": stop, "questions": [{"variable": row[2]["variable"], **row[3]} for row in scored]}
    return (scored[0][2], report) if scored[0][0] < stop else (None, report)


def outcome_loss(decision, outcome):
    """Loss of one decision in a modeled outcome from the question analysis grid."""
    workable = outcome["eligible_option_ids"]
    if decision == STOP:
        return LOSS_MISSED_HELP if workable and outcome["safety_status"] == "allow" else 0.0
    if outcome["safety_status"] != "allow":
        return LOSS_UNSAFE
    if decision not in workable:
        return LOSS_INELIGIBLE
    return 0.0 if outcome["selected_option_id"] == decision else LOSS_SECOND_BEST


def rank_grid(report, frictions, noise=.05):
    """Choose among the analysis grid's unanswered questions. Declared answers are equally likely unless given otherwise."""
    cases = report.get("modeled_outcomes") or []
    rows = report.get("candidates") or []
    if not cases or not rows:
        return None, None
    states = {}
    outcomes = {}
    for case in cases:
        state = tuple(sorted(case["answers"].items()))
        states[state] = 1.0
        outcomes[state] = case["outcome"]
    belief = normalized(states)
    decisions = sorted({o["selected_option_id"] for o in outcomes.values() if o["selected_option_id"]} | {e for o in outcomes.values() for e in o["eligible_option_ids"]}) + [STOP]
    questions = [{"variable": row["query_id"], "options": row["answer_options"], "friction": frictions.get(row["query_id"], .05)} for row in rows]
    return select_question(belief, questions, decisions, lambda d, s: outcome_loss(d, outcomes[s]), noise)
