"""Independent displayed-number checks; no report-generator helper imports."""
from decimal import Decimal, ROUND_HALF_EVEN
import hashlib,json,re
from pathlib import Path
from datetime import datetime,timezone
HERE=Path(__file__).resolve().parent;PAPER=HERE.parent

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def number(value,places=4,signed=False):
    rounded=Decimal(str(value)).quantize(Decimal(1).scaleb(-places),rounding=ROUND_HALF_EVEN)
    prefix='$-$' if rounded<0 else '$+$' if signed and rounded>0 else ''
    return prefix+format(abs(rounded),f'.{places}f')
def interval(values):
    return ' to '.join(number(v,5 if 0<abs(v)<.00005 else 4,True) for v in values)
checks=[];failures=[]
def eq(have,want,label):
    checks.append(label)
    if have!=want:failures.append({'check':label,'observed':have,'expected':want})

r=read(HERE/'RESULTS.json');s=read(HERE/'SELECTION_FREEZE.json');qc=read(HERE/'INDEPENDENT_RESULT_QC.json')
eq(qc['status'],'PASS','raw independent QC passed')
for field,path in [('producer_sha256',HERE/'independent_qc.py'),('result_sha256',HERE/'RESULTS.json'),('selection_sha256',HERE/'SELECTION_FREEZE.json'),('confirmation_summary_sha256',HERE/'confirmation/summary.json')]:
    eq(sha(path),qc[field],'independent receipt exact basis '+field)
completion=json.loads((HERE/'report.log').read_text().strip().splitlines()[-1])
eq(completion,{'outputs':6,'histories':1536,'episodes':368640},'report producer completed')
summary=read(HERE/'confirmation/summary.json');rows=summary['rows'];primary=('null','context','drift')
expected={'JReplicates':str(s['replicates']),'JHistories':format(len(rows),','),'JTotalEpisodes':format(sum(v['episodes'] for v in rows),','),
 'JFullRate':str(s['arms']['full']['eta']),'JSimpleRate':str(s['arms']['simple']['eta']),
 'JFullMean':number(r['primary_means']['full']),'JOldMean':number(r['primary_means']['old_full']),'JSimpleMean':number(r['primary_means']['simple']),
 'JFullInvalid':str(r['counts']['full']['invalid_allocation']),'JOldInvalid':str(r['counts']['old_full']['invalid_allocation']),
 'JFullEpisodes':format(r['counts']['full']['episodes'],','),'JFullUpdates':format(r['counts']['full']['memory_updates'],','),'JFullOpenings':str(r['counts']['full']['elastic_openings'])}
for arm,token in [('old_full','Old'),('simple','Simple'),('mechanics_only','Mechanics'),('no_center','NoCenter'),('hashed_center','Hashed'),('linear','Linear'),('exact','Exact')]:
    v=r['contrasts'][arm]
    expected['J'+token+'Difference']=number(v['mean'],signed=True)
    expected['J'+token+'CI']=interval(v['ci95'])
    expected['J'+token+'MCSE']=number(v['mcse'],5)
for family,token in [('null','Null'),('context','Context'),('drift','Drift'),('stress','Stress'),('shared','Shared'),('asynchronous','Asynchronous')]:
    v=r['families'][family]['full_minus_simple'];expected['J'+token+'Difference']=number(v['mean'],signed=True);expected['J'+token+'CI']=interval(v['ci95'])
for arm,token in [('old','Old'),('simple','Simple')]:
    v=r['realized_full_minus_'+arm];expected['JRealized'+token+'Difference']=number(v['mean'],signed=True);expected['JRealized'+token+'CI']=interval(v['ci95'])
primary_denominators={}
for arm,token in [('old_full','Old'),('full','Full'),('no_center','NoCenter')]:
    chosen=[v for v in rows if v['arm_name']==arm and v['family'] in primary]
    numerator=sum(v['metrics']['all_biases_floor'] for v in chosen);denominator=sum(v['metrics']['multi_option'] for v in chosen)
    expected['J'+token+'FloorPercent']=format(Decimal(numerator)*100/Decimal(denominator),'.1f')
    primary_denominators[arm]={'floor_episodes':numerator,'multi_eligible_episodes':denominator}
text=(PAPER/'results/followup_numbers.tex').read_text()
parsed=re.findall(r'^\\newcommand\{\\([A-Za-z]+)\}\{([^\n]*)\}$',text,re.M)
actual=dict(parsed);eq(len(actual),len(parsed),'no duplicate macros');eq(set(actual),set(expected),'complete macro inventory')
for key,want in expected.items():eq(actual.get(key),want,'macro '+key)

def table(path):
    return [[c.strip() for c in line.strip()[:-2].split('&')] for line in path.read_text().splitlines() if line.strip().endswith('\\\\')]
