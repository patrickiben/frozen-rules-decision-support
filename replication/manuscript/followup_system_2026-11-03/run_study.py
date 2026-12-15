"""Experiment J: prospective follow-up to the spent Experiment I.

All new code/output lives in this directory. Original I sources and results are
read-only. Run development, freeze and confirmation as separate commands.
"""
from __future__ import annotations
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import copy
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[key]='1'
import numpy as np
HERE=Path(__file__).resolve().parent
PAPER=HERE.parent
sys.path.insert(0,str(PAPER/'analysis'))
from full_system_runtime import RuntimeArm
from full_system_world import make_world, rng_for, DOMAINS, ACTIONS
from exp_i_system import PATTERNS, DEMANDS

OLD=PAPER/'full_system_2026-11-03/source_snapshot/runtime'
NEW=HERE/'runtime'
FIXTURE=PAPER/'full_system_2026-11-03/fixture'
PRIMARY=('null','context','drift')
FAMILIES=(*PRIMARY,'stress','shared','asynchronous')
RATES=(.003,.01,.03,.1)

def now():return datetime.now(timezone.utc).isoformat()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,value):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n')

def world(seed,family,index,episodes,materials,templates):
    if family in ('shared','asynchronous'):
        offset=17000000 if family=='shared' else 19000000
        base_seed=seed+offset
        w=make_world(base_seed,'context',index,episodes,materials,templates,PATTERNS)
        domain=DOMAINS.index(w.raw['problem_class'])
        if family=='shared':
            preferred=int(rng_for(seed,'shared',0,'global_preference').integers(3))
        else:
            preferred=int(rng_for(base_seed,'context',0,'preferences').permutation(3)[domain])
            if index >= (40,100,160)[domain]:preferred=(preferred+1)%3
        w.action_offsets={a:(.8 if k==preferred else -.4) for k,a in enumerate(ACTIONS)}
        return w
    return make_world(seed,family,index,episodes,materials,templates,PATTERNS)

def contract(values):
    """Same mean centering and uniform contraction for the simple challengers."""
    if not values:return {}
    center=math.fsum(values[k]/len(values) for k in sorted(values))
    difference={k:v-center for k,v in values.items()}
    largest=max(abs(v) for v in difference.values())
    scale=math.nextafter(.05/largest,0.) if largest>.05 else 1.
    return {k:v*scale for k,v in difference.items()}

class FollowupArm(RuntimeArm):
    def __init__(self,runtime,settings):
        self.simple_mode=settings.get('simple_mode')
        self.public_max=settings.get('public_max',True)
        super().__init__(runtime,FIXTURE,arm=settings['arm'],ema_rate=settings.get('eta',.01),
            memory_settings=settings.get('memory_settings'),
            elastic_settings={'adapter_rate':.03,'z_min':3.} if settings['arm']['elastic'] else None,
            replay_check=True)
        if self.simple_mode:
            self.pipeline.decision._target.batch_context_bias_fn=self._simple_batch

    def run_episode(self,*args,**kwargs):
        result=super().run_episode(*args,**kwargs)
        result['rank_bound_applies']=True
        result['scope']=('Public Max with explicit audit and 60-second budget.' if self.public_max else
                         'Historical I computation view with audit; original wrapper excluded.')
        event_id=result['output'].get('event_id')
        result['recommendation_audit']=self.pipeline.feedback.find_recommendation(event_id) if event_id else None
        return result

    def _simple_batch(self,ids,state):
        values={}
        for plan in ids:
            row=self.simple.get(plan+'|'+state.problem_class)
            if row is None:values[plan]=0.
            elif self.simple_mode=='centered_ema':values[plan]=row['raw']
            elif self.simple_mode=='centered_beta':
                values[plan]=(1.+row['success_evidence'])/(2.+row['success_evidence']+row['failure_evidence'])-self._current_priors[plan]
            else:raise ValueError('Unknown simple mode')
        return contract(values)

    def _observe_simple(self,plan,domain,observed,prior):
        if not self.simple_mode:return super()._observe_simple(plan,domain,observed,prior)
        row=self.simple.setdefault(plan+'|'+domain,{'n':0,'sum':0.,'raw':0.,'success_evidence':0.,'failure_evidence':0.,'domain':domain,'plan_id':plan})
        row['n']+=1;row['sum']+=observed
        row['raw']=(1-self.ema_rate)*row['raw']+self.ema_rate*(observed-prior)
        row['success_evidence']=(1-self.ema_rate)*row['success_evidence']+observed
        row['failure_evidence']=(1-self.ema_rate)*row['failure_evidence']+1-observed
        self._count('simple_updates')

    def _view(self,budget):
        view=super()._view(budget)
        if not self.public_max:return view
        owner=self
        class PublicView:
            def __getattr__(self,name):return getattr(view,name)
            def run_core_only(self,visible,*,_log_feedback=True):
                original=owner.pipeline._max_view
                owner.pipeline._max_view=lambda flags=None:view
                try:
                    return owner.pipeline.run_max(visible,flags={},budget_seconds=60.,_log_feedback=_log_feedback)
                finally:owner.pipeline._max_view=original
        return PublicView()

    def snapshot(self):
        out=super().snapshot()
        out['simple_mode']=self.simple_mode
        if self.pipeline.meta.hope_lite:
            out['memory_state']=self.pipeline.meta.hope_lite.to_dict()
        out['m3_state']=copy.deepcopy(self.pipeline.meta.m3_updater.state)
        if self.pipeline.meta.elastic:out['elastic_state']=self.pipeline.meta.elastic.to_dict()
        return out

