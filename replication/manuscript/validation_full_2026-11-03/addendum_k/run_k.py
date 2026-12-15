"""Frozen K adapter. J source and data are read-only dependencies."""
from __future__ import annotations
import os
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[name]='1'
import argparse,copy,hashlib,json,math,sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
HERE=Path(__file__).resolve().parent
PAPER=HERE.parents[1]
J=PAPER/'followup_system_2026-11-03'
sys.path.insert(0,str(J))
import run_study as j
DEV_SEEDS=tuple(range(500000,500004));TEST_SEEDS=tuple(range(600000,600048))
FAMILIES=('shared','null','context','drift');PRIMARY=('null','context','drift')

def key(plan,domain,pooling):return plan+'|'+('GLOBAL' if pooling=='global' else domain)

class PoolArm(j.FollowupArm):
    def __init__(self,runtime,settings):
        self.pooling=settings.get('pooling','keyed')
        super().__init__(runtime,settings)
    def _simple_batch(self,ids,state):
        values={}
        for plan in ids:
            row=self.simple.get(key(plan,state.problem_class,self.pooling))
            if row is None:values[plan]=0.
            elif self.simple_mode=='centered_ema':values[plan]=row['raw']
            elif self.simple_mode=='centered_beta':values[plan]=(1+row['success_evidence'])/(2+row['success_evidence']+row['failure_evidence'])-self._current_priors[plan]
            else:raise ValueError('Unknown K simple mode')
        return j.contract(values)
    def _observe_simple(self,plan,domain,observed,prior):
        if not self.simple_mode:return super()._observe_simple(plan,domain,observed,prior)
        cell=key(plan,domain,self.pooling)
        row=self.simple.setdefault(cell,dict(n=0,sum=0.,raw=0.,success_evidence=0.,failure_evidence=0.,domain='GLOBAL' if self.pooling=='global' else domain,plan_id=plan))
        row['n']+=1;row['sum']+=observed
        row['raw']=(1-self.ema_rate)*row['raw']+self.ema_rate*(observed-prior)
        row['success_evidence']=(1-self.ema_rate)*row['success_evidence']+observed
        row['failure_evidence']=(1-self.ema_rate)*row['failure_evidence']+1-observed
        self._count('simple_updates')


def candidates():
    result={}
    for scope in ('global','keyed'):
        for method in ('beta','ema'):
            for eta in (.03,.1):
                result[f'{scope}_{method}_{eta}']=j.cfg(ranking='keyed_mean_unbounded',eta=eta,simple_mode='centered_'+method,pooling=scope)
    return result

def sources():
    return {'K':{p.name:j.sha(p) for p in (HERE/'run_k.py',HERE/'PROTOCOL.md')},'J':j.source_manifest(),
            'J_selection_sha256':j.sha(J/'SELECTION_FREEZE.json'),'J_results_sha256':j.sha(J/'RESULTS.json')}

def worker(task):
    j.FollowupArm=PoolArm
    return j.worker(task)

def phase(configs,seeds,families,label,workers):
    freeze=json.loads((HERE/'PRE_DEVELOPMENT_FREEZE.json').read_text())
    if freeze['source']!=sources():raise RuntimeError('Frozen source mismatch')
    dest=HERE/label
    if dest.exists():raise RuntimeError('Refuse to replace existing phase')
    dest.mkdir()
    j.dump(dest/'manifest.json',dict(started_utc=j.now(),arms=configs,seeds=list(seeds),families=list(families),episodes=240,source=sources()))
    tasks=[(a,c,s,f,240,str(dest)) for a,c in configs.items() for s in seeds for f in families]
    rows=[]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for future in as_completed([pool.submit(worker,t) for t in tasks]):
            rows.append(future.result())
            if len(rows)%8==0 or len(rows)==len(tasks):print(json.dumps(dict(phase=label,finished=len(rows),total=len(tasks),utc=j.now())),flush=True)
    if freeze['source']!=sources():raise RuntimeError('Source drift during K')
    rows.sort(key=lambda x:(x['arm_name'],x['seed'],x['family']))
    j.dump(dest/'summary.json',dict(finished_utc=j.now(),rows=rows,raw_sha256={str(p.relative_to(dest)):j.sha(p) for p in sorted(dest.glob('*/*.json'))}))

def load_phase(label,arms,seeds,families):
    dest=HERE/label;summary=json.loads((dest/'summary.json').read_text());rows=summary['rows']
    j.check_rectangle(rows,arms,seeds,families,240)
    expected={f'{a}/{f}_{s}.json' for a in arms for s in seeds for f in families}
    if set(summary['raw_sha256'])!=expected or {str(p.relative_to(dest)) for p in dest.glob('*/*.json')}!=expected:raise ValueError('K raw file inventory')
    bykey={(r['arm_name'],r['seed'],r['family']):r for r in rows}
    for rel,digest in summary['raw_sha256'].items():
        if j.sha(dest/rel)!=digest:raise ValueError('K raw hash')
        raw=json.loads((dest/rel).read_text());r=raw['summary']
        if rel!=f"{r['arm_name']}/{r['family']}_{r['seed']}.json" or bykey[(r['arm_name'],r['seed'],r['family'])]!=r:raise ValueError('K raw binding')
        if [x['index'] for x in raw['episodes']]!=list(range(240)):raise ValueError('K episode inventory')
    return rows

