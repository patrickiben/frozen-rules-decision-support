"""L4: entropic optimal transport with forbidden edges and a MISSING node, and the exact comparator.

Supply is the listed items, demand is what the plan's steps require. An edge with
no declared capability, or past a material limit, is forbidden rather than expensive.
"""
import math

from macgyver.allocation import allocate_resources
from macgyver.solvers import text as T
from macgyver.solvers.logistic import score as linear

NAME = "L4 optimal transport"
KEY = "ot"
EXACT_KEY = "exact"
MISSING_COST = 1.0
EPSILON = 0.05
ITERATIONS = 200
MIN_CAPABILITY = 0.05


def cost(capability, named_in_step):
    """Lower for a capable item, and lower again where the plan itself names the item for that step."""
    return max(0.0, 1.0 - capability - (0.1 if named_in_step else 0.0))


def build(problem, solution, parsed=None, forbidden=()):
    parsed = parsed or T.parse_problem(problem)
    tools = parsed["tools"]
    demands, named = [], []
    for step in T.plan_steps(solution):
        step_words = set(T.words(step))
        for demand in T.demands_of(step):
            demands.append(demand)
            named.append({i for i, t in enumerate(tools) if T.mentions(t, step_words)})
    caps = [T.capabilities(t) for t in tools]
    matrix = [[None if (caps[i].get(d, 0.0) < MIN_CAPABILITY or (tools[i], d) in forbidden or tools[i] in forbidden)
               else cost(caps[i].get(d, 0.0), i in named[j]) for j, d in enumerate(demands)] for i in range(len(tools))]
    return tools, demands, matrix


def sinkhorn(matrix, demands, supply_mass=2.0, epsilon=EPSILON, iterations=ITERATIONS):
    """Balanced Sinkhorn after adding a MISSING row and a slack column. Returns plan and leftover error."""
    n, m = len(matrix), len(demands)
    costs = [[(math.inf if c is None else c) for c in row] + [0.0] for row in matrix]
    costs.append([MISSING_COST] * m + [0.0])
    supply = [supply_mass] * n + [float(m)]
    demand = [1.0] * m + [sum(supply) - m]
    kernel = [[0.0 if c == math.inf else math.exp(-c / epsilon) for c in row] for row in costs]
    u, v = [1.0] * (n + 1), [1.0] * (m + 1)
    for _ in range(iterations):
        for i in range(n + 1):
            u[i] = supply[i] / max(sum(kernel[i][j] * v[j] for j in range(m + 1)), 1e-300)
        for j in range(m + 1):
            v[j] = demand[j] / max(sum(u[i] * kernel[i][j] for i in range(n + 1)), 1e-300)
    plan = [[u[i] * kernel[i][j] * v[j] for j in range(m + 1)] for i in range(n + 1)]
    error = sum(abs(sum(plan[i]) - supply[i]) for i in range(n + 1))
    return plan, costs, error


def entropic(problem, solution, parsed=None, forbidden=()):
    tools, demands, matrix = build(problem, solution, parsed, forbidden)
    if not demands or not tools:
        return None
    plan, costs, error = sinkhorn(matrix, demands)
    m = len(demands)
    total = sum(plan[i][j] * costs[i][j] for i in range(len(tools)) for j in range(m) if plan[i][j] > 0)
    unmet = [plan[len(tools)][j] for j in range(m)]
    gaps = sorted({demands[j] for j in range(m) if unmet[j] > 0.5})
    assignments = {}
    for j, demand in enumerate(demands):
        best = max(range(len(tools)), key=lambda i: plan[i][j])
        if plan[best][j] > 0.25:
            assignments.setdefault(demand, tools[best])
    return {"transport_cost": total / m, "unmet_mass": sum(unmet) / m, "gaps": gaps, "assignments": assignments,
            "tools_touched": sum(1 for i in range(len(tools)) if sum(plan[i][:m]) > 0.25) / len(tools),
            "n_demands": min(m, 20) / 20, "feasibility_error": error}


def exact(problem, solution, parsed=None, forbidden=()):
    """The existing exact allocator over the same demands and costs."""
    tools, demands, matrix = build(problem, solution, parsed, forbidden)
    if not demands or not tools:
        return None
    supplies = [{"id": f"s{i}", "capacity": 2.0} for i in range(len(tools))]
    wanted = [{"id": f"d{j}", "amount": 1.0} for j in range(len(demands))]
    costs = {(f"s{i}", f"d{j}"): matrix[i][j] for i in range(len(tools)) for j in range(len(demands)) if matrix[i][j] is not None}
    result = allocate_resources(supplies, wanted, costs)
    unmet = result["objective"]["total_unmet"] / len(demands)
    total = result["objective"]["assignment_cost"] / len(demands)
    touched = len({row["supply_id"] for row in result["assignments"]}) / len(tools)
    return {"transport_cost": total, "unmet_mass": unmet, "gaps": [], "assignments": {}, "tools_touched": touched,
            "n_demands": min(len(demands), 20) / 20, "feasibility_error": 0.0}


def features(result, problem, solution, parsed=None):
    parsed = parsed or T.parse_problem(problem)
    outside = T.object_mentions(set(T.words(solution)), parsed["tools"])
    return {"transport_cost": result["transport_cost"], "unmet_mass": result["unmet_mass"], "tools_touched": result["tools_touched"],
            "n_demands": result["n_demands"], "outside_items": min(len(outside), 6) / 6}


def vote(problem, solution, params, parsed=None, forbidden=()):
    result = entropic(problem, solution, parsed, forbidden)
    if result is None:
        return {"solver": KEY, "abstain": True, "p": None, "reason": "No item list or no stated actions to match."}
    gaps = ", ".join(g.replace("_", " ") for g in result["gaps"]) or "none"
    reason = f"Transport cost {result['transport_cost']:.2f}; unmet demand {result['unmet_mass']:.0%}; gaps: {gaps}."
    return {"solver": KEY, "abstain": False, "p": linear(params, features(result, problem, solution, parsed)), "reason": reason,
            "gaps": result["gaps"], "assignments": result["assignments"]}


def exact_vote(problem, solution, params, parsed=None, forbidden=()):
    result = exact(problem, solution, parsed, forbidden)
    if result is None:
        return {"solver": EXACT_KEY, "abstain": True, "p": None, "reason": "No item list or no stated actions to match."}
    return {"solver": EXACT_KEY, "abstain": False, "p": linear(params, features(result, problem, solution, parsed)),
            "reason": f"Exact allocation cost {result['transport_cost']:.2f}; unmet {result['unmet_mass']:.0%}."}
