#!/usr/bin/env python3
"""Post hoc development diagnosis; reads but never alters frozen Experiment I."""
import collections, hashlib, json, math, pathlib, statistics, sys
ROOT=pathlib.Path(__file__).resolve().parents[2]
OLD=ROOT/'manuscript/full_system_2026-11-03'
OUT=pathlib.Path(__file__).resolve().parent
ARMS=['full','simple','exact','native_core','frozen','no_adaptive','contrasts']
FAMILIES=['null','context','drift','stress']
ACTIONS=['temporary_hose_wrap','duct_tape_only_patch','improvised_insulation']

def summary(rows):
    r=collections.Counter(); bias=[]; spreads=[]; bases=[]; counts=collections.Counter()
    for x in rows:
        r['episodes']+=1
        for key in ['expected_value','net_value','questions','quality','invalid_allocation','attempted','elapsed_seconds']:
            r[key]+=x[key]
        opts=[a for a in x['eligible'] if not a['fallback']]
        counts[str(x['selected'])]+=1
        if not opts: continue
        r['eligible_episodes']+=1
        r['eligible_candidates']+=len(opts)
        b=[a['ranking_bias'] for a in opts]
        bias.extend(b)
        for val in b:
            r['negative_saturated_candidates']+=val<=-.05+1e-10
            r['positive_saturated_candidates']+=val>=.05-1e-10
        if len(opts)>1:
            r['multi_eligible']+=1
            r['all_negative_saturated']+=all(v<=-.05+1e-10 for v in b)
            r['all_equal_bias']+=max(b)-min(b)<=1e-10
            spreads.append(max(b)-min(b))
        preferred=max(x['action_offsets'],key=x['action_offsets'].get)
        if any(a['option_id']==preferred for a in opts):
            r['preferred_eligible']+=1
            r['preferred_selected']+=x['selected']==preferred
            bestbase=max(a['base_score'] for a in opts)
            pref=next(a for a in opts if a['option_id']==preferred)
            bases.append(bestbase-pref['base_score'])
        r['base_leader_selected']+=x['selected']==max(opts,key=lambda a:a['base_score'])['option_id']
    n=r['episodes']; den=r['eligible_candidates']; mult=r['multi_eligible']; pref=r['preferred_eligible']
    return {'n':n,'means':{k:r[k]/n for k in ['expected_value','net_value','questions','quality','attempted','elapsed_seconds']},
      'invalid':r['invalid_allocation'],'action_counts':dict(counts),
      'eligible_episodes':r['eligible_episodes'],'multi_eligible':mult,'candidate_count':den,
      'negative_saturation_rate':r['negative_saturated_candidates']/den if den else None,
      'positive_saturation_rate':r['positive_saturated_candidates']/den if den else None,
      'all_negative_saturated_rate':r['all_negative_saturated']/mult if mult else None,
      'equal_bias_rate':r['all_equal_bias']/mult if mult else None,
      'mean_bias':statistics.mean(bias) if bias else None,
      'mean_bias_spread_multi':statistics.mean(spreads) if spreads else None,
      'preferred_eligible':pref,'preferred_selected_rate':r['preferred_selected']/pref if pref else None,
      'base_leader_selected_rate':r['base_leader_selected']/r['eligible_episodes'] if r['eligible_episodes'] else None,
      'mean_best_base_minus_preferred':statistics.mean(bases) if bases else None}

def main():
    result={'scope':'Post hoc exploratory development using spent Experiment I confirmation data; no new confirmation.',
            'source_sha256':{},'families':{},'paired_paths':{},'states':{}}
    cache={}
    for family in FAMILIES:
        result['families'][family]={}
        for arm in ARMS:
            histories=[]
            for seed in range(200000,200032):
                p=OLD/'confirmation'/arm/f'{family}_{seed}.json';data=p.read_bytes()
                result['source_sha256'][str(p.relative_to(ROOT))]=hashlib.sha256(data).hexdigest()
                h=json.loads(data);cache[arm,family,seed]=h;histories.append(h)
            rows=[r for h in histories for r in h['episodes']]
            result['families'][family][arm]={'all':summary(rows), 'phase':{str(i):summary([r for r in rows if r['index']//80==i]) for i in range(3)},
                'domains':{d:summary([r for r in rows if r['domain']==d]) for d in sorted({r['domain'] for r in rows})}}
            finals=[h['summary']['final'] for h in histories]
            result['states'].setdefault(family,{})[arm]={
                'elastic_opened_total':sum(f['elastic_history'].get('opened',0) for f in finals),
                'histories_with_opening':sum(f['elastic_history'].get('opened',0)>0 for f in finals),
                'elastic_final_abs_bias_max':max([abs(v) for f in finals for v in f['elastic_biases'].values()] or [0]),
                'native_final_abs_bias_max':max([abs(v) for f in finals for v in f['adaptive']['ranking_bias'].values()] or [0]),
                'memory_updates_total':sum(f['memory_updates'] for f in finals)}
        for first,second in [('full','simple'),('exact','simple'),('full','contrasts')]:
            pairs=[(a,b) for seed in range(200000,200032) for a,b in zip(cache[first,family,seed]['episodes'],cache[second,family,seed]['episodes'])]
            result['paired_paths'].setdefault(family,{})[f'{first}_vs_{second}']={
                'n':len(pairs),'same_selection':sum(a['selected']==b['selected'] for a,b in pairs),
                'same_question_count':sum(a['questions']==b['questions'] for a,b in pairs),
                'same_question_order':sum(a['question_ids']==b['question_ids'] for a,b in pairs),
                'same_eligible_ids':sum(sorted(x['option_id'] for x in a['eligible'])==sorted(x['option_id'] for x in b['eligible']) for a,b in pairs),
                'expected_value_difference':statistics.mean(a['expected_value']-b['expected_value'] for a,b in pairs),
                'question_cost_difference':-.02*statistics.mean(a['questions']-b['questions'] for a,b in pairs)}
    (OUT/'I_DIAGNOSTIC.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    for family in FAMILIES:
        print(family)
        for arm in ['full','simple','exact','native_core']:
            d=result['families'][family][arm]['all'];s=result['states'][family][arm]
            print(arm, 'net',round(d['means']['net_value'],5),'pref',round(d['preferred_selected_rate'],3),'sat-',round(d['negative_saturation_rate'],3),'all_sat-',round(d['all_negative_saturated_rate'],3),'baseleader',round(d['base_leader_selected_rate'],3),'elastic',s['elastic_opened_total'],s['elastic_final_abs_bias_max'])
        print(result['paired_paths'][family])
if __name__=='__main__':main()
