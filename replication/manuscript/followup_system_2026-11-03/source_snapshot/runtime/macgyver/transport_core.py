"""L4: entropic optimal transport between item supply and task demand. Off unless its flag is on.

Sinkhorn iterations (Cuturi, 2013) over declared supplies, demands and costs, with a MISSING row: demand routed
there is a gap. Conservative rounding makes the approximate coupling feasible before it is used: real rows and
columns are capped, then dummy edges are reconstructed. This is neither an exact cost optimizer nor the exact
entropic optimum. An absent capability is a forbidden edge, never a high cost. A bounded refinement loop gives the
design's computational depth: if a safety-critical demand is left unmet, its missing cost rises and the plan is
solved again, at most `max_iterations` times. Only the non-safety costs can be learned from demonstrated allocations,
as offsets in the learner's bounded allow-list; thermal, pressure and electrical costs stay fixed. Safety vetoes stay
outside this module.
"""
import math

EPSILON = 0.05
ITERATIONS = 5000
TOLERANCE = 1e-3
GAP_MASS = 0.05
REPORT_MASS_REL_TOL = 1e-12
MAX_REFINEMENT = 5
RESIDUAL_TARGET = 0.30
WEIGHT_NAMES = ("capability_gap", "thermal", "pressure", "electrical", "uncertainty")
DEFAULT_WEIGHTS = {name: 1.0 for name in WEIGHT_NAMES}
LEARNABLE_WEIGHTS = ("capability_gap", "uncertainty")


def _validate_problem(costs, supplies, demands):
    """Reject malformed capacities rather than assigning mass outside their model."""
    if len(costs) != len(supplies) or any(len(row) != len(demands) for row in costs):
        raise ValueError("Transport cost dimensions do not match supply and demand")
    values = list(supplies) + list(demands)
    if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("Transport masses must be finite and nonnegative")
    if any(c is not None and (type(c) not in (int, float) or not math.isfinite(c) or c < 0)
           for row in costs for c in row):
        raise ValueError("Transport costs must be finite and nonnegative, or None")
    try:
        total = math.fsum(values)
    except OverflowError as exc:
        raise ValueError("Total transport mass must be finite") from exc
    if not math.isfinite(total):
        raise ValueError("Total transport mass must be finite")


def feasible_rounding(plan, costs, supplies, demands):
    """Conservatively cap real flow and rebuild the augmented coupling.

    Row scaling enforces supply caps; subsequent column scaling only reduces
    those flows and enforces demand caps. No forbidden edge is created. Slack
    is unused supply, MISSING is unmet demand, and MISSING-to-slack equals total
    real flow, so both augmented marginals hold to floating-point roundoff.
    This operation can increase gaps; callers must screen the returned plan.
    """
    _validate_problem(costs, supplies, demands)
    rows, columns = len(supplies), len(demands)
    if len(plan) != rows + 1 or any(len(row) != columns + 1 for row in plan):
        raise ValueError("Augmented coupling has the wrong dimensions")
    if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0
           for row in plan for v in row):
        raise ValueError("Coupling masses must be finite and nonnegative")
    real = [[0.0 if costs[i][j] is None else float(plan[i][j])
             for j in range(columns)] for i in range(rows)]

    def cap(values, limit):
        total = math.fsum(values)
        if total <= limit:
            return values
        if not limit:
            return [0.0] * len(values)
        # Round the scale downward so multiplication does not leave an overdraw
        # of a few ulps when a capacity is exactly saturated.
        scale = math.nextafter(limit / total, 0.0)
        result = [v * scale for v in values]
        while math.fsum(result) > limit:
            scale = math.nextafter(scale, 0.0)
            result = [v * scale for v in values]
        return result

    real = [cap(row, supplies[i]) for i, row in enumerate(real)]
    for j in range(columns):
        values = cap([real[i][j] for i in range(rows)], demands[j])
        for i, value in enumerate(values):
            real[i][j] = value
    row_used = [math.fsum(row) for row in real]
    column_used = [math.fsum(real[i][j] for i in range(rows)) for j in range(columns)]
    rounded = [row + [max(0.0, supplies[i] - row_used[i])] for i, row in enumerate(real)]
    rounded.append([max(0.0, demands[j] - column_used[j]) for j in range(columns)]
                   + [math.fsum(row_used)])
    return rounded


