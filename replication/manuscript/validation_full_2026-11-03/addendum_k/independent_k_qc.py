"""K raw QC, independently coded scorer/checks inherited from J QC, not runner/world.
K differences: global-cell state, fixed candidates, independent selection and RNG900003.
"""
from pathlib import Path
import copy,json,math,sys,hashlib
import numpy as np
HERE=Path(__file__).resolve().parent;PAPER=HERE.parents[1];J=PAPER/'followup_system_2026-11-03'
sys.path.insert(0,str(J))
import independent_qc as q
q.ROOT=HERE
original_prediction=q.simple_prediction;original_update=q.simple_update
q.simple_prediction=lambda cells,settings,eligible,domain:original_prediction(cells,settings,eligible,'GLOBAL' if settings.get('pooling')=='global' else domain)
q.simple_update=lambda cells,settings,plan,domain,y,base:original_update(cells,settings,plan,'GLOBAL' if settings.get('pooling')=='global' else domain,y,base)

def ci(x):
 x=np.asarray(x,dtype=float);mean=math.fsum(x)/len(x);variance=math.fsum((v-mean)**2 for v in x)/(len(x)-1)
 rng=np.random.default_rng(900003);rep=[]
 for _ in range(20):rep.extend(x[rng.integers(len(x),size=(1000,len(x)))].mean(axis=1))
 return {'mean':mean,'mcse':math.sqrt(variance/len(x)),'ci95':np.percentile(rep,[2.5,97.5]).tolist(),'replicates':len(x)}

def cfg(scope,mode,rate):
 return dict(arm=dict(memory='none',matcher='exact',questions='contrasts',ranking='keyed_mean_unbounded',elastic=False),eta=rate,simple_mode='centered_'+mode,pooling=scope)

