import math
from typing import Any, Dict, List
from macgyver.allocation import allocate_resources
from macgyver.transport_core import GAP_MASS, REPORT_MASS_REL_TOL, solve as transport_solve
from macgyver.schemas import Gap, IntakeState, MatchResult, Option, Assignment


class ResourceMatcher:
    """Resource-demand matching with an explicit shared-capacity model.

    greedy retains the comparison baseline. exact_min_cost uses lexicographic
    residual flow to minimize critical gaps, all gaps, then mismatch cost.
    These capacities/costs remain declared heuristic modeling assumptions.
    """

    def __init__(self, materials: Dict[str, Any], substitutions: Dict[str, List[str]], mode: str = "greedy"):
        self.materials = materials
        self.substitutions = substitutions
        self.cost_weights, self.ledger = None, None  # Set only on the Max view.
        if mode not in ("greedy", "exact_min_cost", "sinkhorn"):
            raise ValueError("Matcher mode must be greedy, exact_min_cost or sinkhorn")
        self.mode = mode

    def _exact_match(self, option, state):
        supply_map = {}
        for inv in state.inventory:
            quantity = inv.quantity
            if type(quantity) not in (int, float) or not math.isfinite(quantity) or quantity < 0:
                raise ValueError("Inventory quantity must be finite and nonnegative")
            if inv.item in self.materials and quantity > 0:
                supply_map[inv.item] = supply_map.get(inv.item, 0.) + quantity
        demand_map = {}
        for task in option.required_task_demands:
            if type(task.weight) not in (int, float) or not math.isfinite(task.weight) or task.weight < 0:
                raise ValueError("Demand weight must be finite and nonnegative")
            if type(task.safety_critical) is not bool:
                raise ValueError("Demand safety flag must be boolean")
            key = (task.requirement, task.safety_critical)
            demand_map[key] = demand_map.get(key, 0.) + task.weight
        details = {f"demand_{i}": (key[0], key[1], amount) for i, (key, amount) in enumerate(sorted(demand_map.items()))}
        supplies = [{"id": name, "capacity": capacity} for name, capacity in sorted(supply_map.items())]
        demands = [{"id": name, "amount": detail[2], "safety_critical": detail[1]} for name, detail in details.items()]
        costs = {}
        for supply in supplies:
            material = self.materials[supply["id"]]
            for demand_id, (requirement, _, _) in details.items():
                capability = material.get("affordance_scores", {}).get(requirement, 0.)
                if type(capability) not in (int, float) or not math.isfinite(capability) or not 0 <= capability <= 1:
                    raise ValueError("Capability scores must be finite values between zero and one")
                if capability == 0:
                    continue  # No edge exists for an unavailable capability.
                costs[(supply["id"], demand_id)] = self._cost({"name": supply["id"], "material": material}, requirement, state)
        result = allocate_resources(supplies, demands, costs)
        assignments = [Assignment(requirement=details[row["demand_id"]][0], supplied_by=row["supply_id"],
                       mass=row["amount"], cost=row["cost"], warning="high_mismatch_cost" if row["cost"] > .75 else None)
                       for row in result["assignments"]]
        gaps = [Gap(requirement=details[row["demand_id"]][0], unmet_mass=row["amount"],
                    safety_critical=row["safety_critical"], substitutions=list(self.substitutions.get(details[row["demand_id"]][0], [])))
                for row in result["unmet"]]
        amount = sum(row["amount"] for row in demands)
        normalized = (result["objective"]["assignment_cost"] + 2*result["objective"]["total_unmet"])/amount if amount else 0.
        return MatchResult(mode="exact_min_cost", total_cost=normalized, match_quality=max(0., min(1., 1-normalized)),
                           assignments=assignments, gaps=gaps, has_safety_critical_gap=any(g.safety_critical for g in gaps))

    def _transport_match(self, option, state):
        """Feasibly rounded entropic transport over the declared capacities and costs."""
        supply_map = {}
        for inv in state.inventory:
            if type(inv.quantity) not in (int, float) or not math.isfinite(inv.quantity) or inv.quantity < 0:
                raise ValueError("Inventory quantity must be finite and nonnegative")
            if inv.item in self.materials and inv.quantity > 0:
                supply_map[inv.item] = supply_map.get(inv.item, 0.) + inv.quantity
        demand_map = {}
        for task in option.required_task_demands:
            if type(task.weight) not in (int, float) or not math.isfinite(task.weight) or task.weight < 0:
                raise ValueError("Demand weight must be finite and nonnegative")
            if type(task.safety_critical) is not bool:
                raise ValueError("Demand safety flag must be boolean")
            key = (task.requirement, task.safety_critical)
            demand_map[key] = demand_map.get(key, 0.) + task.weight
        if not demand_map:
            return MatchResult(mode="sinkhorn", total_cost=0.0, match_quality=1.0)
        names, keys = sorted(supply_map), sorted(demand_map)
        costs = []
        for name in names:
            material = self.materials[name]
            row = []
            for requirement, _ in keys:
                capability = material.get("affordance_scores", {}).get(requirement, 0.)
                if type(capability) not in (int, float) or not math.isfinite(capability) or not 0 <= capability <= 1:
                    raise ValueError("Capability scores must be finite values between zero and one")
                row.append(None if capability <= 0 else self._cost({"name": name, "material": material}, requirement, state))
            costs.append(row)
        result = transport_solve(costs, [supply_map[n] for n in names], [demand_map[k] for k in keys], [k[1] for k in keys])
        if self.ledger is not None:
            self.ledger.record("L4_transport", "transport_cost", result["residual"])
        assignments, gaps = [], []
        # Report the coupling, including small real edges used by constraints.
        # The legacy .05 critical-gap admission threshold remains separate from
        # this numerical reporting tolerance; it is not a physical safety limit.
        report_tolerance = REPORT_MASS_REL_TOL * max(1.0, math.fsum(supply_map.values()), math.fsum(demand_map.values()))
        for i, name in enumerate(names):
            for j, (requirement, _) in enumerate(keys):
                mass = result["plan"][i][j]
                if mass > report_tolerance and costs[i][j] is not None:
                    assignments.append(Assignment(requirement=requirement, supplied_by=name, mass=mass, cost=costs[i][j], warning="high_mismatch_cost" if costs[i][j] > .75 else None))
        for j, (requirement, flag) in enumerate(keys):
            if result["unmet"][j] > report_tolerance:
                gaps.append(Gap(requirement=requirement, unmet_mass=result["unmet"][j], safety_critical=flag, substitutions=list(self.substitutions.get(requirement, []))))
        return MatchResult(mode="sinkhorn", total_cost=result["residual"], match_quality=max(0., min(1., 1 - result["residual"])), assignments=assignments, gaps=gaps,
                           has_safety_critical_gap=any(g.safety_critical and g.unmet_mass > GAP_MASS for g in gaps), iterations=result["iterations"])

    def match(self, option: Option, state: IntakeState) -> MatchResult:
        """Match within one shared inventory-capacity budget per option."""
        if self.mode == "sinkhorn":
            return self._transport_match(option, state)
        if self.mode == "exact_min_cost":
            return self._exact_match(option, state)
        demands = [(d.requirement, d.weight, d.safety_critical) for d in option.required_task_demands]

        if not demands:
            return MatchResult(
                mode=self.mode,
                total_cost=0.0,
                match_quality=1.0,
                assignments=[],
                gaps=[],
                has_safety_critical_gap=False,
            )

        # Build supply list from inventory
        supplies = []
        for inv in state.inventory:
            mat = self.materials.get(inv.item)
            if not mat:
                continue
            supplies.append({
                "name": inv.item,
                "capacity": float(inv.quantity) * 1.0,
                "material": mat,
            })

        # Gap capacity must cover the full requested amount, never overflow into
        # an unavailable material just because an arbitrary dummy cap was reached.
        supplies.append({"name": "MISSING_CAPABILITY", "capacity": sum(w for _, w, _ in demands), "material": None})

        total_demand = sum(w for _, w, _ in demands)
        assignments: List[Assignment] = []
        gaps: List[Gap] = []
        weighted_cost = 0.0
        has_safety_critical_gap = False

        # Sort demands: safety-critical first, then higher weight
        demands.sort(key=lambda x: (not x[2], -x[1]))

        for req, weight, safety_critical in demands:
            remaining = weight

            # Compute cost for each supply
            scored = []
            for sup in supplies:
                if sup["material"] is not None and sup["material"].get("affordance_scores", {}).get(req, 0) <= 0:
                    continue
                cost = self._cost(sup, req, state)
                scored.append((cost, sup))

            scored.sort(key=lambda x: x[0])

            for cost, sup in scored:
                if remaining <= 1e-9:
                    break
                if sup["capacity"] <= 1e-9:
                    continue

                take = min(remaining, sup["capacity"])
                sup["capacity"] -= take
                remaining -= take
                weighted_cost += take * cost

                if sup["name"] == "MISSING_CAPABILITY":
                    subs = self.substitutions.get(req, [])
                    gaps.append(Gap(
                        requirement=req,
                        unmet_mass=float(take),
                        safety_critical=safety_critical,
                        substitutions=subs,
                    ))
                    if safety_critical:
                        has_safety_critical_gap = True
                else:
                    warning = None
                    if cost > 0.75:
                        warning = "high_mismatch_cost"
                    assignments.append(Assignment(
                        requirement=req,
                        supplied_by=sup["name"],
                        mass=float(take),
                        cost=float(cost),
                        warning=warning,
                    ))

            if remaining > 1e-9:
                subs = self.substitutions.get(req, [])
                gaps.append(Gap(
                    requirement=req,
                    unmet_mass=float(remaining),
                    safety_critical=safety_critical,
                    substitutions=subs,
                ))
                if safety_critical:
                    has_safety_critical_gap = True

        normalized_cost = weighted_cost / total_demand if total_demand > 0 else 0.0
        match_quality = max(0.0, min(1.0, 1.0 - normalized_cost))

        return MatchResult(
            mode=self.mode,
            total_cost=float(normalized_cost),
            match_quality=float(match_quality),
            assignments=assignments,
            gaps=gaps,
            has_safety_critical_gap=has_safety_critical_gap,
        )

    def _cost(self, supply: Dict[str, Any], requirement: str, state: IntakeState) -> float:
        """Compute cost of assigning a supply to a requirement."""
        if supply["name"] == "MISSING_CAPABILITY":
            return 2.0

        mat = supply["material"]
        affordance_scores = mat.get("affordance_scores", {})
        capability = float(affordance_scores.get(requirement, 0.0))
        if capability <= 0:
            return 3.0  # An absent affordance is a gap, never a supplied capability.
        base_cost = 1.0 - capability

        props = mat.get("properties", {})
        confidence = mat.get("confidence", "medium")

        # Thermal penalty
        thermal_penalty = 0.0
        if requirement in ["heat_resistance", "thermal_barrier"]:
            required_temp = self._required_temp(state)
            limit = props.get("thermal_tolerance_c")
            if limit is not None and float(limit) < required_temp:
                thermal_penalty = 1.0

        # Pressure penalty
        pressure_penalty = 0.0
        if requirement in ["pressure_resistance", "seal_low_pressure", "seal_medium_pressure"]:
            required_pressure = self._required_pressure(state)
            limit = props.get("pressure_tolerance_psi")
            if limit is not None and float(limit) < required_pressure:
                pressure_penalty = 1.0

        # Electrical penalty
        electrical_penalty = 0.0
        if requirement == "non_conductive" and self._electrical_hazard(state):
            if props.get("conductive") is True:
                electrical_penalty = 2.0

        # Flammability penalty
        flammability_penalty = 0.0
        if "fire" in state.environment.hazard_tags and props.get("flammable") is True:
            flammability_penalty = 0.8

        # Uncertainty penalty
        uncertainty_penalty = 0.0
        if confidence == "low":
            uncertainty_penalty = 0.3
        elif confidence == "medium":
            uncertainty_penalty = 0.1

        weights = self.cost_weights or {}
        return float(base_cost * weights.get("capability_gap", 1.0) + thermal_penalty + pressure_penalty + electrical_penalty + flammability_penalty + uncertainty_penalty * weights.get("uncertainty", 1.0))

    def _required_temp(self, state: IntakeState) -> float:
        """Estimate required temperature tolerance."""
        t = state.system_state.temperature_level.value
        if t == "hot":
            return 95.0
        if t == "warm":
            return 50.0
        if t == "cold":
            return 20.0
        return 80.0  # conservative unknown

    def _required_pressure(self, state: IntakeState) -> float:
        """Estimate required pressure tolerance."""
        p = state.system_state.pressure_level.value
        if p == "spraying":
            return 35.0
        if p == "dripping":
            return 15.0
        if p == "none":
            return 0.0
        return 25.0  # conservative unknown

    def _electrical_hazard(self, state: IntakeState) -> bool:
        """Unknown electricity is conservative only in an electrical context."""
        electrical = state.system_state.electrical_state.value
        context = state.problem_class in ("electrical", "wiring_damage", "spark", "shock") or "electrical" in state.environment.hazard_tags
        return electrical == "energized" or (context and electrical != "de_energized")
