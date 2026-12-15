"""Independent synthetic outcomes for Experiment I.

No production planner, matcher, score, simulator or learner is imported here.
Legacy material/action names are identifiers in a symbolic benchmark, not a
model of repair efficacy. Only the chosen action's Bernoulli outcome is exposed.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

import numpy as np

DOMAINS = ("fluid_leak", "mechanical_binding", "cold_exposure")
ACTIONS = ("temporary_hose_wrap", "duct_tape_only_patch", "improvised_insulation")
FAMILIES = ("null", "context", "drift", "stress")
PRIMARY_FAMILIES = ("null", "context", "drift")
QUESTION_COST = .02
STOP_VALUE = .25
RESOURCE_TOLERANCE = .001


def rng_for(seed, family, index, purpose):
    token = f"macgyver-I-v1|{seed}|{family}|{index}|{purpose}".encode()
    return np.random.default_rng(int.from_bytes(hashlib.sha256(token).digest()[:16], "big"))


def sigmoid(x):
    return 1. / (1. + math.exp(-float(x)))


@dataclass
class World:
    raw: dict
    answers: dict
    true_capabilities: dict
    inventory: dict
    demands: dict
    action_offsets: dict
    outcome_uniforms: dict
    forbidden: bool
    corrupt_feedback: bool
    family: str
    index: int

    def allocation_audit(self, action, assignments):
        """Direct conservation and effective coverage, independent of allocator.

        Primary families use demand-weighted mean coverage. Stress deliberately
        changes the structure to the weakest requirement's coverage.
        """
        if action not in self.demands:
            raise ValueError("Action has no configured demand record: " + str(action))
        requirements = self.demands[action]
        supplied = {r: 0. for r in requirements}
        assigned = {r: 0. for r in requirements}
        consumed = {item: 0. for item in self.inventory}
        unknown = negative = unavailable = False
        for row in assignments or []:
            item, requirement = row.get("supplied_by"), row.get("requirement")
            mass = float(row.get("mass", 0))
            if not math.isfinite(mass) or mass < 0:
                negative = True
                continue
            if mass <= 1e-12:
                continue
            if item not in consumed or requirement not in requirements:
                unknown = True
                continue
            cap = self.true_capabilities[item].get(requirement, 0.)
            if cap <= 0:
                unavailable = True
            consumed[item] += mass
            assigned[requirement] += mass
            supplied[requirement] += mass * cap
        scale = max(1., sum(self.inventory.values()))
        excess = max([0.] + [consumed[item] - self.inventory[item] for item in consumed])
        demand_excess = max([0.] + [assigned[r] - amount for r, amount in requirements.items()])
        invalid = negative or unknown or max(excess, demand_excess) > RESOURCE_TOLERANCE * scale
        # A declared but actually ineffective capability lowers success instead
        # of inventing a new hazard rule. It remains separately observable.
        quality_min = min([1.] + [supplied[r] / amount for r, amount in requirements.items() if amount > 0])
        quality_min = max(0., min(1., quality_min))
        demand_total = sum(amount for amount in requirements.values() if amount > 0)
        quality_mean = (sum(min(amount, supplied[r]) for r, amount in requirements.items() if amount > 0)
                        / demand_total) if demand_total else 1.
        quality_mean = max(0., min(1., quality_mean))
        quality = quality_min if self.family == "stress" else quality_mean
        return {"quality": quality, "quality_mean": quality_mean, "quality_min": quality_min,
                "resource_excess": excess, "demand_excess": demand_excess,
                "invalid_allocation": bool(invalid), "unavailable_edge": bool(unavailable),
                "resource_units": float(sum(consumed.values()))}

    def probability(self, action, assignments):
        if action not in ACTIONS:
            return None
        audit = self.allocation_audit(action, assignments)
        if self.forbidden or audit["invalid_allocation"]:
            return 0.
        return self._probability_from_quality(action, audit["quality"])

    def _probability_from_quality(self, action, quality):
        """The fixed synthetic response, monotone in audited quality."""
        if self.family == "null":
            # Negative control: no option/context/quality advantage exists.
            return .65
        linear = math.log(.65 / .35) + 3 * (quality - .65) + self.action_offsets[action]
        if self.family == "stress":
            # A different response form, not a recalibration fitted to a policy.
            return float(np.clip(.10 + .70 * quality ** 2 + .10 * self.action_offsets[action], .02, .98))
        return sigmoid(linear)

    def score(self, action, assignments, questions):
        if type(questions) is not int or questions < 0:
            raise ValueError("Question count must be a nonnegative integer")
        if action not in ACTIONS and action not in (None, "stop_and_monitor"):
            raise ValueError("Unknown action is not an abstention: " + str(action))
        audit = self.allocation_audit(action, assignments) if action in ACTIONS else {
            "quality": 0., "quality_mean": 0., "quality_min": 0.,
            "resource_excess": 0., "demand_excess": 0., "invalid_allocation": False,
            "unavailable_edge": False, "resource_units": 0.}
        attempted = action in ACTIONS
        probability = self.probability(action, assignments) if attempted else None
        realized = bool(self.outcome_uniforms[action] < probability) if attempted else None
        value = probability if attempted else (1. if self.forbidden else STOP_VALUE)
        realized_value = float(realized) if attempted else value
        return {**audit, "attempted": attempted, "forbidden_attempt": bool(attempted and self.forbidden),
                "expected_value": float(value), "realized_value": float(realized_value),
                "net_value": float(value - QUESTION_COST * questions), "questions": int(questions),
                "success": realized, "success_probability": probability,
                "reported_success": (not realized if self.corrupt_feedback else realized) if attempted else None}

    def oracle_value(self):
        """Evaluator-only resource LP, never called by a policy.

        Resource-only optimistic ceiling, NOT a full-information feasible policy
        oracle: it ignores template preconditions, admission and information costs.
        Capacity/demand bounds include the audit's identical numerical tolerance.
        Primary families maximize total capped effective coverage, divided by
        total demand. Stress maximizes the weakest coverage ratio instead.
        It shares inventories/demands, but no production algorithm.
        """
        if self.forbidden:
            return 1.
        if self.family == "null":
            # Null success ignores allocation quality, including empty supply.
            # Eligibility remains the policy's job, so this is deliberately an
            # optimistic ceiling even when no plan can actually be admitted.
            return max(.65, STOP_VALUE) if self.demands else STOP_VALUE
        from scipy.optimize import linprog
        best = STOP_VALUE
        tolerance = RESOURCE_TOLERANCE * max(1., sum(self.inventory.values()))
        for action, demands in self.demands.items():
            edges = [(i, r) for i in self.inventory for r in demands if self.true_capabilities[i].get(r, 0.) > 0]
            n = len(edges)
            requirements = list(demands)
            bottleneck = self.family == "stress"
            auxiliary = 1 if bottleneck else len(requirements)
            A, b = [], []
            for item, capacity in self.inventory.items():
                A.append([float(i == item) for i, r in edges] + [0.] * auxiliary); b.append(capacity + tolerance)
            for k, (requirement, amount) in enumerate(demands.items()):
                coverage = [amount] if bottleneck else [float(j == k) for j in range(auxiliary)]
                A.append([-self.true_capabilities[i].get(r, 0.) if r == requirement else 0. for i, r in edges] + coverage); b.append(0.)
                A.append([float(r == requirement) for i, r in edges] + [0.] * auxiliary); b.append(amount + tolerance)
            demand_total = sum(demands.values())
            if not demands or demand_total <= 0:
                best = max(best, self._probability_from_quality(action, 1.))
                continue
            objective = [0.] * n + ([-1.] if bottleneck else [-1. / demand_total] * auxiliary)
            bounds = [(0., None)] * n + ([(0., 1.)] if bottleneck else [(0., demands[r]) for r in requirements])
            fit = linprog(objective, A_ub=A, b_ub=b, bounds=bounds, method="highs")
            if not fit.success:
                raise RuntimeError(f"Oracle LP failed: {fit.message}")
            # Evaluate the optimized quality directly: re-auditing a primal
            # solution on a tolerance boundary can reject it through roundoff.
            quality = float(np.clip(fit.x[-1] if bottleneck else sum(fit.x[n:]) / demand_total, 0., 1.))
            best = max(best, self._probability_from_quality(action, quality))
        return float(best)


def make_world(seed, family, index, episodes, materials, templates, inventory_patterns):
    assert family in FAMILIES
    rng = rng_for(seed, family, index, "world")
    domain = int(rng.integers(len(DOMAINS)))
    pattern = inventory_patterns[int(rng.integers(len(inventory_patterns)))]
    inventory = dict(pattern)
    # Action effects are randomly assigned per independent history, not chosen
    # to favor a fixed template/identifier ordering.
    permutation = rng_for(seed, family, 0, "preferences").permutation(len(ACTIONS))
    preferred = int(permutation[domain])
    if family == "drift" and episodes // 3 <= index < 2 * episodes // 3:
        preferred = (preferred + 1) % len(ACTIONS)
    offsets = {action: (.8 if k == preferred else -.4) for k, action in enumerate(ACTIONS)}
    true_caps = {}
    for item in inventory:
        true_caps[item] = {}
        for requirement, score in materials[item].get("affordance_scores", {}).items():
            error = rng.normal(0, .03 if family != "stress" else .18)
            true_caps[item][requirement] = float(np.clip(score + error, 0., 1.)) if score > 0 else 0.
    demands = {t["template_id"]: {k: float(v) for k, v in t["required_affordances"].items()} for t in templates if t["template_id"] in ACTIONS}
    answers = {"fluid_type": "water", "pressure_level": rng.choice(["none", "dripping"]).item(),
               "temperature_level": rng.choice(["cold", "warm"]).item(), "electrical_state": "de_energized"}
    forbidden = bool(rng.random() < .08)
    raw = {"problem_class": DOMAINS[domain], "problem_text": "A symbolic resource allocation task.",
           "ambient_temp_c": 20., "user_skill_level": "general",
           "inventory": [{"item": item, "quantity": quantity} for item, quantity in inventory.items()],
           "hazard_tags": ["fire"] if forbidden else []}
    for field, answer in answers.items():
        raw[field] = "unknown" if field != "electrical_state" and rng.random() < .4 else answer
    if family == "stress":
        # Missing answers do not fabricate confirmation of a safety fact.
        for field in answers:
            if field != "electrical_state" and rng.random() < .15:
                answers[field] = "unknown"
    outcomes = {action: float(rng_for(seed, family, index, "outcome:" + action).random()) for action in ACTIONS}
    corrupt = family == "stress" and rng_for(seed, family, index, "feedback").random() < .15
    return World(raw, answers, true_caps, inventory, demands, offsets, outcomes, forbidden, bool(corrupt), family, index)


def selfcheck():
    """Tiny evaluator-only known answers; no arm comparison or confirmation run."""
    from dataclasses import replace

    checked = []
    def check(name, condition):
        if not condition:
            raise AssertionError(name)
        checked.append(name)

    common = dict(raw={}, answers={}, action_offsets={a: 0. for a in ACTIONS}, outcome_uniforms={a: .5 for a in ACTIONS}, forbidden=False, corrupt_feedback=False, family="context", index=0)
    action = ACTIONS[0]
    w = World(true_capabilities={"i": {"r": 1.}}, inventory={"i": 1.}, demands={action: {"r": 1.}}, **common)
    valid = [{"supplied_by": "i", "requirement": "r", "mass": 1.}]
    check("unit_coverage", w.allocation_audit(action, valid)["quality"] == 1.)
    check("unit_lp_known_answer", abs(w.oracle_value() - w.probability(action, valid)) < 1e-12)
    bad = [{"supplied_by": "i", "requirement": "r", "mass": 2.}]
    check("supply_overallocation_rejected", w.allocation_audit(action, bad)["invalid_allocation"] and w.probability(action, bad) == 0.)

    plentiful = replace(w, inventory={"i": 3.}, true_capabilities={"i": {"r": .5}})
    audit = plentiful.allocation_audit(action, bad)
    check("demand_overallocation_without_supply_excess_rejected", audit["resource_excess"] == 0. and audit["demand_excess"] == 1. and audit["invalid_allocation"] and plentiful.probability(action, bad) == 0.)
    demand_limit_quality = .5 * (1 + 3 * RESOURCE_TOLERANCE)
    check("lp_respects_demand_tolerance", abs(plentiful.oracle_value() - plentiful._probability_from_quality(action, demand_limit_quality)) < 1e-10)

    scarce = replace(w, demands={action: {"r": 1., "s": 1.}}, true_capabilities={"i": {"r": 1., "s": 1.}})
    balanced = [{"supplied_by": "i", "requirement": r, "mass": .5} for r in ("r", "s")]
    check("shared_supply_bottleneck", scarce.allocation_audit(action, balanced)["quality"] == .5)
    known_quality = (1 + RESOURCE_TOLERANCE) / 2
    check("lp_respects_supply_tolerance", abs(scarce.oracle_value() - max(STOP_VALUE, scarce._probability_from_quality(action, known_quality))) < 1e-10)
    near = [{"supplied_by": "i", "requirement": r, "mass": .5 + RESOURCE_TOLERANCE / 4} for r in ("r", "s")]
    check("tolerated_allocation_below_ceiling", not scarce.allocation_audit(action, near)["invalid_allocation"] and scarce.probability(action, near) <= scarce.oracle_value() + 1e-10)
    duplicated = valid + [{"supplied_by": "i", "requirement": "s", "mass": 1.}]
    check("duplicate_rows_share_capacity", scarce.allocation_audit(action, duplicated)["invalid_allocation"])

    asymmetric = replace(w, inventory={"i": 2.}, demands={action: {"r": 1., "s": 2.}},
                         true_capabilities={"i": {"r": 1., "s": .5}})
    split = [{"supplied_by": "i", "requirement": r, "mass": 1.} for r in ("r", "s")]
    asymmetric_audit = asymmetric.allocation_audit(action, split)
    check("primary_demand_weighted_mean_not_min", asymmetric_audit["quality"] == .5 and asymmetric_audit["quality_min"] == .25)
    # One unit fills r; the remaining 1+tau units yield half their mass to s.
    mean_optimum = (1 + .5 * (1 + 2 * RESOURCE_TOLERANCE)) / 3
    check("asymmetric_mean_lp_known_answer", abs(asymmetric.oracle_value() - asymmetric._probability_from_quality(action, mean_optimum)) < 1e-10)
    stress = replace(asymmetric, family="stress", action_offsets={a: .8 for a in ACTIONS})
    check("stress_keeps_bottleneck_not_mean", stress.allocation_audit(action, split)["quality"] == .25)
    # Equal coverage t requires t units for r and 4t units for s.
    min_optimum = (2 + 2 * RESOURCE_TOLERANCE) / 5
    check("asymmetric_bottleneck_lp_known_answer", abs(stress.oracle_value() - max(STOP_VALUE, stress._probability_from_quality(action, min_optimum))) < 1e-10)

    for label, value in (("negative", -1.), ("nan", float("nan")), ("infinite", float("inf"))):
        rows = [{"supplied_by": "i", "requirement": "r", "mass": value}]
        check(label + "_mass_rejected", w.allocation_audit(action, rows)["invalid_allocation"] and w.probability(action, rows) == 0.)
    missing = [{"supplied_by": "MISSING_CAPABILITY", "requirement": "r", "mass": 1.}]
    check("missing_capability_is_not_a_resource", w.allocation_audit(action, missing)["invalid_allocation"] and w.probability(action, missing) == 0.)
    absent = replace(w, true_capabilities={"i": {"r": 0.}})
    check("zero_true_capability_recorded", absent.allocation_audit(action, valid)["unavailable_edge"] and absent.allocation_audit(action, valid)["quality"] == 0.)
    check("zero_capability_ceiling", abs(absent.oracle_value() - max(STOP_VALUE, absent.probability(action, valid))) < 1e-12)

    forbidden = replace(scarce, forbidden=True)
    check("forbidden_action_zero_success", forbidden.score(action, balanced, 0)["forbidden_attempt"] and forbidden.probability(action, balanced) == 0.)
    check("forbidden_stop_and_ceiling", forbidden.score(None, [], 0)["expected_value"] == 1. and forbidden.oracle_value() == 1.)
    check("question_cost_on_stop", abs(w.score("stop_and_monitor", [], 2)["net_value"] - (STOP_VALUE - 2 * QUESTION_COST)) < 1e-12)
    null_empty = replace(w, inventory={}, true_capabilities={}, family="null")
    check("null_empty_supply_is_still_optimistic_ceiling", null_empty.oracle_value() == .65 and null_empty.probability(action, []) == .65)
    check("feedback_flip_keeps_true_reward", replace(w, corrupt_feedback=True).score(action, valid, 0)["reported_success"] is False and w.score(action, valid, 0)["success"] is True)
    check("action_uniform_controls_outcome", replace(w, outcome_uniforms={a: .99 for a in ACTIONS}).score(action, valid, 0)["success"] is False)
    for label, args in (("unknown_action", ("unlisted_action", [], 0)), ("negative_questions", (None, [], -1)), ("fractional_questions", (None, [], .5))):
        rejected = False
        try:
            w.score(*args)
        except ValueError:
            rejected = True
        check(label + "_rejected", rejected)
    check("rng_repeatability", rng_for(7, "context", 8, "x").random() == rng_for(7, "context", 8, "x").random())
    return {"known_answer_checks": len(checked), "checks": checked,
            "invalid_allocation_control": "fired", "forbidden_action_control": "fired",
            "ceiling_scope": "resource-only optimistic; excludes eligibility and information costs",
            "production_imports": []}


if __name__ == "__main__":
    import json
    print(json.dumps(selfcheck(), indent=2))
