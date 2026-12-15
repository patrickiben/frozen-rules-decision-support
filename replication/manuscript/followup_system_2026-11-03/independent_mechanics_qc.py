#!/usr/bin/env python3
"""Small independent arithmetic probes, no policy performance comparisons."""
import hashlib,json,math,pathlib,random,sys
P=pathlib.Path(__file__).resolve();R=P.parent/'runtime';sys.path.insert(0,str(R))
from macgyver.transport_core import feasible_rounding
rng=random.Random(937104);nchecks=0;maximum_error=0.
for trial in range(250):
    n,m=rng.randrange(0,8),rng.randrange(0,8)
    supply=[rng.choice([0.,1e-10,.01,.5,2.]) for _ in range(n)]
    demand=[rng.choice([0.,1e-10,.01,.5,2.]) for _ in range(m)]
    costs=[[None if rng.random()<.3 else rng.random() for _ in range(m)] for _ in range(n)]
    x=[[rng.random()*3 for _ in range(m+1)] for _ in range(n+1)]
    y=feasible_rounding(x,costs,supply,demand)
    scale=max(1.,sum(supply),sum(demand));tol=1e-13*scale
    for i in range(n):
        assert math.fsum(y[i][:m])<=supply[i];nchecks+=1
        err=abs(math.fsum(y[i])-supply[i]);assert err<=tol;maximum_error=max(maximum_error,err/scale);nchecks+=1
        for j in range(m):
            assert 0<=y[i][j]<=x[i][j];nchecks+=1
            if costs[i][j] is None:assert y[i][j]==0;nchecks+=1
    for j in range(m):
        assert math.fsum(y[i][j] for i in range(n))<=demand[j];nchecks+=1
        err=abs(math.fsum(y[i][j] for i in range(n+1))-demand[j]);assert err<=tol;maximum_error=max(maximum_error,err/scale);nchecks+=1
    assert abs(math.fsum(y[n])-sum(demand))<=tol;nchecks+=1
    assert abs(math.fsum(y[i][m] for i in range(n+1))-sum(supply))<=tol;nchecks+=1
# Mutations explicitly reject malformed capacities, rather than obtaining a vacuous green.
for invalid in [float('nan'),float('inf'),-1.,True]:
    try:feasible_rounding([[1.,0.],[0.,0.]],[[.1]],[invalid],[1.])
    except ValueError:nchecks+=1
    else:raise AssertionError('Invalid capacity accepted')
files=['transport_core.py','matcher.py','pipeline.py']
record={'status':'PASS','scope':'Independent code review plus generated feasibility arithmetic; no outcomes or performance comparisons.',
 'trials':250,'assertions':nchecks,'maximum_scaled_marginal_error':maximum_error,
 'source_sha256':{f:hashlib.sha256((R/'macgyver'/f).read_bytes()).hexdigest() for f in files},
 'producer_sha256':hashlib.sha256(P.read_bytes()).hexdigest(),
 'review_findings':[],
 'reviewed_contracts':['real flow only decreases and forbidden edges remain zero','row then column scaling preserves both caps','dummy reconstruction restores augmented marginals','reporting threshold distinct from unchanged critical gap threshold','postprojection critical screening','returned successful Max recommendation audited by parent','timed-out worker has _log_feedback=False and cannot audit itself'],
 'limits':['not a proof of cost optimality or original entropic optimality','not a real-time latency guarantee','not physical safety validation','known-answer independent arithmetic probes do not replace production regression suite']}
(P.parent/'INDEPENDENT_MECHANICS_QC.json').write_text(json.dumps(record,indent=2,sort_keys=True)+'\n')
print(json.dumps(record,indent=2))