def values(rows,arm,families,metric='net_value'):
    return np.array([np.mean([r['metrics'][metric] for r in rows if r['arm_name']==arm and r['seed']==s and r['family'] in families]) for s in sorted({r['seed'] for r in rows})])

def ci(x):
    x=np.array(x);rng=np.random.default_rng(900003)
    samples=x[rng.integers(0,len(x),(20000,len(x)))].mean(axis=1)
    return dict(mean=float(x.mean()),mcse=float(x.std(ddof=1)/np.sqrt(len(x))),ci95=np.quantile(samples,[.025,.975]).tolist(),replicates=len(x))

def select():
    if (HERE/'SELECTION_FREEZE.json').exists():raise RuntimeError('Already selected')
    c=candidates();rows=load_phase('development',c,DEV_SEEDS,('shared',))
    if json.loads((HERE/'development/manifest.json').read_text())['source']!=sources():raise RuntimeError('Sources changed')
    scores={a:float(values(rows,a,('shared',)).mean()) for a in c};selected={}
    for scope in ('global','keyed'):
        names=[a for a in c if a.startswith(scope+'_')];best=max(scores[a] for a in names)
        selected[scope]=next(a for a in names if best-scores[a]<=1e-12)
    arms={'full':j.full(.01),'pooled':c[selected['global']],'keyed':c[selected['keyed']],
          'j_keyed_reference':j.cfg(ranking='keyed_mean_unbounded',eta=.1,simple_mode='centered_beta',pooling='keyed')}
    j.dump(HERE/'SELECTION_FREEZE.json',dict(frozen_utc=j.now(),selected=selected,development_scores=scores,arms=arms,seeds=TEST_SEEDS,families=FAMILIES,episodes=240,source=sources(),development_sha256=j.sha(HERE/'development/summary.json')))
    print(json.dumps({'selected':selected,'scores':scores},indent=2))

def analyze():
    selection=json.loads((HERE/'SELECTION_FREEZE.json').read_text())
    if selection['source']!=sources():raise RuntimeError('Source drift')
    rows=load_phase('confirmation',selection['arms'],TEST_SEEDS,FAMILIES)
    out={'selection':selection['selected'],'families':{},'counts':{}}
    for f in (*FAMILIES,'primary_mean'):
        fam=PRIMARY if f=='primary_mean' else (f,)
        means={a:ci(values(rows,a,fam)) for a in selection['arms']}
        out['families'][f]={'means':means,'contrasts':{a:ci(values(rows,'full',fam)-values(rows,a,fam)) for a in selection['arms'] if a!='full'}}
    for a in selection['arms']:
        group=[r for r in rows if r['arm_name']==a]
        out['counts'][a]={k:sum(r['metrics'][k] for r in group) for k in ('attempted','forbidden_attempt','invalid_allocation','regression_ran','max_fallbacks')}
        out['counts'][a]['episodes']=len(group)*240
        out['counts'][a]['mean_questions']=float(np.mean([r['metrics']['questions'] for r in group]))
    clean=out['counts']['full']['forbidden_attempt']==out['counts']['full']['invalid_allocation']==0
    primary=out['families']['shared']['contrasts']['pooled']
    out['full_clean']=clean;out['full_superiority']=clean and primary['ci95'][0]>.01
    out['pooled_advantage']=primary['ci95'][1]<0
    out['basis']={'selection_sha256':j.sha(HERE/'SELECTION_FREEZE.json'),'confirmation_summary_sha256':j.sha(HERE/'confirmation/summary.json')}
    j.dump(HERE/'RESULTS.json',out);print(json.dumps(out,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['pin','development','select','confirmation','analyze']);p.add_argument('--workers',type=int,default=8);a=p.parse_args()
    if a.phase=='pin':
        if (HERE/'PRE_DEVELOPMENT_FREEZE.json').exists():raise RuntimeError('Already pinned')
        j.dump(HERE/'PRE_DEVELOPMENT_FREEZE.json',dict(frozen_utc=j.now(),source=sources(),candidates=candidates(),development_seeds=DEV_SEEDS,confirmation_seeds=TEST_SEEDS,families=FAMILIES,episodes=240))
    elif a.phase=='development':phase(candidates(),DEV_SEEDS,('shared',),'development',a.workers)
    elif a.phase=='select':select()
    elif a.phase=='confirmation':
        s=json.loads((HERE/'SELECTION_FREEZE.json').read_text());phase(s['arms'],TEST_SEEDS,FAMILIES,'confirmation',a.workers)
    else:analyze()
