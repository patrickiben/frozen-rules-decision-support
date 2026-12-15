"""Lexicographic capacitated allocation by residual min-cost flow.

The objective is: minimize safety-critical unmet mass, then all unmet mass,
then real assignment cost. Missing edges are forbidden, not expensive supplies.
This is a finite linear allocation model, not entropic optimal transport and not
an assertion that heuristic capacities or capability costs are physical units.
"""
import math

TOLERANCE = 1e-10
MAX_NODES = 130
MAX_EDGES = 4096


def _number(value, label):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{label} must be a finite nonnegative number")
    return float(value)


def _add(a, b):
    return (a[0]+b[0], a[1]+b[1], a[2]+b[2])


def _less(a, b):
    if b is None:
        return True
    if a[:2] != b[:2]:
        return a[:2] < b[:2]
    return a[2] < b[2]-TOLERANCE


def allocate_resources(supplies, demands, costs):
    """Return a globally optimized flow for the declared finite model.

    supplies: [{id, capacity}]; demands: [{id, amount, safety_critical}].
    costs maps (supply_id, demand_id) to a finite nonnegative per-unit cost.
    Every absent cost edge is unavailable. Input order does not break ties.
    Floating-point arithmetic uses a declared 1e-10 residual tolerance.
    """
    def rows(raw, field):
        if not isinstance(raw, (list, tuple)):
            raise ValueError("Supplies and demands must be lists of mappings")
        out = {}
        for row in raw:
            if not isinstance(row, dict):
                raise ValueError("Every supply and demand must be a mapping")
            name = row.get("id")
            if not isinstance(name, str) or not name or name in out:
                raise ValueError("Resource and demand IDs must be nonempty and unique")
            value = _number(row.get(field), field)
            out[name] = {**row, field: value}
        return out
    supply = rows(supplies, "capacity")
    demand = rows(demands, "amount")
    if not isinstance(costs, dict):
        raise ValueError("Costs must be a mapping of supply/demand pairs")
    for row in demand.values():
        if type(row.get("safety_critical", False)) is not bool:
            raise ValueError("safety_critical must be boolean")
    if len(supply)+len(demand)+2 > MAX_NODES or len(costs) > MAX_EDGES:
        raise ValueError("Allocation model exceeds explicit node/edge limits")
    clean_costs = {}
    for key, value in costs.items():
        if not isinstance(key, tuple) or len(key) != 2 or key[0] not in supply or key[1] not in demand:
            raise ValueError("Cost edge references an unknown supply or demand")
        clean_costs[key] = _number(value, "assignment cost")
    requested = sum(row["amount"] for row in demand.values())
    total_supply = sum(row["capacity"] for row in supply.values())
    total_edge_cost = sum(clean_costs.values())
    if not all(math.isfinite(value) for value in (requested, total_supply, total_edge_cost,
                                                min(requested, total_supply)*total_edge_cost)):
        raise ValueError("Allocation aggregate exceeds finite numeric bounds")
    supply_ids, demand_ids = sorted(supply), sorted(demand)
    count = len(supply_ids)+len(demand_ids)+2
    source, sink = 0, count-1
    sn = {name: i+1 for i, name in enumerate(supply_ids)}
    dn = {name: len(sn)+i+1 for i, name in enumerate(demand_ids)}
    graph = [[] for _ in range(count)]
    tracked = {}
    gaps = {}
    def edge(start, end, capacity, cost):
        forward = [end, len(graph[end]), capacity, cost, capacity]
        backward = [start, len(graph[start]), 0., tuple(-x for x in cost), 0.]
        graph[start].append(forward);graph[end].append(backward)
        return forward
    for name in supply_ids:
        edge(source, sn[name], supply[name]["capacity"], (0, 0, 0.))
    for (sid, did), cost in sorted(clean_costs.items()):
        tracked[(sid, did)] = edge(sn[sid], dn[did], min(supply[sid]["capacity"], demand[did]["amount"]), (0, 0, cost))
    for name in demand_ids:
        amount = demand[name]["amount"]
        gaps[name] = edge(source, dn[name], amount, (int(demand[name].get("safety_critical", False)), 1, 0.))
        edge(dn[name], sink, amount, (0, 0, 0.))
    flow, iterations = 0., 0
    while requested-flow > TOLERANCE:
        distances = [None]*count;previous = [None]*count
        distances[source] = (0, 0, 0.)
        for _ in range(count-1):
            changed = False
            for start in range(count):
                if distances[start] is None:
                    continue
                for index, arc in enumerate(graph[start]):
                    if arc[2] <= TOLERANCE:
                        continue
                    candidate = _add(distances[start], arc[3])
                    if _less(candidate, distances[arc[0]]):
                        distances[arc[0]] = candidate
                        previous[arc[0]] = (start, index)
                        changed = True
            if not changed:
                break
        if previous[sink] is None:
            raise RuntimeError("Allocation residual network could not route explicit unmet demand")
        amount, node, route = requested-flow, sink, []
        while node != source:
            if previous[node] is None or len(route) >= count:
                raise RuntimeError("Invalid residual augmenting path")
            start, index = previous[node]
            route.append((start, index));amount = min(amount, graph[start][index][2]);node = start
        for start, index in route:
            arc = graph[start][index]
            arc[2] -= amount
            graph[arc[0]][arc[1]][2] += amount
        flow += amount;iterations += 1
        if iterations > (len(clean_costs)+len(demand)+len(supply)+1)*count:
            raise RuntimeError("Allocation convergence guard exceeded; no partial result returned")
    assignments = []
    for (sid, did), arc in sorted(tracked.items()):
        amount = arc[4]-arc[2]
        if amount > TOLERANCE:
            assignments.append({"supply_id":sid,"demand_id":did,"amount":amount,"cost":clean_costs[(sid,did)]})
    unmet = [{"demand_id":name,"amount":arc[4]-arc[2],"safety_critical":demand[name].get("safety_critical",False)}
             for name, arc in sorted(gaps.items()) if arc[4]-arc[2] > TOLERANCE]
    objective = {"critical_unmet":sum(row["amount"] for row in unmet if row["safety_critical"]),
                 "total_unmet":sum(row["amount"] for row in unmet),
                 "assignment_cost":sum(row["amount"]*row["cost"] for row in assignments)}
    return {"status":"optimal","method":"lexicographic_min_cost_flow","assignments":assignments,"unmet":unmet,
            "objective":objective,"iterations":iterations,"numerical_tolerance":TOLERANCE,
            "objective_order":["critical_unmet","total_unmet","assignment_cost"],
            "limits":{"max_nodes":MAX_NODES,"max_edges":MAX_EDGES}}