def main():
 checks=q.Checks();controls=q.selftest();pre=q.read(HERE/'PRE_DEVELOPMENT_FREEZE.json');sel=q.read(HERE/'SELECTION_FREEZE.json')
 source=pre['source'];checks.eq(source,sel['source'],'frozen K sources')
 for rel,sha in source['K'].items():checks.eq(q.digest(HERE/rel),sha,'K source '+rel)
 js=source['J']
 for rel,sha in js['sources'].items():checks.eq(q.digest(J/rel),sha,'J source '+rel)
 for rel,sha in js['libraries'].items():checks.eq(q.digest(PAPER/rel),sha,'J library '+rel)
 for label,tree in js['runtime_trees'].items():
  root=J/'runtime' if label=='new' else PAPER/'full_system_2026-11-03/source_snapshot/runtime'
  actual={str(p.relative_to(root)) for name in ('macgyver','config','knowledge') for p in (root/name).rglob('*') if p.is_file() and '__pycache__' not in str(p)}
  checks.eq(actual,set(tree),'exact runtime inventory '+label)
  for rel,sha in tree.items():checks.eq(q.digest(root/rel),sha,'runtime '+label+'/'+rel)
 for rel,sha in js['fixture'].items():checks.eq(q.digest(q.FIXTURE/rel),sha,'fixture '+rel)
 for name,file in [('J_selection_sha256','SELECTION_FREEZE.json'),('J_results_sha256','RESULTS.json')]:checks.eq(q.digest(J/file),source[name],name)
 candidates={f'{scope}_{mode}_{rate}':cfg(scope,mode,rate) for scope in ('global','keyed') for mode in ('beta','ema') for rate in (.03,.1)}
 checks.eq(pre['candidates'],candidates,'all8 prespecified configurations')
 checks.eq(pre['development_seeds'],list(range(500000,500004)),'development seeds');checks.eq(sel['seeds'],list(range(600000,600048)),'confirmation seeds')
 demands={r['template_id']:{k:float(v) for k,v in r['required_affordances'].items()} for r in q.read(q.FIXTURE/'templates.json') if r['template_id'] in q.ACTIONS}
 materials=q.read(q.FIXTURE/'materials.json');event_ids=set()
 dev,devreceipt=q.read_phase('development',candidates,range(500000,500004),('shared',),source,demands,materials,checks,event_ids)
 scores={a:math.fsum(q.means_for(dev,a,range(500000,500004),families=('shared',)))/4 for a in candidates}
 q.compare_nested(sel['development_scores'],scores,checks,'independent development means')
 selected={}
 for scope in ('global','keyed'):
  names=[a for a in candidates if a.startswith(scope+'_')];best=max(scores[a] for a in names)
  selected[scope]=next(a for a in names if best-scores[a]<=1e-12)
 checks.eq(sel['selected'],selected,'independent fixed selection')
 full=dict(arm=dict(memory='lite',matcher='sinkhorn',questions='efe',ranking='native',elastic=True),eta=.01,memory_settings=dict(learning_rate_eta=.01,feature_encoding='tokens',centered_read=True,hidden_dim=32))
 arms=dict(full=full,pooled=candidates[selected['global']],keyed=candidates[selected['keyed']],j_keyed_reference=cfg('keyed','beta',.1))
 checks.eq(sel['arms'],arms,'all4 confirmation settings');checks.eq(sel['development_sha256'],q.digest(HERE/'development/summary.json'),'selection bound to dev')
 conf,confreceipt=q.read_phase('confirmation',arms,range(600000,600048),('shared','null','context','drift'),source,demands,materials,checks,event_ids)
 result=q.read(HERE/'RESULTS.json');checks.eq(result['selection'],selected,'result selection')
 independently={}
 for family in ('shared','null','context','drift','primary_mean'):
  fs=('null','context','drift') if family=='primary_mean' else (family,)
  means={a:np.array(q.means_for(conf,a,range(600000,600048),families=fs)) for a in arms}
  expected={'means':{a:ci(v) for a,v in means.items()},'contrasts':{a:ci(means['full']-v) for a,v in means.items() if a!='full'}}
  q.compare_nested(result['families'][family],expected,checks,'independent estimates '+family);independently[family]=expected
  if arms['keyed']==arms['j_keyed_reference']:checks.eq(means['keyed'].tolist(),means['j_keyed_reference'].tolist(),'identical selected/reference keyed traces '+family)
 for arm in arms:
  rows=[conf[arm,s,f] for s in range(600000,600048) for f in ('shared','null','context','drift')]
  expected={k:sum(r[k] for r in rows) for k in ('attempted','forbidden_attempt','invalid_allocation','regression_ran','max_fallbacks')}
  expected.update(episodes=48*4*240,mean_questions=math.fsum(r['questions'] for r in rows)/len(rows))
  q.compare_nested(result['counts'][arm],expected,checks,'independent counts '+arm)
 clean=all(conf['full',s,f]['forbidden_attempt']==conf['full',s,f]['invalid_allocation']==0 for s in range(600000,600048) for f in ('shared','null','context','drift'))
 primary=independently['shared']['contrasts']['pooled'];checks.eq(result['full_clean'],clean,'full clean');checks.eq(result['full_superiority'],clean and primary['ci95'][0]>.01,'primary decision');checks.eq(result['pooled_advantage'],primary['ci95'][1]<0,'pooled direction')
 checks.eq(result['basis'],dict(selection_sha256=q.digest(HERE/'SELECTION_FREEZE.json'),confirmation_summary_sha256=q.digest(HERE/'confirmation/summary.json')),'result data identity')
 receipt=dict(status='PASS' if not checks.failures else 'FAIL',checks=checks.count,failures=checks.failures,known_answer_controls=controls,development=devreceipt,confirmation=confreceipt,results_sha256=q.digest(HERE/'RESULTS.json'),producer_sha256=q.digest(__file__),independent_library_sha256=q.digest(J/'independent_qc.py'),selection_sha256=q.digest(HERE/'SELECTION_FREEZE.json'),timestamp=q.datetime.now(q.timezone.utc).isoformat(),estimates=independently)
 (HERE/'INDEPENDENT_QC.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
 print(json.dumps({k:receipt[k] for k in ('status','checks','failures','results_sha256','selection_sha256')},indent=2))
 return bool(checks.failures)
if __name__=='__main__':raise SystemExit(main())
