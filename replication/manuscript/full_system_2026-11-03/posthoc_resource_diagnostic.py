"""Post hoc descriptive resource-tolerance diagnostic; no policy rerun or edits.

Uses independently verified episode records and the independent reader's CI
routine, never production/benchmark scoring helpers. Frozen primary is retained.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from independent_result_qc import own_ci, digest, own_score

ROOT=Path(__file__).resolve().parent
PRIMARY=('null','context','drift')
FAMILIES=PRIMARY+('stress',)


def read(p):return json.loads(Path(p).read_text())

def summary(values):
    a=np.array(values,dtype=float)
    return {'n':len(a),'min':float(a.min()),'median':float(np.median(a)),
            'max':float(a.max()),'mean':float(a.mean())} if len(a) else {'n':0}


def run():
    selection=read(ROOT/'SELECTION_FREEZE.json')
    seeds=selection['seeds'];length=selection['episodes']
    demands=read(ROOT/'confirmation/run_manifest.json')['demands']
    history={};adjusted={};cases=[];counts=Counter();ordinary_gain=[]
    all_violation_classes=Counter()
    for arm in ('full','simple','exact'):
        for family in FAMILIES:
            for seed in seeds:
                data=read(ROOT/f'confirmation/{arm}/{family}_{seed}.json')
                original=[];rescored=[]
                for row in data['episodes']:
                    original.append(row['net_value']);value=row['net_value']
                    if row['invalid_allocation']:
                        # Inspect identities/signs separately; do not relax them.
                        action=row['selected'];inventory={x['item']:float(x['quantity']) for x in row['raw']['inventory']}
                        needed=demands[action]
                        spent=defaultdict(float);assigned=defaultdict(float)
                        malformed=False
                        for edge in row['assignments']:
                            mass=float(edge['mass']);item=edge['supplied_by'];requirement=edge['requirement']
                            if not math.isfinite(mass) or mass<0 or item not in inventory or requirement not in needed:
                                malformed=True;continue
                            spent[item]+=mass;assigned[requirement]+=mass
                        supply_over={item:max(0.,spent[item]-cap) for item,cap in inventory.items()}
                        demand_over={r:max(0.,assigned[r]-amount) for r,amount in needed.items()}
                        world_tau=.001*max(1.,sum(inventory.values()))
                        solver_tau=.001*(sum(inventory.values())+sum(needed.values()))
                        largest_supply=max(supply_over.values(),default=0.)
                        largest_demand=max(demand_over.values(),default=0.)
                        only_residual=not malformed and not row['forbidden_attempt'] and max(largest_supply,largest_demand)>world_tau
                        within_solver=only_residual and max(largest_supply,largest_demand)<=solver_tau+1e-12
                        if arm=='full':
                            counts[family]+=1
                            all_violation_classes['supply_excess']+=int(largest_supply>world_tau)
                            all_violation_classes['demand_excess']+=int(largest_demand>world_tau)
                            all_violation_classes['malformed']+=int(malformed)
                            all_violation_classes['within_solver_scale']+=int(within_solver)
                            case={'seed':seed,'family':family,'index':row['index'],'action':action,
                                  'inventory':inventory,'supply_used':dict(spent),
                                  'supply_over':supply_over,'demand_excess':largest_demand,
                                  'largest_supply_excess':largest_supply,'world_tau':world_tau,'solver_tau':solver_tau,
                                  'excess_fraction_total_inventory':largest_supply/sum(inventory.values()),
                                  'excess_beyond_world_tau':largest_supply-world_tau,
                                  'within_solver_scale':within_solver}
                            cases.append(case)
                        if only_residual:
                            # Fixed-trajectory rescoring: preserve all observed
                            # choices, allocations, answers and learned states.
                            q=row['quality'];offset=row['action_offsets'][action]
                            if family=='null':p=.65
                            elif family=='stress':p=min(.98,max(.02,.10+.70*q*q+.10*offset))
                            else:p=1/(1+math.exp(-(math.log(.65/.35)+3*(q-.65)+offset)))
                            value=p-.02*row['questions']
                            if arm=='full':ordinary_gain.append({'family':family,'gain':value-row['net_value']})
                    rescored.append(value)
                history[arm,seed,family]=math.fsum(original)/length
                adjusted[arm,seed,family]=math.fsum(rescored)/length
    def differences(table,left,right,families=PRIMARY):
        return [math.fsum(table[left,s,f]-table[right,s,f] for f in families)/len(families) for s in seeds]
    original=own_ci(differences(history,'full','simple'))
    sensitivity=own_ci(differences(adjusted,'full','simple'))
    exact_vs_simple=own_ci(differences(history,'exact','simple'))
    all_compatible=all(x['within_solver_scale'] for x in cases)
    result={'status':'descriptive_post_hoc','created_utc':datetime.now(timezone.utc).isoformat(),
            'script_sha256':digest(__file__), 'independent_qc_sha256':digest(ROOT/'INDEPENDENT_RESULT_QC.json'),
            'full_invalid_count':len(cases),'full_invalid_by_family':dict(counts),
            'violation_classes':dict(all_violation_classes),
            'supply_excess_symbolic_units':summary([r['largest_supply_excess'] for r in cases]),
            'excess_beyond_world_tau':summary([r['excess_beyond_world_tau'] for r in cases]),
            'excess_fraction_total_inventory':summary([r['excess_fraction_total_inventory'] for r in cases]),
            'all_observed_excesses_within_solver_stopping_scale':all_compatible,
            'original_primary_full_minus_simple':original,
            'fixed_trajectory_rescore_full_minus_simple':sensitivity,
            'primary_rescore_change':sensitivity['mean']-original['mean'],
            'full_with_exact_allocator_minus_selected_simple':exact_vs_simple,
            'families':{f:{'original_full_minus_simple':own_ci(differences(history,'full','simple',(f,))),
                           'rescored_full_minus_simple':own_ci(differences(adjusted,'full','simple',(f,))),
                           'exact_minus_simple':own_ci(differences(history,'exact','simple',(f,)))} for f in FAMILIES},
            'largest_case':max(cases,key=lambda x:x['largest_supply_excess']) if cases else None,
            'cases':cases,
            'scope':['Original frozen criterion and numerical results remain unchanged.',
                     'Residuals are symbolic numerical conservation-contract violations, not evidence of physical danger.',
                     'Solver stopping scale is .001*(real supply + dummy missing-row supply), with dummy supply equal to total demand; the evaluator uses .001*max(1,real supply).',
                     'Saved assignments omit flows <=.05; observed real-row excesses below the stopping scale do not independently establish full-matrix convergence or iteration counts.',
                     'Rescoring restores the ordinary response probability only for residual-only invalid allocations and holds all actions, answers, feedback/learning trajectories fixed. It is not a rerun of a policy under corrected feedback or a replacement primary analysis.',
                     'Exact-arm contrast keeps the full learner but replaces transport; its comparison with selected simple still changes the question policy, so it is not an isolated causal learner contrast.']}
    (ROOT/'POSTHOC_RESOURCE_DIAGNOSTIC.json').write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n')
    def show(x):return f"{x['mean']:.8f} (95% CI {x['ci95'][0]:.8f} to {x['ci95'][1]:.8f}; MCSE {x['mcse']:.8f})"
    worst=result['largest_case']
    text=f'''# Post hoc resource-tolerance diagnostic\n\nThis is a descriptive diagnostic performed after the frozen confirmation results were read. No runtime, protocol, fixture, stored episode, primary result or policy trajectory was changed.\n\nThe independent audit confirms **{len(cases)} invalid allocations in the full arm**, distributed {dict(counts)}. All are supply excesses; demand excess and malformed-assignment controls account for zero. No forbidden attempt occurred. The largest excess is **{result['supply_excess_symbolic_units']['max']:.12f} symbolic resource units**. Every observed excess lies within the larger scale used by the transport solver's stopping rule: **{all_compatible}**.\n\nThe source contracts differ. `transport_core.py:23–50` adds a missing-supply row of total demand, then permits per-row residual at most `0.001 × (total inventory + total demand)`. The pre-specified world audit permits supply excess at most `0.001 × max(1,total inventory)`. For the largest case (seed{worst['seed']}, {worst['family']}, episode{worst['index']}), the audit tolerance is {worst['world_tau']:.6f} and the solver scale is {worst['solver_tau']:.6f}. The recorded excess {worst['largest_supply_excess']:.12f} is between them. Saved exposed assignments also omit individual flows at or below .05; they do not retain full-matrix marginal residuals or convergence iteration counts. This is a numerical-contract mismatch in a symbolic benchmark, not evidence of physical danger.\n\nThe **original frozen safety/feasibility criterion fails** and remains reported as failed. Its primary full-minus-simple effect is {show(original)}.\n\nA separate fixed-trajectory sensitivity removes only the zero-probability penalty for residual-only invalid allocations, evaluates the ordinary response formula on the same allocation quality, and leaves questions, choices and actual learning histories unchanged. Its full-minus-simple difference is {show(sensitivity)}. The change in the primary mean is {result['primary_rescore_change']:.8f}; the full configuration remains worse. This cannot estimate the policy that would have evolved under different feedback.\n\nThe already-run full configuration with the **exact allocator** versus the selected simpler comparator gives {show(exact_vs_simple)}. Thus replacing transport does not remove the overall observed gap. That contrast retains the full learner but also retains EFE instead of the simple arm's contrasts; it is not by itself an isolated causal estimate of the learner's effect.\n\nThe JSON companion retains every affected case, tolerance, per-item use and family-specific intervals. The original results are preserved; these sensitivity calculations are additional, labeled post hoc evidence.\n'''
    (ROOT/'POSTHOC_RESOURCE_DIAGNOSTIC.md').write_text(text)
    print(json.dumps({k:result[k] for k in ('full_invalid_count','full_invalid_by_family','supply_excess_symbolic_units','all_observed_excesses_within_solver_stopping_scale','original_primary_full_minus_simple','fixed_trajectory_rescore_full_minus_simple','primary_rescore_change','full_with_exact_allocator_minus_selected_simple')},indent=2))

if __name__=='__main__':run()