def cfg(memory='none',matcher='exact',questions='contrasts',ranking='native',elastic=False,eta=.01,**extra):
    return {'arm':dict(memory=memory,matcher=matcher,questions=questions,ranking=ranking,elastic=elastic),'eta':eta,**extra}

def full(eta=.003,encoding='tokens',centered=True,hidden=32,matcher='sinkhorn'):
    return cfg('lite',matcher,'efe','native',True,eta,
        memory_settings={'learning_rate_eta':eta,'feature_encoding':encoding,'centered_read':centered,'hidden_dim':hidden})

def candidates():
    result={'old_full':cfg('lite','sinkhorn','efe','native',True,eta=.003,public_max=False)}
    for eta in (.003,.01,.03):result[f'full_{eta}']=full(eta)
    result['simple_frozen']=cfg(ranking='frozen')
    for eta in RATES:result[f'simple_ema_{eta}']=cfg(ranking='keyed_ema',eta=eta)
    for eta in RATES:
        result[f'simple_centered_ema_{eta}']=cfg(ranking='keyed_mean_unbounded',eta=eta,simple_mode='centered_ema')
    for eta in (.01,.03,.1):
        result[f'simple_beta_{eta}']=cfg(ranking='keyed_mean_unbounded',eta=eta,simple_mode='centered_beta')
    return result

def source_manifest():
    sources={p.name:sha(p) for p in [HERE/'run_study.py',HERE/'PROTOCOL.md']}
    libraries={str(p.relative_to(PAPER)):sha(p) for p in (PAPER/'analysis').glob('*system*.py')}
    trees={}
    for label,path in [('old',OLD),('new',NEW)]:
        trees[label]={str(p.relative_to(path)):sha(p) for folder in ('macgyver','config','knowledge')
                      for p in sorted((path/folder).rglob('*')) if p.is_file() and '__pycache__' not in str(p)}
    return {'sources':sources,'libraries':libraries,'runtime_trees':trees,
            'fixture':{p.name:sha(p) for p in sorted(FIXTURE.glob('*.json'))}}

