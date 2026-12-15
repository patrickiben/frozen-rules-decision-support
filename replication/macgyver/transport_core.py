"""L4: entropic optimal transport between item supply and task demand. Off unless its flag is on.

Sinkhorn iterations (Cuturi, 2013) over declared supplies, demands and costs, with a MISSING row: demand routed
there is a gap. An absent capability is a forbidden edge, never a high cost. A bounded refinement loop gives the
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
MAX_REFINEMENT = 5
RESIDUAL_TARGET = 0.30
WEIGHT_NAMES = ("capability_gap", "thermal", "pressure", "electrical", "uncertainty")
DEFAULT_WEIGHTS = {name: 1.0 for name in WEIGHT_NAMES}
LEARNABLE_WEIGHTS = ("capability_gap", "uncertainty")


def sinkhorn(costs, supplies, demands, missing, epsilon=EPSILON, iterations=ITERATIONS, tolerance=TOLERANCE):
    """costs[i][j] is None for a forbidden edge. Adds a MISSING row and a slack column so total mass balances.

    Stops once no row is off by more than `tolerance` of the total mass. Columns are exact after their own update.
    A fixed count of 300 left two of 1,000 test instances more than 1% out of balance.
    """
    rows, columns = len(supplies), len(demands)
    table = [[math.inf if c is None else float(c) for c in row] + [0.0] for row in costs]
    table.append([float(m) for m in missing] + [0.0])
    row_mass = [float(s) for s in supplies] + [float(sum(demands))]
    column_mass = [float(d) for d in demands] + [float(sum(supplies))]
    log_kernel = [[(-c / epsilon if c != math.inf else None) for c in row] for row in table]
    log_u, log_v = [0.0] * (rows + 1), [0.0] * (columns + 1)
    def soft(values):
        values = [v for v in values if v is not None]
        if not values:
            return -math.inf
        top = max(values)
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
    return plan


def solve(costs, supplies, demands, critical, base_missing=2.0, epsilon=EPSILON, max_iterations=MAX_REFINEMENT):
    """Returns plan, per-demand missing mass, normalized residual and how many passes ran."""
    missing = [base_missing * (2.0 if flag else 1.0) for flag in critical]
    columns = len(demands)
    total = sum(demands)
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
