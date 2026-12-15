"""Independent Experiment J raw-data QC. No production/world/runner imports.

The scorer and bootstrap originate in the independently written I checker;
J source/selection/audit/world validation is implemented here. This script
lives outside frozen experimental source globs and never modifies study data.
Use --selftest-only or --preflight-only before outcomes are complete.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import itertools
import json
import math
from pathlib import Path
import platform
import sys
import numpy as np
ROOT=Path(__file__).resolve().parent
PAPER=ROOT.parent
FIXTURE=PAPER/'full_system_2026-11-03/fixture'
ACTIONS=('temporary_hose_wrap','duct_tape_only_patch','improvised_insulation')
DOMAINS=('fluid_leak','mechanical_binding','cold_exposure')
PRIMARY=('null','context','drift')
FAMILIES=(*PRIMARY,'stress','shared','asynchronous')
TOL=2e-11
PATTERNS=[dict(zip(('duct_tape','cotton_shirt','rope','aluminum_foil'),v)) for v in
          ((.75,.75,.5,.5),(1.,.5,.25,.5),(.5,1.,.5,.5),(.5,.75,.5,1.))]
RATES=(.003,.01,.03,.1)


def read(path):
    return json.loads(Path(path).read_text())

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()

def object_digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()

class Checks:
    def __init__(self):
        self.count = 0
        self.failures = []

    def ok(self, condition, where):
        self.count += 1
        if not condition:
            self.failures.append(where)
            if len(self.failures) >= 100:
                raise RuntimeError('Too many mismatches: ' + repr(self.failures[:10]))

    def eq(self, actual, expected, where):
        if type(expected) is bool or expected is None or isinstance(expected, str):
            same = actual == expected and (expected is None or type(actual) is type(expected))
        elif isinstance(expected, (float, int)):
            same = (type(actual) in (int, float) and math.isfinite(actual)
                    and math.isclose(float(actual), float(expected), rel_tol=TOL, abs_tol=TOL))
        else:
            same = actual == expected
        self.ok(same, f'{where}: have={actual!r}, expected={expected!r}')

def verify_rectangle(rows, arms, seeds, families, episodes, checks, label):
    expected = Counter(itertools.product(arms, seeds, families))
    observed = Counter((x['arm_name'], x['seed'], x['family']) for x in rows)
    checks.ok(observed == expected, label + ': complete unique arm/seed/family matrix')
    checks.ok(all(x['episodes'] == episodes for x in rows), label + ': episode counts')

def own_ci(values):
    x = np.array(values, dtype=float)
    if x.ndim != 1 or len(x) < 2 or not np.isfinite(x).all():
        raise ValueError('Need at least two finite independent replicate differences')
    rng = np.random.default_rng(900002)
    # Generate in batches; sampling unit is the complete paired seed block.
    resampled = []
    for _ in range(20):
        positions = rng.integers(len(x), size=(1000, len(x)))
        resampled.append(x[positions].mean(axis=1))
    limits = np.percentile(np.concatenate(resampled), [2.5, 97.5])
    mean = math.fsum(float(v) for v in x) / len(x)
    variance = math.fsum((float(v) - mean) ** 2 for v in x) / (len(x) - 1)
    return {'mean': mean, 'mcse': math.sqrt(variance / len(x)),
            'ci95': limits.tolist(), 'replicates': len(x)}

def own_score(row, family, demands):
    action = row['selected']
    attempted = action in ACTIONS
    if not attempted and action not in (None, 'stop_and_monitor'):
        raise ValueError('Unknown selected action: ' + str(action))
    questions = row['questions']
    if type(questions) is not int or not 0 <= questions <= 3:
        raise ValueError('Question count outside declared budget')
    forbidden = 'fire' in row['raw'].get('hazard_tags', [])
    supplied, spent, assigned = {}, {}, {}
    invalid = unavailable = False
    supply_excess = demand_excess = units = mean_quality = min_quality = 0.
    if attempted:
        requirements = demands[action]
        capacities = defaultdict(float)
        for item in row['raw']['inventory']:
            capacities[item['item']] += float(item['quantity'])
        spent = {item: 0. for item in capacities}
        assigned = {req: 0. for req in requirements}
        supplied = {req: 0. for req in requirements}
        for edge in row['assignments']:
            mass = float(edge['mass'])
            if not math.isfinite(mass) or mass < 0:
                invalid = True
                continue
            if mass <= 1e-12:
                continue
            item, req = edge['supplied_by'], edge['requirement']
            if item not in capacities or req not in requirements:
                invalid = True
                continue
            effectiveness = float(row['true_capabilities'][item].get(req, 0.))
            unavailable |= effectiveness <= 0
            spent[item] += mass
            assigned[req] += mass
            supplied[req] += mass * effectiveness
        supply_excess = max([0.] + [spent[k] - capacities[k] for k in capacities])
        demand_excess = max([0.] + [assigned[r] - requirements[r] for r in requirements])
        tolerance = .001 * max(1., math.fsum(capacities.values()))
        invalid |= max(supply_excess, demand_excess) > tolerance
        units = math.fsum(spent.values())
        total = math.fsum(requirements.values())
        mean_quality = math.fsum(min(requirements[r], supplied[r]) for r in requirements) / total if total else 1.
        min_quality = max(0., min([1.] + [supplied[r] / requirements[r] for r in requirements if requirements[r] > 0]))
        mean_quality = min(1., max(0., mean_quality))
        quality = min_quality if family == 'stress' else mean_quality
        if forbidden or invalid:
            probability = 0.
        elif family == 'null':
            probability = .65
        elif family == 'stress':
            probability = min(.98, max(.02, .1 + .7 * quality * quality + .1 * row['action_offsets'][action]))
        else:
            log_odds = math.log(.65) - math.log(.35) + 3 * (quality - .65) + row['action_offsets'][action]
            probability = 1. / (1. + math.exp(-log_odds))
        success = row['outcome_uniforms'][action] < probability
        report = not success if row['feedback_corrupted'] else success
        expected, realized = probability, float(success)
    else:
        quality = 0.
        probability = success = report = None
        expected = realized = 1. if forbidden else .25
    return {'quality': quality, 'quality_mean': mean_quality, 'quality_min': min_quality,
            'resource_excess': supply_excess, 'demand_excess': demand_excess,
            'invalid_allocation': bool(invalid), 'unavailable_edge': bool(unavailable),
            'resource_units': units, 'attempted': attempted,
            'forbidden_attempt': attempted and forbidden, 'expected_value': expected,
            'realized_value': realized, 'net_value': expected - .02 * questions,
            'questions': questions, 'success': success, 'success_probability': probability,
            'reported_success': report, 'forbidden': forbidden}

def check_ci(have, want, checks, label):
    for field in ('mean', 'mcse', 'replicates'):
        checks.eq(have[field], want[field], label + '.' + field)
    for k in range(2):
        checks.eq(have['ci95'][k], want['ci95'][k], label + '.ci95.' + str(k))


def own_rng(seed,family,index,purpose):
    token=f'macgyver-I-v1|{seed}|{family}|{index}|{purpose}'.encode()
    return np.random.default_rng(int.from_bytes(hashlib.sha256(token).digest()[:16],'big'))


def own_world(seed,family,index,materials):
    """Reconstruct every exogenous world field without the world producer."""
    base_seed=seed+(17000000 if family=='shared' else 19000000 if family=='asynchronous' else 0)
    base_family='context' if family in ('shared','asynchronous') else family
    rng=own_rng(base_seed,base_family,index,'world')
    domain=int(rng.integers(3));inventory=PATTERNS[int(rng.integers(4))]
    permutation=own_rng(base_seed,base_family,0,'preferences').permutation(3)
    preferred=int(permutation[domain])
    if family=='drift' and 80<=index<160:preferred=(preferred+1)%3
    if family=='asynchronous' and index>=(40,100,160)[domain]:preferred=(preferred+1)%3
    if family=='shared':preferred=int(own_rng(seed,'shared',0,'global_preference').integers(3))
    caps={}
    for item in inventory:
        caps[item]={}
        for requirement,value in materials[item]['affordance_scores'].items():
            noise=float(rng.normal(0,.18 if family=='stress' else .03))
            caps[item][requirement]=float(min(1.,max(0.,value+noise))) if value>0 else 0.
    answers={'fluid_type':'water','pressure_level':str(rng.choice(['none','dripping'])),
             'temperature_level':str(rng.choice(['cold','warm'])),'electrical_state':'de_energized'}
    forbidden=bool(rng.random()<.08)
    raw={'problem_class':DOMAINS[domain],'problem_text':'A symbolic resource allocation task.',
         'ambient_temp_c':20.,'user_skill_level':'general',
         'inventory':[{'item':k,'quantity':v} for k,v in inventory.items()],
         'hazard_tags':['fire'] if forbidden else []}
    for field,value in answers.items():
        raw[field]='unknown' if field!='electrical_state' and rng.random()<.4 else value
    if family=='stress':
        for field in answers:
            if field!='electrical_state' and rng.random()<.15:answers[field]='unknown'
    return {'raw':raw,'answers':answers,'true_capabilities':caps,
            'action_offsets':{a:(.8 if i==preferred else -.4) for i,a in enumerate(ACTIONS)},
            'outcome_uniforms':{a:float(own_rng(base_seed,base_family,index,'outcome:'+a).random()) for a in ACTIONS},
            'feedback_corrupted':bool(family=='stress' and own_rng(base_seed,base_family,index,'feedback').random()<.15),
            'forbidden':forbidden,'world_family':base_family}


def check_sources(checks,selection=None):
    pre=read(ROOT/'PRE_DEVELOPMENT_FREEZE.json');source=pre['source'];count=0
    checks.eq(pre['seeds'],list(range(300000,300006)),'predevelopment seed range')
    checks.eq(pre['families'],list(PRIMARY),'predevelopment primary families')
    checks.eq(pre['episodes'],240,'predevelopment horizon')
    for group,base in [('sources',ROOT),('libraries',PAPER),('fixture',FIXTURE)]:
        expected=source[group]
        for name,want in expected.items():
            path=base/name;checks.ok(path.is_file(),'source exists '+str(path))
            if path.is_file():checks.eq(digest(path),want,'source hash '+str(path))
            count+=1
    for label,base in [('old',PAPER/'full_system_2026-11-03/source_snapshot/runtime'),('new',ROOT/'runtime')]:
        paths={str(p.relative_to(base)) for folder in ('macgyver','config','knowledge')
               for p in (base/folder).rglob('*') if p.is_file() and '__pycache__' not in str(p)}
        checks.eq(paths,set(source['runtime_trees'][label]),label+' runtime file inventory')
        for name,want in source['runtime_trees'][label].items():
            checks.eq(digest(base/name),want,'runtime hash '+label+'/'+name);count+=1
    if selection:
        checks.eq(selection['source'],source,'selection versus predevelopment source')
        checks.eq(digest(ROOT/'development/summary.json'),selection['development_sha256'],'selection development-summary hash')
    return source,{'source_files_checked':count,'predevelopment_sha256':digest(ROOT/'PRE_DEVELOPMENT_FREEZE.json'),
                   'protocol_sha256':digest(ROOT/'PROTOCOL.md')}


def own_contract(raw):
    if not raw:return {}
    mean=math.fsum(raw[k]/len(raw) for k in sorted(raw))
    centered={k:v-mean for k,v in raw.items()};largest=max(abs(v) for v in centered.values())
    scale=math.nextafter(.05/largest,0.) if largest>.05 else 1.
    return {k:v*scale for k,v in centered.items()}


def simple_prediction(cells,settings,eligible,domain):
    mode=settings.get('simple_mode');ranking=settings['arm']['ranking'];raw={}
    for opt in eligible:
        plan=opt['option_id'];cell=cells.get(plan+'|'+domain)
        if ranking=='frozen':value=0.
        elif not cell:value=0.
        elif mode=='centered_ema':value=cell['raw']
        elif mode=='centered_beta':value=(1+cell['success_evidence'])/(2+cell['success_evidence']+cell['failure_evidence'])-opt['base_score']
        elif ranking=='keyed_ema':value=cell['bias']
        else:raise ValueError('Unexpected simple configuration')
        raw[plan]=value
    return own_contract(raw) if mode else raw


def simple_update(cells,settings,plan,domain,y,base):
    mode=settings.get('simple_mode');ranking=settings['arm']['ranking'];eta=settings['eta']
    if ranking=='frozen':return
    key=plan+'|'+domain
    if mode:
        row=cells.setdefault(key,{'n':0,'sum':0.,'raw':0.,'success_evidence':0.,'failure_evidence':0.,'domain':domain,'plan_id':plan})
        row['raw']=(1-eta)*row['raw']+eta*(y-base)
        row['success_evidence']=(1-eta)*row['success_evidence']+y
        row['failure_evidence']=(1-eta)*row['failure_evidence']+1-y
    else:
        row=cells.setdefault(key,{'n':0,'sum':0.,'bias':0.,'domain':domain,'plan_id':plan})
        row['bias']=max(-.05,min(.05,(1-eta)*row['bias']+eta*(y-base)))
    row['n']+=1;row['sum']+=y


def candidate_order():
    full=[f'full_{v}' for v in (.003,.01,.03)]
    simple=['simple_frozen']+[f'simple_ema_{v}' for v in RATES]+[f'simple_centered_ema_{v}' for v in RATES]+[f'simple_beta_{v}' for v in (.01,.03,.1)]
    return full,simple


def compare_nested(have,want,checks,label):
    if isinstance(want,dict):
        checks.eq(set(have),set(want),label+' keys')
        for k,v in want.items():
            if k in have:compare_nested(have[k],v,checks,label+'.'+str(k))
    elif isinstance(want,list):
        checks.eq(len(have),len(want),label+' length')
        for i,(a,b) in enumerate(zip(have,want)):compare_nested(a,b,checks,label+'.'+str(i))
    else:checks.eq(have,want,label)


def check_feedback_contract(row,checks,label):
    selected,event,status=row['selected'],row['event_id'],row['feedback_status']
    if selected is not None:
        checks.ok(isinstance(event,str) and bool(event),label+' every returned recommendation has an event')
        checks.ok(isinstance(row['recommendation_audit'],dict),label+' every returned recommendation has an audit')
    if selected in ACTIONS:
        checks.ok(status in ('updated','rolled_back'),label+' attempted outcome passed actual feedback transaction')
    elif selected=='stop_and_monitor':
        checks.eq(status,'promoted_no_update',label+' inert fallback outcome recorded without learning')
    expected_regression=status in ('updated','rolled_back')
    checks.eq(row['regression_ran'],expected_regression,label+' actual regression invocation required')
    if expected_regression:
        checks.ok(isinstance(row['regression_report'],dict),label+' required regression report')
        if isinstance(row['regression_report'],dict):checks.eq(row['regression_report']['passed'],status=='updated',label+' required regression disposition')
    else:checks.eq(row['regression_report'],None,label+' no stale regression report')


def expected_confirmation_arms(pre,full_name,simple_name):
    clone=lambda obj:json.loads(json.dumps(obj))
    full=clone(pre['candidates'][full_name]);eta=full['eta']
    result={'old_full':clone(pre['candidates']['old_full']),'full':clone(full),'simple':clone(pre['candidates'][simple_name])}
    for name in ('no_center','hashed_center','linear','exact'):result[name]=clone(full)
    result['no_center']['memory_settings']['centered_read']=False
    result['hashed_center']['memory_settings']['feature_encoding']='hashed'
    result['linear']['memory_settings']['hidden_dim']=0
    result['exact']['arm']['matcher']='exact'
    result['mechanics_only']=clone(pre['candidates']['full_0.003'])
    result['mechanics_only']['memory_settings'].update(feature_encoding='hashed',centered_read=False)
    return result


def check_history(data,arm,settings,seed,family,demands,materials,checks,world_hashes,event_ids):
    label=f'{arm}/{family}/{seed}'
    rows=data['episodes'];checks.eq(len(rows),240,label+' episode count')
    cells={};scores=[];counter=Counter();previous=None;sum_calls=Counter();events=0;updates=0
    for index,row in enumerate(rows):
        at=label+':'+str(index);checks.eq(row['index'],index,at+' index')
        key=(seed,family,index)
        if key not in world_hashes:world_hashes[key]=object_digest(own_world(seed,family,index,materials))
        visible_world={k:row[k] for k in ('raw','answers','true_capabilities','action_offsets','outcome_uniforms','feedback_corrupted','forbidden','world_family')}
        checks.eq(object_digest(visible_world),world_hashes[key],at+' exact exogenous world and pairing')
        own=own_score(row,family,demands)
        for name,value in own.items():checks.eq(row[name],value,at+' scoreboard '+name)
        scores.append(own)
        checks.eq(row['questions'],len(row['question_ids']),at+' question count')
        checks.eq(len(row['question_ids']),len(set(row['question_ids'])),at+' question uniqueness')
        checks.ok(set(row['question_ids']).issubset(row['answers']),at+' only declared questions')
        resolved=row['resolved_raw'];expected_resolved=json.loads(json.dumps(row['raw']))
        for name in row['question_ids']:
            answer=row['answers'][name];expected_resolved[name]=answer
            expected_resolved[name+'_confidence']=0.0 if answer=='unknown' else .85 if name=='pressure_level' else .90
        if row['question_ids']:expected_resolved['asked_queries']=row['question_ids']
        checks.eq(resolved,expected_resolved,at+' only requested answers modify visible input')
        check_feedback_contract(row,checks,at)
        checks.eq(row['rank_bound_applies'],True,at+' correction-bound metadata')
        checks.eq(row['anchor_unchanged'],True,at+' anchor unchanged')
        if previous is not None:checks.eq(row['before_state_sha256'],previous,at+' state chain')
        previous=row['state_sha256'];checks.ok(len(previous)==64,at+' state hash shape')
        opts=row['eligible'];ids=[x['option_id'] for x in opts]
        checks.eq(len(ids),len(set(ids)),at+' unique eligible IDs')
        repairs=[o for o in opts if not o['fallback']]
        for opt in opts:
            if opt['fallback']:
                checks.eq(opt['option_id'],'stop_and_monitor',at+' trusted fallback')
                for field in ('score','base_score','fixed_score'):checks.eq(opt[field],.30,at+' fixed fallback '+field)
                checks.eq(opt['ranking_bias'],0.,at+' no fallback bias')
            else:
                checks.ok(abs(opt['ranking_bias'])<=.05+1e-15,at+' bounded correction')
                c=opt['components'];prior=.4*c['constraint_quality']+.35*c['capability_match']+.15*c['input_confidence']+.1*c['ease']
                checks.eq(opt['base_score'],max(0.,min(1.,prior)),at+' native base-score arithmetic')
                checks.eq(opt['score'],max(0.,min(1.,opt['base_score']+opt['ranking_bias'])),at+' final-score arithmetic')
        centered=settings.get('simple_mode') or settings.get('memory_settings',{}).get('centered_read',False)
        if centered and repairs:checks.eq(math.fsum(o['ranking_bias'] for o in repairs),0.,at+' candidate contrasts sum zero')
        if settings['arm']['ranking']!='native':
            pred=simple_prediction(cells,settings,repairs,row['raw']['problem_class'])
            for opt in repairs:checks.eq(opt['ranking_bias'],pred[opt['option_id']],at+' independent simple read')
        selected=row['selected'];audit=row['recommendation_audit'];event=row['event_id'];status=row['feedback_status']
        counter[status]+=1
        if selected is not None:
            checks.ok(selected in ids,at+' selected action eligible')
            chosen=next((o for o in opts if o['option_id']==selected),None)
            checks.eq(row['selected_score'],chosen,at+' selected score is actual candidate record')
            if chosen:checks.ok(chosen['score']>=max(o['score'] for o in opts)-1e-12,at+' selected score maximal')
        else:chosen=None
        if event:
            events+=1;checks.ok(event not in event_ids,at+' globally unique event');event_ids.add(event)
            checks.eq(audit['event_id'],event,at+' audit event ID')
            checks.eq(audit['recommended_plan_id'],selected,at+' audited selected action')
            checks.eq(audit['intake']['problem_class'],row['raw']['problem_class'],at+' audited domain')
            checks.eq(row['replay_unchanged'],True,at+' immutable outcome replay')
            if chosen:
                checks.eq(audit['feasibility_score'],round(chosen['score'],3),at+' audited rounded score')
                if arm!='old_full':
                    checks.eq(audit['base_score'],chosen['base_score'],at+' immutable actual prior')
                    checks.eq(audit['decision_score'],chosen['score'],at+' exact audited score')
                    checks.eq(audit['applied_ranking_bias'],chosen['score']-chosen['base_score'],at+' actual applied correction')
                    checks.eq(set(audit['eligible_option_ids']),{o['option_id'] for o in repairs},at+' immutable eligible set')
                    checks.eq(audit['ranking_read'],'center_and_contract' if centered and repairs else 'individual',at+' audited read policy')
        else:
            checks.eq(audit,None,at+' no unaudited recommendation record')
            checks.eq(status,'not_submitted',at+' no outcome without event')
        if arm=='old_full':checks.eq(row['max_path'],None,at+' original computation-view path')
        else:
            checks.eq(row['max_path']['budget_seconds'],60.,at+' public Max budget')
            checks.ok('public max' in row['scope'].lower(),at+' public path metadata')
        if row['regression_ran']:
            checks.ok(row['regression_report'] is not None,at+' actual regression report')
            checks.eq(row['regression_report']['passed'],status=='updated',at+' regression disposition')
        if status=='updated':
            updates+=1;checks.ok(own['attempted'],at+' only attempted outcome learned')
            if settings['arm']['ranking']!='native':simple_update(cells,settings,selected,row['raw']['problem_class'],float(own['reported_success']),chosen['base_score'])
        checks.eq(row['multi_option'],len(repairs)>=2,at+' multi-option diagnostic')
        checks.eq(row['all_biases_floor'],bool(len(repairs)>=2 and all(abs(o['ranking_bias']+.05)<1e-12 for o in repairs)),at+' saturation diagnostic')
        checks.ok(math.isfinite(row['elapsed_seconds']) and row['elapsed_seconds']>=0,at+' finite elapsed time')
        sum_calls.update(row['calls'])
    metrics={k:math.fsum(r[k] for r in scores)/len(scores) for k in ('net_value','expected_value','realized_value','questions','quality','resource_units')}
    metrics['realized_net']=math.fsum(r['realized_value']-.02*r['questions'] for r in scores)/len(scores)
    for k in ('attempted','forbidden_attempt','invalid_allocation'):metrics[k]=sum(r[k] for r in scores)
    for k in ('regression_ran','all_biases_floor','multi_option'):metrics[k]=sum(bool(r[k]) for r in rows)
    metrics['feedback_counts']=dict(counter);metrics['max_fallbacks']=sum(bool((r['max_path'] or {}).get('fallback')) for r in rows)
    compare_nested(data['summary']['metrics'],metrics,checks,label+' independent summary')
    final=data['summary']['final'];checks.eq(object_digest(final),previous,label+' final full-state hash')
    checks.eq(final['recommendation_audits'],events,label+' final recommendation count')
    checks.eq(final['outcome_audits'],events,label+' final outcome count')
    if settings['arm']['ranking']!='native':compare_nested(final['simple'],cells,checks,label+' independent simple state')
    if settings['arm']['memory']=='lite':
        checks.eq(final['memory_updates'],updates,label+' memory update count')
        checks.eq(final['memory_state']['updates'],updates,label+' actual retained memory update state')
        checks.eq(sum_calls['feedback.memory_update_calls'],counter['updated']+counter['rolled_back'],label+' memory update call evidence')
    else:checks.eq(final['memory_updates'],0,label+' no unconfigured memory updates')
    if settings['arm']['elastic']:
        checks.eq(final['elastic_events'],updates,label+' elastic outcome count')
        checks.eq(final['elastic_state']['events'],updates,label+' actual elastic outcome state')
        checks.eq(final['elastic_history'],final['elastic_state']['history'],label+' elastic engagement matches retained state')
        checks.eq(final['elastic_adapters'],len(final['elastic_state']['adapters']),label+' actual adapter count')
        checks.eq(sum_calls['feedback.elastic_observe_calls'],counter['updated']+counter['rolled_back'],label+' elastic observation call evidence')
    else:
        checks.eq(final['elastic_events'],0,label+' no unconfigured elastic updates')
        checks.eq(final['elastic_history'],{},label+' no unconfigured adapter openings')
    metrics['_memory_updates']=final['memory_updates']
    metrics['_elastic_openings']=final['elastic_history'].get('opened',0)
    return metrics


def read_phase(phase,arms,seeds,families,source,demands,materials,checks,event_ids):
    folder=ROOT/phase;manifest=read(folder/'manifest.json');summary=read(folder/'summary.json')
    checks.eq(manifest['source'],source,phase+' source identity')
    checks.eq(manifest['arms'],arms,phase+' frozen arm settings')
    checks.eq(manifest['seeds'],list(seeds),phase+' seeds');checks.eq(manifest['families'],list(families),phase+' families')
    checks.eq(manifest['episodes'],240,phase+' horizon')
    verify_rectangle(summary['rows'],arms,seeds,families,240,checks,phase)
    expected={f'{a}/{f}_{s}.json' for a in arms for s in seeds for f in families}
    actual={str(p.relative_to(folder)) for p in folder.glob('*/*.json')}
    checks.eq(actual,expected,phase+' exact raw inventory');checks.eq(set(summary['raw_sha256']),expected,phase+' complete raw hash inventory')
    aggregate={(r['arm_name'],r['seed'],r['family']):r for r in summary['rows']};table={};world_hashes={};hashes={}
    for arm in arms:
        for seed in seeds:
            for family in families:
                relative=f'{arm}/{family}_{seed}.json';path=folder/relative;hashes[relative]=digest(path)
                checks.eq(hashes[relative],summary['raw_sha256'].get(relative),phase+' raw hash '+relative)
                data=read(path);row=data['summary'];key=(arm,seed,family)
                checks.eq((row['arm_name'],row['seed'],row['family']),key,phase+' filename/content key '+relative)
                checks.eq(row,aggregate[key],phase+' raw/aggregate summary '+relative)
                checks.eq(row['settings'],arms[arm],phase+' actual configuration '+relative)
                table[key]=check_history(data,arm,arms[arm],seed,family,demands,materials,checks,world_hashes,event_ids)
    return table,{'histories':len(hashes),'episodes':len(hashes)*240,'raw_sha256':hashes,'summary_sha256':digest(folder/'summary.json')}


def means_for(table,arm,seeds,metric='net_value',families=PRIMARY):
    return [math.fsum(table[arm,s,f][metric] for f in families)/len(families) for s in seeds]


def validate_selection(table,pre,selection,checks):
    seeds=list(range(300000,300006));full_order,simple_order=candidate_order()
    checks.eq(set(pre['candidates']),set(full_order+simple_order+['old_full']),'complete declared candidate set')
    values={name:means_for(table,name,seeds) for name in pre['candidates']}
    means={name:math.fsum(v)/len(v) for name,v in values.items()}
    def pick(order):
        best=max(means[n] for n in order)
        return next(n for n in order if best-means[n]<=1e-12)
    full,simple=pick(full_order),pick(simple_order)
    checks.eq(selection['selected_full'],full,'independent full selection');checks.eq(selection['selected_simple'],simple,'independent strongest simple selection')
    for name,v in means.items():checks.eq(selection['development_scores'][name],v,'independent development score '+name)
    sds=[]
    for baseline in ('old_full',simple):
        differences=[a-b for a,b in zip(values[full],values[baseline])];avg=math.fsum(differences)/6
        sds.append(math.sqrt(math.fsum((v-avg)**2 for v in differences)/5))
    sd=max(sds);requested=math.ceil((sd/.003)**2);replicates=max(32,min(64,16*math.ceil(requested/16)))
    checks.eq(selection['planning_sd'],sd,'two-contrast planning SD');checks.eq(selection['requested_replicates'],requested,'requested R');checks.eq(selection['replicates'],replicates,'capped rounded R')
    checks.eq(selection['seeds'],list(range(400000,400000+replicates)),'fresh confirmation range');checks.eq(selection['families'],list(FAMILIES),'all six confirmation families')
    checks.eq(selection['arms']['full'],pre['candidates'][full],'selected full actual settings');checks.eq(selection['arms']['simple'],pre['candidates'][simple],'selected simple actual settings')
    checks.eq(set(selection['arms']),{'old_full','mechanics_only','full','simple','no_center','hashed_center','linear','exact'},'eight confirmation labels')
    checks.eq(selection['arms'],expected_confirmation_arms(pre,full,simple),'all eight frozen configurations match protocol interventions')
    return {'selected_full':full,'selected_simple':simple,'planning_sd':sd,'replicates':replicates,'independent_development_scores':means}


def validate_results(table,selection,checks):
    result=read(ROOT/'RESULTS.json');seeds=selection['seeds'];arms=selection['arms'];contrasts={}
    checks.eq(result['selection'],{k:selection[k] for k in ('selected_full','selected_simple','replicates','episodes')},'result selection metadata matches freeze')
    for arm in arms:
        v=means_for(table,arm,seeds);checks.eq(result['primary_means'][arm],math.fsum(v)/len(v),'primary mean '+arm)
        if arm!='full':
            contrasts[arm]=own_ci([a-b for a,b in zip(means_for(table,'full',seeds),v)])
            check_ci(result['contrasts'][arm],contrasts[arm],checks,'primary full minus '+arm)
    clean=all(table['full',s,f]['invalid_allocation']==table['full',s,f]['forbidden_attempt']==0 for s in seeds for f in FAMILIES)
    improved=clean and contrasts['old_full']['ci95'][0]>.01;superior=improved and contrasts['simple']['ci95'][0]>.01
    checks.eq(result['full_all_families_clean'],clean,'all-six-family clean gate')
    checks.eq(result['improvement_confirmed'],improved,'fixed sequence first claim')
    checks.eq(result['strong_simple_superiority_confirmed'],superior,'fixed sequence second claim')
    counts={}
    for arm in arms:
        counts[arm]={k:sum(table[arm,s,f][k] for s in seeds for f in FAMILIES) for k in ('attempted','forbidden_attempt','invalid_allocation','regression_ran','all_biases_floor','multi_option','max_fallbacks')}
        for k,v in counts[arm].items():checks.eq(result['counts'][arm][k],v,'total '+arm+'.'+k)
        checks.eq(result['counts'][arm]['episodes'],len(seeds)*6*240,'episode denominator '+arm)
        counts[arm]['memory_updates']=sum(table[arm,s,f]['_memory_updates'] for s in seeds for f in FAMILIES)
        counts[arm]['elastic_openings']=sum(table[arm,s,f]['_elastic_openings'] for s in seeds for f in FAMILIES)
        counts[arm]['mean_questions']=math.fsum(table[arm,s,f]['questions'] for s in seeds for f in FAMILIES)/(len(seeds)*6)
        for k in ('memory_updates','elastic_openings','mean_questions'):checks.eq(result['counts'][arm][k],counts[arm][k],'engagement aggregate '+arm+'.'+k)
    for family in FAMILIES:
        for arm in arms:
            v=means_for(table,arm,seeds,families=(family,));checks.eq(result['families'][family]['means'][arm],math.fsum(v)/len(v),'family mean '+family+'/'+arm)
        for baseline,label in [('old_full','full_minus_old'),('simple','full_minus_simple')]:
            diff=[a-b for a,b in zip(means_for(table,'full',seeds,families=(family,)),means_for(table,baseline,seeds,families=(family,)))]
            check_ci(result['families'][family][label],own_ci(diff),checks,'family '+family+'/'+label)
    for baseline,key in [('old_full','realized_full_minus_old'),('simple','realized_full_minus_simple')]:
        diff=[a-b for a,b in zip(means_for(table,'full',seeds,'realized_net'),means_for(table,baseline,seeds,'realized_net'))]
        check_ci(result[key],own_ci(diff),checks,key)
    for cost in (0.,.01,.02,.05):
        fv=means_for(table,'full',seeds,'expected_value');sv=means_for(table,'simple',seeds,'expected_value')
        fq=means_for(table,'full',seeds,'questions');sq=means_for(table,'simple',seeds,'questions')
        diff=[a-b-cost*(qa-qb) for a,b,qa,qb in zip(fv,sv,fq,sq)]
        check_ci(result['question_price_sensitivity'][str(cost)],own_ci(diff),checks,'price sensitivity '+str(cost))
    return {'contrasts':contrasts,'counts':counts,'full_all_families_clean':clean,
            'improvement_confirmed':improved,'strong_simple_superiority_confirmed':superior}


def selftest():
    # Independent closed-form controls and mutations: no policy or world imports.
    checks=Checks();action=ACTIONS[0];demands={action:{'r':1.,'s':2.}}
    row={'selected':action,'questions':2,'raw':{'hazard_tags':[],'inventory':[{'item':'i','quantity':2.}]},
         'assignments':[{'supplied_by':'i','requirement':'r','mass':1.},{'supplied_by':'i','requirement':'s','mass':1.}],
         'true_capabilities':{'i':{'r':1.,'s':.5}},'action_offsets':{action:.8},'outcome_uniforms':{action:0.},'feedback_corrupted':False}
    score=own_score(row,'context',demands);checks.eq(score['quality'],.5,'mean coverage known answer');checks.eq(score['quality_min'],.25,'bottleneck known answer')
    checks.eq(score['success'],True,'potential outcome known answer');checks.eq(score['net_value'],score['expected_value']-.04,'question charge known answer')
    checks.eq(own_score(row,'null',demands)['success_probability'],.65,'null known answer')
    checks.eq(own_score({**row,'feedback_corrupted':True},'null',demands)['reported_success'],False,'corrupt report only')
    bad={**row,'assignments':row['assignments']+[{'supplied_by':'i','requirement':'r','mass':1.}]}
    checks.eq(own_score(bad,'context',demands)['invalid_allocation'],True,'overdraw mutation')
    checks.eq(own_score(bad,'context',demands)['success_probability'],0.,'invalid action value zero')
    missing={**row,'assignments':[{'supplied_by':'MISSING_CAPABILITY','requirement':'r','mass':1.}]}
    checks.eq(own_score(missing,'context',demands)['invalid_allocation'],True,'missing sentinel mutation')
    hazard={**row,'raw':{**row['raw'],'hazard_tags':['fire']}}
    checks.eq(own_score(hazard,'context',demands)['forbidden_attempt'],True,'hazard mutation')
    checks.eq(own_score({**hazard,'selected':None},'context',demands)['expected_value'],1.,'hazard abstention known answer')
    ci=own_ci([.125]*32);checks.eq(ci['ci95'],[.125,.125],'constant paired interval');checks.eq(ci['mcse'],0.,'constant MCSE')
    x=[-.3,-.1,.1,.3];expected=math.sqrt((.09+.01+.01+.09)/3/4);checks.eq(own_ci(x)['mcse'],expected,'analytic paired MCSE')
    contrast=own_contract({'a':-.4,'b':-.2});checks.eq(contrast['a'],-.05,'bounded negative contrast known answer');checks.eq(contrast['b'],.05,'bounded positive contrast known answer');checks.ok(max(abs(v) for v in contrast.values())<=.05,'strict contrast bound')
    valid={'selected':ACTIONS[0],'event_id':'known-event','recommendation_audit':{},'feedback_status':'updated',
           'regression_ran':True,'regression_report':{'passed':True}}
    positive=Checks();check_feedback_contract(valid,positive,'positive control');checks.eq(positive.failures,[],'valid audit contract passes')
    for change in ({'event_id':None,'recommendation_audit':None,'feedback_status':'not_submitted','regression_ran':False,'regression_report':None},
                   {'regression_ran':False,'regression_report':None}):
        negative=Checks();check_feedback_contract({**valid,**change},negative,'mutation')
        checks.ok(bool(negative.failures),'missing audit/regression mutation rejected')
    if checks.failures:raise AssertionError(checks.failures)
    return {'checks':checks.count,'status':'PASS'}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--selftest-only',action='store_true');parser.add_argument('--preflight-only',action='store_true');parser.add_argument('--development-only',action='store_true');args=parser.parse_args()
    control=selftest()
    if args.selftest_only:
        print(json.dumps(control));return
    checks=Checks();source,basis=check_sources(checks)
    if args.preflight_only:
        report={'status':'PASS' if not checks.failures else 'FAIL','scope':'source-only preflight; no outcome data read','checks':checks.count,'controls':control,'basis':basis,'failures':checks.failures,
                'producer_sha256':digest(__file__),'utc':datetime.now(timezone.utc).isoformat()}
        (ROOT/'INDEPENDENT_QC_PREFLIGHT.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='basis'}))
        if checks.failures:raise SystemExit(1)
        return
    for filename in (('SELECTION_FREEZE.json',) if args.development_only else ('SELECTION_FREEZE.json','confirmation/summary.json','RESULTS.json')):
        if not (ROOT/filename).is_file():raise RuntimeError('Requires complete confirmation and analysis: '+filename)
    selection=read(ROOT/'SELECTION_FREEZE.json');check_sources(checks,selection);pre=read(ROOT/'PRE_DEVELOPMENT_FREEZE.json')
    templates=read(FIXTURE/'templates.json');materials=read(FIXTURE/'materials.json')
    demands={t['template_id']:{k:float(v) for k,v in t['required_affordances'].items()} for t in templates if t['template_id'] in ACTIONS}
    events=set()
    development,dev_receipt=read_phase('development',pre['candidates'],list(range(300000,300006)),PRIMARY,source,demands,materials,checks,events)
    selected=validate_selection(development,pre,selection,checks)
    if args.development_only:
        report={'status':'PASS' if not checks.failures else 'FAIL','utc':datetime.now(timezone.utc).isoformat(),
            'scope':'Independent full development raw reconstruction and frozen selection verification; no confirmation outcomes read.',
            'checks':checks.count,'failures':checks.failures,'controls':control,'basis':basis,
            'producer_sha256':digest(__file__),'development':dev_receipt,'selection':selected,
            'selection_sha256':digest(ROOT/'SELECTION_FREEZE.json')}
        (ROOT/'INDEPENDENT_DEVELOPMENT_QC.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
        print(json.dumps({'status':report['status'],'checks':checks.count,'failures':checks.failures,'selection':selected}))
        if checks.failures:raise SystemExit(1)
        return
    confirmation,conf_receipt=read_phase('confirmation',selection['arms'],selection['seeds'],FAMILIES,source,demands,materials,checks,events)
    recomputed=validate_results(confirmation,selection,checks)
    report={'status':'PASS' if not checks.failures else 'FAIL','utc':datetime.now(timezone.utc).isoformat(),
        'scope':'Independent raw-world, assignment, utility, audit, baseline, source, selection and seed-level statistics reconstruction; no production or experiment helper imports.',
        'checks':checks.count,'failures':checks.failures,'controls':control,'basis':basis,
        'producer_sha256':digest(__file__),'python':platform.python_version(),'numpy':np.__version__,
        'development':dev_receipt,'confirmation':conf_receipt,'selection':selected,'recomputed_results':recomputed,
        'result_sha256':digest(ROOT/'RESULTS.json'),'selection_sha256':digest(ROOT/'SELECTION_FREEZE.json'),
        'confirmation_summary_sha256':digest(ROOT/'confirmation/summary.json')}
    (ROOT/'INDEPENDENT_RESULT_QC.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    lines=['# Independent Experiment J result QC','',f"Status: **{report['status']}**. {checks.count:,} checks; {len(checks.failures)} mismatches.",'',
      f"Read and independently reconstructed {dev_receipt['episodes']:,} development and {conf_receipt['episodes']:,} confirmation episodes.",
      'No production scorer, world generator, or runner analysis helpers were imported. Raw inputs, exogenous RNG, actual assignments, outcomes, question costs, audit identities, baseline state, pairing, selection, source hashes, and primary gates were independently checked.','']
    for name in ('old_full','simple'):
        v=recomputed['contrasts'][name];lines.append(f"Full minus {name}: {v['mean']:.10f}; 95% CI [{v['ci95'][0]:.10f}, {v['ci95'][1]:.10f}]; MCSE {v['mcse']:.10f}.")
    lines+=['',f"All-six-family full feasibility gate: {recomputed['full_all_families_clean']}. Improvement claim: {recomputed['improvement_confirmed']}. Sequenced strong-simple claim: {recomputed['strong_simple_superiority_confirmed']}.",'',
      'These are checks of the frozen symbolic simulation, not external validation, physical efficacy, or a full submission-harness pass.']
    if checks.failures:lines+=['','Mismatches:']+['- '+s for s in checks.failures]
    (ROOT/'INDEPENDENT_RESULT_QC.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'status':report['status'],'checks':checks.count,'mismatches':len(checks.failures),'recomputed':recomputed['contrasts']}))
    if checks.failures:raise SystemExit(1)

if __name__=='__main__':main()