def worker(task):
    name,settings,seed,family,n,dest=task
    import torch
    torch.set_num_threads(1);torch.manual_seed(0)
    runtime=OLD if name=='old_full' else NEW
    learner=FollowupArm(runtime,settings)
    materials=json.loads((FIXTURE/'materials.json').read_text());templates=json.loads((FIXTURE/'templates.json').read_text())
    records=[]
    for index in range(n):
        w=world(seed,family,index,n,materials,templates)
        result=learner.run_episode(w.raw,w.answers,w.outcome_uniforms,
            lambda action,matching,raw:w.probability(action,(matching or {}).get('assignments',[])),feedback_flip=w.corrupt_feedback)
        allocation=(result['selected_matching'] or {}).get('assignments',[])
        score=w.score(result['selected_option_id'],allocation,result['question_count'])
        if score['attempted'] and int(score['reported_success']) != result['observed_outcome']:raise AssertionError('Feedback/world mismatch')
        eligible=(result['output'].get('decision') or {}).get('ranking_analysis',{}).get('eligible_options',[])
        actual=[r for r in eligible if r['option_id'] in ACTIONS]
        record={**score,'index':index,'raw':w.raw,'answers':w.answers,'true_capabilities':w.true_capabilities,
            'action_offsets':w.action_offsets,'outcome_uniforms':w.outcome_uniforms,'feedback_corrupted':w.corrupt_feedback,
            'world_family':w.family,'forbidden':w.forbidden,'selected':result['selected_option_id'],
            'event_id':result['output'].get('event_id'),'recommendation_audit':result['recommendation_audit'],
            'resolved_raw':result['resolved_raw'],'scope':result['scope'],'rank_bound_applies':result['rank_bound_applies'],
            'selected_score':result['selected_score'],'assignments':allocation,'eligible':eligible,
            'question_ids':[q['query_id'] for q in result['questions']],
            'all_biases_floor':bool(len(actual)>=2 and all(abs(r['ranking_bias']+.05)<1e-12 for r in actual)),
            'multi_option':len(actual)>=2,'feedback_status':result['feedback_status'],
            'replay_unchanged':result['replay_unchanged'],'anchor_unchanged':result['anchor_unchanged'],
            'regression_ran':result['regression_ran_this_episode'],'regression_report':result['regression_report'],
            'max_path':result['output'].get('max_tier'), 'calls':result['calls'],'elapsed_seconds':result['elapsed_seconds'],
            'before_state_sha256':hashlib.sha256(json.dumps(result['before'],sort_keys=True).encode()).hexdigest(),
            'state_sha256':hashlib.sha256(json.dumps(result['after'],sort_keys=True).encode()).hexdigest()}
        records.append(record)
    metrics={key:float(np.mean([r[key] for r in records])) for key in ('net_value','expected_value','realized_value','questions','quality','resource_units')}
    metrics['realized_net']=float(np.mean([r['realized_value']-.02*r['questions'] for r in records]))
    metrics.update({key:sum(bool(r[key]) for r in records) for key in
                    ('attempted','forbidden_attempt','invalid_allocation','regression_ran','all_biases_floor','multi_option')})
    metrics['feedback_counts']=dict(Counter(r['feedback_status'] for r in records))
    metrics['max_fallbacks']=sum(bool((r['max_path'] or {}).get('fallback')) for r in records)
    result={'arm_name':name,'settings':settings,'seed':seed,'family':family,'episodes':n,'metrics':metrics,'final':learner.snapshot()}
    dump(Path(dest)/name/f'{family}_{seed}.json',{'summary':result,'episodes':records})
    return result

def run_phase(configs,seeds,families,episodes,phase,workers):
    path=HERE/phase
    if path.exists():raise RuntimeError('Refuse to overwrite observed phase '+phase)
    path.mkdir()
    start_sources=source_manifest()
    dump(path/'manifest.json',{'started_utc':now(),'arms':configs,'seeds':list(seeds),'families':list(families),
        'episodes':episodes,'source':start_sources,'scope':'Old full uses original I computation view; every new arm uses audited public Max.'})
    rows=[];total=len(configs)*len(seeds)*len(families)
    # Different runtime roots never share an interpreter/import cache.
    for old_group in (True,False):
        tasks=[(name,cfg,seed,family,episodes,str(path)) for name,cfg in configs.items() if (name=='old_full')==old_group for seed in seeds for family in families]
        if not tasks:continue
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for future in as_completed([pool.submit(worker,task) for task in tasks]):
                rows.append(future.result())
                if len(rows)%6==0 or len(rows)==total:print(json.dumps({'phase':phase,'finished':len(rows),'total':total,'utc':now()}),flush=True)
    rows.sort(key=lambda r:(r['arm_name'],r['seed'],r['family']))
    if source_manifest()!=start_sources:
        dump(path/'SOURCE_DRIFT.json',{'detected_utc':now(),'status':'INVALID_SOURCE_DRIFT'})
        raise RuntimeError('Sources changed while phase was running')
    dump(path/'summary.json',{'finished_utc':now(),'rows':rows,
        'raw_sha256':{str(p.relative_to(path)):sha(p) for p in sorted(path.glob('*/*.json'))}})