def sinkhorn(costs, supplies, demands, missing, epsilon=EPSILON, iterations=ITERATIONS, tolerance=TOLERANCE):
    """costs[i][j] is None for a forbidden edge. Adds a MISSING row and a slack column so total mass balances.

    Iteration stops at the declared residual tolerance; conservative rounding
    then enforces capacity and demand caps independently of that tolerance.
    """
    _validate_problem(costs, supplies, demands)
    if len(missing) != len(demands) or any(type(m) not in (int, float) or not math.isfinite(m) or m < 0 for m in missing):
        raise ValueError("Missing costs must be finite, nonnegative and match demand")
    if type(epsilon) not in (int, float) or not math.isfinite(epsilon) or epsilon <= 0:
        raise ValueError("Entropic epsilon must be positive and finite")
    if type(iterations) is not int or iterations < 1:
        raise ValueError("Iteration count must be a positive integer")
    if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("Iteration tolerance must be finite and nonnegative")
    rows, columns = len(supplies), len(demands)
    if not math.fsum(supplies) or not math.fsum(demands):
        return feasible_rounding([[0.0] * (columns + 1) for _ in range(rows + 1)], costs, supplies, demands)
    table = [[math.inf if c is None else float(c) for c in row] + [0.0] for row in costs]
    table.append([float(m) for m in missing] + [0.0])
    row_mass = [float(s) for s in supplies] + [math.fsum(demands)]
    column_mass = [float(d) for d in demands] + [math.fsum(supplies)]
    log_kernel = [[(-c / epsilon if c != math.inf else None) for c in row] for row in table]
    if any(v is not None and not math.isfinite(v) for row in log_kernel for v in row):
        raise ValueError("Cost-to-epsilon ratio exceeds the finite numeric range")
    log_u = [0.0 if mass > 0 else -math.inf for mass in row_mass]
    log_v = [0.0 if mass > 0 else -math.inf for mass in column_mass]
    def soft(values):
        values = [v for v in values if v is not None]
        if not values:
            return -math.inf
        top = max(values)
        if top == -math.inf:
            return top
        return top + math.log(sum(math.exp(v - top) for v in values))
    for _ in range(iterations):
        for i in range(rows + 1):
            if row_mass[i] > 0:
                log_u[i] = math.log(row_mass[i]) - soft([None if log_kernel[i][j] is None else log_kernel[i][j] + log_v[j] for j in range(columns + 1)])
        for j in range(columns + 1):
            if column_mass[j] > 0:
                log_v[j] = math.log(column_mass[j]) - soft([None if log_kernel[i][j] is None else log_kernel[i][j] + log_u[i] for i in range(rows + 1)])
        worst = max((abs(math.exp(log_u[i] + soft([None if log_kernel[i][j] is None else log_kernel[i][j] + log_v[j] for j in range(columns + 1)])) - row_mass[i]) for i in range(rows + 1) if row_mass[i] > 0), default=0.0)
        if worst <= tolerance * sum(row_mass):
            break
    plan = [[0.0 if (log_kernel[i][j] is None or row_mass[i] <= 0 or column_mass[j] <= 0) else math.exp(log_kernel[i][j] + log_u[i] + log_v[j]) for j in range(columns + 1)] for i in range(rows + 1)]
    return feasible_rounding(plan, costs, supplies, demands)


def solve(costs, supplies, demands, critical, base_missing=2.0, epsilon=EPSILON, max_iterations=MAX_REFINEMENT):
    """Returns plan, per-demand missing mass, normalized residual and how many passes ran."""
    if len(critical) != len(demands) or any(type(flag) is not bool for flag in critical):
        raise ValueError("Critical flags must be boolean and match demand")
    if type(max_iterations) is not int or max_iterations < 1:
        raise ValueError("Refinement count must be a positive integer")
    missing = [base_missing * (2.0 if flag else 1.0) for flag in critical]
    columns = len(demands)
    total = math.fsum(demands)
    best = None
    for iteration in range(1, max_iterations + 1):
        plan = sinkhorn(costs, supplies, demands, missing, epsilon)
        unmet = [plan[len(supplies)][j] for j in range(columns)]
        assigned_cost = sum(plan[i][j] * costs[i][j] for i in range(len(supplies)) for j in range(columns) if costs[i][j] is not None and plan[i][j] > 0)
        residual = (assigned_cost + 2.0 * sum(unmet)) / total if total else 0.0
        critical_unmet = sum(u for u, flag in zip(unmet, critical) if flag)
        if best is None or (critical_unmet, residual) < (best["critical_unmet"], best["residual"]):
            best = {"plan": plan, "unmet": unmet, "residual": residual, "critical_unmet": critical_unmet}
        best["iterations"] = iteration
        if residual < RESIDUAL_TARGET or critical_unmet <= GAP_MASS:
            break
        missing = [m * (2.0 if flag and u > GAP_MASS else 1.0) for m, flag, u in zip(missing, critical, unmet)]
    return best


def allocation_loss(plan, target, supplies_count, demands_count):
    """The design's allocation loss: absolute disagreement with a demonstrated plan."""
    return sum(abs(plan[i][j] - target[i][j]) for i in range(supplies_count + 1) for j in range(demands_count))


def weight_step(plan, target, edge_features, weights, rate=.05):
    """One inverse-transport step: raise a term's weight when the model used edges the demonstration avoided on that term."""
    new = dict(weights)
    for name in weights:
        direction = 0.0
        for (i, j), values in edge_features.items():
            direction += (plan[i][j] - target[i][j]) * values.get(name, 0.0)
        new[name] = weights[name] + rate * direction
    return new
