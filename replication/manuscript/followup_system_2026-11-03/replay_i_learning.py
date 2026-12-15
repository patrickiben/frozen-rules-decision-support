#!/usr/bin/env python3
"""Replay frozen I outcome events into original MetaLearner for read-only diagnosis.
No new outcomes/policies, no modification of original code/data. This is a
conditional-trajectory mechanistic decomposition, not a new confirmation test.
"""
import argparse, collections, hashlib, json, math, pathlib, statistics, sys
P=pathlib.Path(__file__).resolve();ROOT=P.parents[2];OLD=ROOT/'manuscript/full_system_2026-11-03'
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--runtime',required=True);args=ap.parse_args()
    runtime=pathlib.Path(args.runtime).resolve();sys.path.insert(0,str(runtime))
    from macgyver.meta import MetaLearner,learning_context
    from macgyver.hope_lite import HopeLiteMemory,encode
    from macgyver.elastic import ElasticMetaLearner
    settings=json.loads((runtime/'config/hope_lite.json').read_text())
    es=json.loads((runtime/'config/elastic.json').read_text());es.update(adapter_rate=.03,z_min=3.0)
    result={'scope':'Spent I used as development. Conditional replay of recorded outcomes; no counterfactual policy evaluation.',
      'runtime':str(runtime),'sources':{},'histories':[]}
    for name in ['meta.py','hope_lite.py','elastic.py','momentum.py']:
        result['sources'][name]=hashlib.sha256((runtime/'macgyver'/name).read_bytes()).hexdigest()
    histograms=collections.defaultdict(list)
    for family in ['context','drift','null','stress']:
        for seed in range(200000,200032):
            h=json.loads((OLD/'confirmation/full'/f'{family}_{seed}.json').read_text())
            m=MetaLearner(hope_lite=HopeLiteMemory(**settings),elastic=ElasticMetaLearner(**es));m.regression_runner=lambda _:True
            maxerr=0.;opened_at=[];nold=0
            for row in h['episodes']:
                ctx={'domain_cluster':row['domain'],'environment_class':'unknown','user_skill':'general','numeric':{}}
                for opt in row['eligible']:
                    if opt['fallback']:continue
                    a=opt['option_id']; glob=m.adaptive['ranking_bias'].get(a,0);mem=m.hope_lite.predict(a,ctx);el=m.elastic.bias(a,ctx)
                    x=encode(a,ctx,m.hope_lite.input_dim);_,hidden=m.hope_lite._forward(x)
                    intercept=m.hope_lite.bias
                    err=abs(m.ranking_bias(a,ctx)-opt['ranking_bias']);maxerr=max(maxerr,err)
                    for key,val in [('global',glob),('memory',mem),('elastic',el),('memory_intercept',intercept),('raw_sum',glob+mem+el)]:histograms[family,key].append(val)
                if not row['event_id']:continue
                rec={'event_id':row['event_id'],'recommended_plan_id':row['selected'],
                    'feasibility_score':round(row['selected_score']['score'],3) if row['selected_score'] is not None else 0,
                    'intake':{'problem_class':row['domain'],'user_skill_level':'general'}}
                success=row['reported_success'];out={'outcome':('not_attempted' if success is None else 'success' if success else 'failure'),'safety_incident':False}
                status=m.process_outcome(rec,out)
                assert status==row['feedback_status'],(family,seed,row['index'],status,row['feedback_status'])
                if len(m.elastic.adapters)>nold:opened_at.append(row['index']);nold=len(m.elastic.adapters)
            assert maxerr<1e-12,(family,seed,maxerr)
            assert m.adaptive==h['summary']['final']['adaptive'],(family,seed,'adaptive')
            assert {k:v['theta'] for k,v in m.elastic.adapters.items()}==h['summary']['final']['elastic_biases'],(family,seed,'elastic')
            result['histories'].append({'family':family,'seed':seed,'max_bias_replay_error':maxerr,'adapter_opening_episodes':opened_at})
    result['decomposition']={f:{k:{'n':len(v),'mean':statistics.mean(v),'min':min(v),'max':max(v)} for (ff,k),v in histograms.items() if ff==f} for f in ['null','context','drift','stress']}
    # Deterministic intervention: one or ten identical negative updates, selected A.
    A=['temporary_hose_wrap','duct_tape_only_patch','improvised_insulation'];D=['fluid_leak','mechanical_binding','cold_exposure']
    mem=HopeLiteMemory(**settings);c={'domain_cluster':D[0],'environment_class':'unknown','user_skill':'general','numeric':{}}
    result['negative_update_probe']=[]
    for t in range(1,11):
        # Same target mechanics: observed 0, fixed heuristic prior .82, unclipped residual.
        signal=0-(.82+mem.predict(A[0],c));mem.update(A[0],c,signal)
        result['negative_update_probe'].append({'updates':t,'predictions':{d:{a:mem.predict(a,{**c,'domain_cluster':d}) for a in A} for d in D}})
    (P.parent/'I_LEARNING_REPLAY.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'histories':len(result['histories']),'maximum_replay_error':max(x['max_bias_replay_error'] for x in result['histories']),
      'decomposition':result['decomposition'],'first_failure':result['negative_update_probe'][0],
      'tenth_failure':result['negative_update_probe'][-1]},indent=2))
if __name__=='__main__':main()