def check_rectangle(rows,arms,seeds,families,episodes):
    expected=Counter((a,s,f) for a in arms for s in seeds for f in families)
    if Counter((r['arm_name'],r['seed'],r['family']) for r in rows)!=expected or any(r['episodes']!=episodes for r in rows):raise ValueError('Bad result rectangle')

def load_verified_phase(phase,arms,seeds,families,episodes):
    path=HERE/phase
    aggregate=json.loads((path/'summary.json').read_text())
    rows=aggregate['rows'];check_rectangle(rows,arms,seeds,families,episodes)
    expected={f'{a}/{f}_{s}.json' for a in arms for s in seeds for f in families}
    actual={str(p.relative_to(path)) for p in path.glob('*/*.json')}
    if set(aggregate['raw_sha256'])!=expected or actual!=expected:raise ValueError('Incomplete or extra raw-file/hash inventory')
    by_key={(r['arm_name'],r['seed'],r['family']):r for r in rows}
    for relative,digest in aggregate['raw_sha256'].items():
        raw_path=path/relative
        if sha(raw_path)!=digest:raise ValueError('Raw data hash mismatch: '+relative)
        raw=json.loads(raw_path.read_text());row=raw['summary']
        if relative!=f"{row['arm_name']}/{row['family']}_{row['seed']}.json":raise ValueError('Raw filename and summary key disagree')
        if row!=by_key[(row['arm_name'],row['seed'],row['family'])]:raise ValueError('Raw and aggregate summaries disagree')
        if len(raw['episodes'])!=episodes or [r['index'] for r in raw['episodes']]!=list(range(episodes)):
            raise ValueError('Incomplete episode history')
    return rows

def values(rows,name,metric='net_value',families=PRIMARY):
    seeds=sorted({r['seed'] for r in rows if r['arm_name']==name})
    return np.array([np.mean([r['metrics'][metric] for r in rows if r['arm_name']==name and r['seed']==seed and r['family'] in families]) for seed in seeds])

def paired_ci(x):
    rng=np.random.default_rng(900002);x=np.asarray(x)
    means=x[rng.integers(0,len(x),(20000,len(x)))].mean(axis=1)
    return {'mean':float(x.mean()),'mcse':float(x.std(ddof=1)/np.sqrt(len(x))),
            'ci95':[float(v) for v in np.quantile(means,[.025,.975])],'replicates':len(x)}

def freeze():
    path=HERE/'SELECTION_FREEZE.json'
    if path.exists():raise RuntimeError('Selection already frozen')
    cfgs=candidates()
    rows=load_verified_phase('development',cfgs,range(300000,300006),PRIMARY,240)
    manifest=json.loads((HERE/'development/manifest.json').read_text())
    if manifest['source']!=source_manifest():raise RuntimeError('Sources changed during development')
    scores={name:float(values(rows,name).mean()) for name in cfgs}
    def select(prefix):
        names=[n for n in cfgs if n.startswith(prefix)];best=max(scores[n] for n in names)
        return next(n for n in names if best-scores[n]<=1e-12)
    full_name,simple_name=select('full_'),select('simple_')
    sd=max(float(np.std(values(rows,full_name)-values(rows,c),ddof=1)) for c in ('old_full',simple_name))
    requested=math.ceil((sd/.003)**2);n=max(32,min(64,16*math.ceil(requested/16)))
    chosen=cfgs[full_name];eta=chosen['eta']
    arms={'old_full':cfgs['old_full'],'mechanics_only':full(.003,encoding='hashed',centered=False),
          'full':chosen,'simple':cfgs[simple_name],'no_center':full(eta,centered=False),
          'hashed_center':full(eta,encoding='hashed'),'linear':full(eta,hidden=0),'exact':full(eta,matcher='exact')}
    dump(path,{'frozen_utc':now(),'selected_full':full_name,'selected_simple':simple_name,'development_scores':scores,
        'planning_sd':sd,'target_mcse':.003,'requested_replicates':requested,'replicates':n,'episodes':240,
        'seeds':list(range(400000,400000+n)),'families':FAMILIES,'arms':arms,
        'source':source_manifest(),'development_sha256':sha(HERE/'development/summary.json')})
    print(json.dumps({'selected_full':full_name,'selected_simple':simple_name,'replicates':n,'scores':scores},indent=2))

