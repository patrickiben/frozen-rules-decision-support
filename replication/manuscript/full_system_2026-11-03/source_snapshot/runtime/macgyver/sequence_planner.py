"""Bounded exact search over explicitly approved prerequisite operators.

Operators declare discrete consumption, reusable tools, outputs, duration and
value. Nothing infers physical transformations or approves an operation. A
returned sequence is feasible in this declared bookkeeping model only.
"""
import math

TOLERANCE = 1e-10
MAX_STEPS = 20


def _quantity(value, name):
    if type(value) not in (int,float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and nonnegative")
    return float(value)


def _resources(raw, label):
    if not isinstance(raw, dict):
        raise ValueError(f"{label} must be a resource-to-quantity mapping")
    if any(not isinstance(key,str) or not key for key in raw):
        raise ValueError(f"{label} resource IDs must be nonempty strings")
    return {key:_quantity(value,label+"."+key) for key,value in sorted(raw.items())}


def plan_sequence(steps, resources, time_budget, *, goals=None, max_states=50000):
    """Maximize declared goal value over feasible single-use operator sequences.

    steps contain id, prerequisites, consumes, tools, produces, duration, value,
    exclusive_group and approved. Missing approved is False. Optional goals is
    a set/list of step IDs whose values count (otherwise all declared values
    count). Goals identify rewards, not mandatory constraints. Each ID executes
    once and shared prerequisites are counted once. Tool units must be available
    alongside consumed units and remain available afterward; outputs arrive only
    after execution. Search visits ready-step subsets, so legal ordering matters.
    """
    initial = _resources(resources,"resources")
    budget = _quantity(time_budget,"time_budget")
    if type(max_states) is not int or max_states < 1:
        raise ValueError("max_states must be a positive integer")
    if not isinstance(steps,list) or len(steps)>MAX_STEPS:
        raise ValueError(f"steps must be a list with at most {MAX_STEPS} operators")
    normalized = {}
    for raw in steps:
        if not isinstance(raw,dict):
            raise ValueError("Each operator must be a mapping")
        name = raw.get("id")
        if not isinstance(name,str) or not name or name in normalized:
            raise ValueError("Operator IDs must be nonempty and unique")
        prerequisites = raw.get("prerequisites",[])
        if not isinstance(prerequisites,list) or any(not isinstance(x,str) for x in prerequisites) or len(set(prerequisites))!=len(prerequisites):
            raise ValueError("Prerequisites must be distinct operator IDs")
        approved = raw.get("approved",False)
        if type(approved) is not bool:
            raise ValueError("Operator approved must be boolean")
        group = raw.get("exclusive_group")
        if group is not None and (not isinstance(group,str) or not group):
            raise ValueError("exclusive_group must be a nonempty string or None")
        normalized[name] = {"id":name,"name":raw.get("name",name),"prerequisites":sorted(prerequisites),
            "consumes":_resources(raw.get("consumes",{}),"consumes"),"tools":_resources(raw.get("tools",{}),"tools"),
            "produces":_resources(raw.get("produces",{}),"produces"),"duration":_quantity(raw.get("duration",0),"duration"),
            "value":_quantity(raw.get("value",0),"value"),"exclusive_group":group,"approved":approved,
            "withheld_reason":str(raw.get("withheld_reason") or "Operator was not explicitly approved")}
    ids = sorted(normalized)
    # Reject arithmetic that could overflow later, even when individual inputs
    # are finite. All quantities and durations are nonnegative.
    potential = dict(initial)
    for row in normalized.values():
        for key, amount in row["produces"].items():
            potential[key] = potential.get(key, 0.) + amount
        for key in set(row["consumes"]) | set(row["tools"]):
            _quantity(row["consumes"].get(key, 0.) + row["tools"].get(key, 0.), "combined resource need")
    for amount in potential.values():
        _quantity(amount, "potential resource total")
    _quantity(sum(row["duration"] for row in normalized.values()), "aggregate duration")
    _quantity(sum(row["value"] for row in normalized.values()), "aggregate value")
    for name,row in normalized.items():
        if any(parent not in normalized for parent in row["prerequisites"]):
            raise ValueError(f"Dangling prerequisite in {name}")
    colors = {}
    def visit(name):
        if colors.get(name)==1:raise ValueError("Prerequisite graph contains a cycle")
        if colors.get(name)==2:return
        colors[name]=1
        for parent in normalized[name]["prerequisites"]:visit(parent)
        colors[name]=2
    for name in ids:visit(name)
    if goals is None:
        goal_ids = set(ids)
    else:
        if not isinstance(goals,(list,tuple,set)) or any(not isinstance(x,str) or x not in normalized for x in goals):
            raise ValueError("goals must reference known operator IDs")
        goal_ids = set(goals)
    indices={name:i for i,name in enumerate(ids)}
    masks={name:sum(1<<indices[p] for p in normalized[name]["prerequisites"]) for name in ids}
    # States with the same selected subset have the same resource balance/time.
    # Exploring all ready actions finds a feasible ordering before memoizing it.
    stack=[(0,(),initial,0.,0.,frozenset())]
    seen={0};expanded=0
    best=(0,(),initial,0.,0.,frozenset())
    def better(state, incumbent):
        if abs(state[4]-incumbent[4])>TOLERANCE:return state[4]>incumbent[4]
        if abs(state[3]-incumbent[3])>TOLERANCE:return state[3]<incumbent[3]
        return (tuple(sorted(state[1])),state[1]) < (tuple(sorted(incumbent[1])),incumbent[1])
    # When every approved step adds value and none excludes another, only the
    # complete set can reach this total, so finding it ends the search exactly.
    approved=[name for name in ids if normalized[name]["approved"]]
    independent=all(name in goal_ids and normalized[name]["value"]>0 and not normalized[name]["exclusive_group"] for name in approved)
    attainable=sum(normalized[name]["value"] for name in approved)
    while stack and expanded<max_states:
        if independent and approved and best[4]>=attainable-TOLERANCE:
            stack=[]
            break
        current=stack.pop();expanded+=1
        mask,sequence,balance,elapsed,value,groups=current
        if better(current,best):best=current
        children=[]
        for name in ids:
            bit=1<<indices[name];row=normalized[name]
            if mask&bit or not row["approved"] or masks[name]&mask!=masks[name]:continue
            group=row["exclusive_group"]
            if group and group in groups:continue
            if elapsed+row["duration"]>budget+TOLERANCE:continue
            need={key:row["consumes"].get(key,0)+row["tools"].get(key,0) for key in set(row["consumes"])|set(row["tools"])}
            if any(balance.get(key,0)+TOLERANCE<quantity for key,quantity in need.items()):continue
            newmask=mask|bit
            if newmask in seen:continue
            next_balance=dict(balance)
            for key,quantity in row["consumes"].items():next_balance[key]=max(0.,next_balance.get(key,0)-quantity)
            for key,quantity in row["produces"].items():next_balance[key]=next_balance.get(key,0)+quantity
            next_state=(newmask,sequence+(name,),next_balance,elapsed+row["duration"],value+(row["value"] if name in goal_ids else 0),groups|({group} if group else set()))
            seen.add(newmask);children.append(next_state)
            if better(next_state,best):best=next_state
        stack.extend(reversed(children))
    truncated=bool(stack)
    _,sequence,balance,elapsed,value,groups=best
    selected=set(sequence)
    total_consumed={};total_produced={};trace=[];running=dict(initial)
    for name in sequence:
        row=normalized[name]
        for key,quantity in row["consumes"].items():
            total_consumed[key]=total_consumed.get(key,0)+quantity;running[key]=max(0.,running.get(key,0)-quantity)
        for key,quantity in row["produces"].items():
            total_produced[key]=total_produced.get(key,0)+quantity;running[key]=running.get(key,0)+quantity
        trace.append({**row,"resources_after":dict(sorted(running.items()))})
    unmet=[]
    for name in ids:
        if name in selected:continue
        row=normalized[name];reasons=[]
        if not row["approved"]:reasons.append(row["withheld_reason"])
        missing=[p for p in row["prerequisites"] if p not in selected]
        if missing:reasons.append("Unselected prerequisites: "+", ".join(missing))
        if row["exclusive_group"] and row["exclusive_group"] in groups:reasons.append("A mutually exclusive alternative was selected")
        if elapsed+row["duration"]>budget+TOLERANCE:reasons.append("Exceeds remaining time budget")
        need={key:row["consumes"].get(key,0)+row["tools"].get(key,0) for key in set(row["consumes"])|set(row["tools"])}
        lacking=[key for key,quantity in need.items() if balance.get(key,0)+TOLERANCE<quantity]
        if lacking:reasons.append("Insufficient remaining resources: "+", ".join(sorted(lacking)))
        unmet.append({"id":name,"reasons":reasons or ["Not selected by the value/time/tie objective"],"reason_scope":"at_returned_state"})
    upper=sum(row["value"] for name,row in normalized.items() if row["approved"] and name in goal_ids) if truncated else value
    return {"status":"truncated" if truncated else "optimal","optimal":not truncated,"sequence":list(sequence),
        "steps":trace,"goal_value":value,"achieved_goal_ids":sorted(selected&goal_ids),"requested_goal_ids":sorted(goal_ids),
        "total_duration":elapsed,"time_budget":budget,"resources_consumed":dict(sorted(total_consumed.items())),
        "resources_produced":dict(sorted(total_produced.items())),"resources_remaining":dict(sorted(balance.items())),
        "unmet_steps":unmet,"states_expanded":expanded,"states_discovered":len(seen),"max_states":max_states,
        "value_upper_bound":max(value,upper),"absolute_optimality_gap_bound":max(0.,upper-value),
        "limits":{"max_steps":MAX_STEPS,"numeric_tolerance":TOLERANCE},
        "limitations":["Exact only for this declared discrete operator/resource model when search completes.",
                       "Approved flags are supplied by external evidence/safety checks; the solver grants none.",
                       "Declared outputs are bookkeeping effects, not learned or validated physical transformations.",
                       "A truncated search returns a feasible incumbent and a conservative value upper bound."]}