arm_names=[('old_full','Original full'),('mechanics_only','Mechanics/audit only'),('full','Revised full'),('simple','Selected simple'),('no_center','Full, independent clipping'),('hashed_center','Full, hashed features'),('linear','Full, linear memory'),('exact','Full, exact allocation')]
arm_table=table(PAPER/'results/table_followup_arms.tex');eq(len(arm_table),8,'eight arm table rows')
for cells,(arm,label) in zip(arm_table,arm_names):
    v=r['contrasts'].get(arm);want=[label,number(r['primary_means'][arm]),number(v['mean'],signed=True) if v else '--',interval(v['ci95']) if v else '--']
    eq(len(cells),len(want),'arm table column count '+arm)
    for i,(a,b) in enumerate(zip(cells,want)):eq(a,b,f'arm table {arm} column {i}')
family_names=[('null','Null'),('context','Context'),('drift','Drift and return'),('stress','Stress'),('shared','Shared preference'),('asynchronous','Asynchronous drift')]
family_table=table(PAPER/'results/table_followup_families.tex');eq(len(family_table),6,'six family table rows')
for cells,(family,label) in zip(family_table,family_names):
    v=r['families'][family];c=v['full_minus_simple'];want=[label]+[number(v['means'][a]) for a in ('old_full','full','simple')]+[number(c['mean'],signed=True),interval(c['ci95'])]
    eq(len(cells),len(want),'family table column count '+family)
    for i,(a,b) in enumerate(zip(cells,want)):eq(a,b,f'family table {family} column {i}')
context_upper=actual['JContextCI'].split(' to ')[1]
eq(context_upper,'$-$0.00003','near-zero context upper limit retains negative sign at fifth decimal')
questions={(row['arm_name'],row['seed'],row['family']):row['metrics']['questions'] for row in rows}
for seed in s['seeds']:
    for family in primary:eq(questions['full',seed,family],questions['simple',seed,family],f'exact primary question count {seed}/{family}')
for cost in ('0.0','0.01','0.05'):
    sensitivity=r['question_price_sensitivity'][cost];primary_contrast=r['contrasts']['simple']
    eq(number(sensitivity['mean'],signed=True),number(primary_contrast['mean'],signed=True),'unchanged displayed price mean '+cost)
    eq(interval(sensitivity['ci95']),interval(primary_contrast['ci95']),'unchanged displayed price CI '+cost)
    eq(number(sensitivity['mcse'],5),number(primary_contrast['mcse'],5),'unchanged displayed price MCSE '+cost)
results_text=(PAPER/'experiment_j_results.tex').read_text();appendix_text=(PAPER/'experiment_j_appendix.tex').read_text()
eq('Differences are revised full minus the listed arm' in results_text,True,'arm table direction stated')
eq('Differences are revised full minus selected simple' in appendix_text,True,'family table direction stated')
eq(r['improvement_confirmed'],True,'text first criterion passes');eq(r['strong_simple_superiority_confirmed'],False,'text second criterion fails')
eq(all(v['invalid_allocation']==v['forbidden_attempt']==0 for k,v in r['counts'].items() if k!='old_full'),True,'all revised-arm violation statement')
eq(all(v['max_fallbacks']==0 for k,v in r['counts'].items() if k!='old_full'),True,'all revised-arm timeout/fallback statement')
manifest=read(PAPER/'results/followup_report_manifest.json')
paths=[PAPER/'results'/n for n in ('followup_numbers.tex','table_followup_arms.tex','table_followup_families.tex')]
for path in paths:eq(sha(path),manifest['output'][str(path.relative_to(PAPER))],'generated artifact hash '+path.name)
report={'status':'PASS' if not failures else 'FAIL','utc':datetime.now(timezone.utc).isoformat(),'checks':len(checks),'failures':failures,
 'scope':'Independent exact displayed values and rounding for all generated J macros and both tables, from independently verified results. No raw outcome QC repeated.',
 'macro_count':len(actual),'arm_table_rows':len(arm_table),'family_table_rows':len(family_table),'primary_floor_denominators':primary_denominators,
 'context_upper_endpoint_display':context_upper,'basis_sha256':{str(path.relative_to(PAPER)):sha(path) for path in [HERE/'RESULTS.json',HERE/'SELECTION_FREEZE.json',HERE/'INDEPENDENT_RESULT_QC.json',HERE/'confirmation/summary.json',PAPER/'experiment_j_results.tex',PAPER/'experiment_j_appendix.tex',*paths]},
 'producer_sha256':sha(__file__),'interpretive_review':'J results preserve the failed simple-superiority criterion, pointwise ablation scope, lack of demonstrated hidden-layer/encoding/allocator advantage, secondary shared-regime limit, and nonphysical utility interpretation.'}
(HERE/'REPORT_NUMBER_QC.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
print(json.dumps({k:v for k,v in report.items() if k not in ('basis_sha256','interpretive_review','failures')},indent=2))
if failures:
    print(json.dumps(failures,indent=2));raise SystemExit(1)