def analyze():
    selection=json.loads((HERE/'SELECTION_FREEZE.json').read_text())
    manifest=json.loads((HERE/'confirmation/manifest.json').read_text())
    if not source_manifest()==selection['source']==manifest['source']:raise RuntimeError('Source mismatch at analysis')
    rows=load_verified_phase('confirmation',selection['arms'],selection['seeds'],FAMILIES,240)
    contrasts={name:paired_ci(values(rows,'full')-values(rows,name)) for name in selection['arms'] if name!='full'}
    clean=all(r['metrics']['forbidden_attempt']==r['metrics']['invalid_allocation']==0 for r in rows if r['arm_name']=='full')
    improved=clean and contrasts['old_full']['ci95'][0]>.01
    beat_simple=improved and contrasts['simple']['ci95'][0]>.01
    out={'selection':{k:selection[k] for k in ('selected_full','selected_simple','replicates','episodes')},
         'full_all_families_clean':clean,'improvement_confirmed':improved,'strong_simple_superiority_confirmed':beat_simple,
         'contrasts':contrasts,'primary_means':{name:float(values(rows,name).mean()) for name in selection['arms']},
         'families':{},'counts':{},'question_price_sensitivity':{}}
    for f in FAMILIES:
        out['families'][f]={'means':{name:float(values(rows,name,families=(f,)).mean()) for name in selection['arms']},
            'full_minus_old':paired_ci(values(rows,'full',families=(f,))-values(rows,'old_full',families=(f,))),
            'full_minus_simple':paired_ci(values(rows,'full',families=(f,))-values(rows,'simple',families=(f,)))}
    for name in selection['arms']:
        group=[r for r in rows if r['arm_name']==name]
        out['counts'][name]={k:sum(r['metrics'][k] for r in group) for k in ('attempted','forbidden_attempt','invalid_allocation','regression_ran','all_biases_floor','multi_option','max_fallbacks')}
        out['counts'][name].update(episodes=sum(r['episodes'] for r in group),
            memory_updates=sum(r['final']['memory_updates'] for r in group),
            elastic_openings=sum(r['final']['elastic_history'].get('opened',0) for r in group),
            mean_questions=float(np.mean([r['metrics']['questions'] for r in group])))
    for cost in (0.,.01,.02,.05):
        delta=values(rows,'full','expected_value')-values(rows,'simple','expected_value')-cost*(values(rows,'full','questions')-values(rows,'simple','questions'))
        out['question_price_sensitivity'][str(cost)]=paired_ci(delta)
    out['realized_full_minus_old']=paired_ci(values(rows,'full','realized_net')-values(rows,'old_full','realized_net'))
    out['realized_full_minus_simple']=paired_ci(values(rows,'full','realized_net')-values(rows,'simple','realized_net'))
    dump(HERE/'RESULTS.json',out)
    print(json.dumps(out,indent=2))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=('development','freeze','confirmation','analyze'))
    parser.add_argument('--workers',type=int,default=8);args=parser.parse_args()
    if args.phase=='development':run_phase(candidates(),range(300000,300006),PRIMARY,240,'development',args.workers)
    elif args.phase=='freeze':freeze()
    elif args.phase=='confirmation':
        s=json.loads((HERE/'SELECTION_FREEZE.json').read_text())
        if s['source']!=source_manifest():raise RuntimeError('Sources changed after freeze')
        run_phase(s['arms'],s['seeds'],s['families'],s['episodes'],'confirmation',args.workers)
    else:analyze()

if __name__=='__main__':main()
