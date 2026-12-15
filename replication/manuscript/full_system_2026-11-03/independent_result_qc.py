"""Independent result reader: imports no Experiment-I or production scoring code.

Run --preflight-only while confirmation is running; the default requires its
complete summary and verifies every raw episode. This file is deliberately
outside the frozen analysis-source glob.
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

ROOT = Path(__file__).resolve().parent
MANUSCRIPT = ROOT.parent
ACTIONS = ('temporary_hose_wrap', 'duct_tape_only_patch', 'improvised_insulation')
PRIMARY = ('null', 'context', 'drift')
FAMILIES = PRIMARY + ('stress',)
DOMAINS = ('fluid_leak', 'mechanical_binding', 'cold_exposure')
TOL = 2e-11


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


def frozen_sources(checks):
    pre = read(ROOT / 'PRE_DEVELOPMENT_FREEZE.json')
    freeze = read(ROOT / 'SELECTION_FREEZE.json')
    run = read(ROOT / 'confirmation/run_manifest.json')
    fixture_manifest = read(ROOT / 'fixture/fixture_manifest.json')
    runtime = Path(fixture_manifest['runtime_root'])
    source = freeze['source']
    file_count = 0
    for field in ('analysis', 'runtime_files', 'fixture_files', 'checkpoint_sha256'):
        checks.eq(pre['source'][field], source[field], 'predevelopment vs selection ' + field)
        checks.eq(run['source'][field], source[field], 'confirmation vs selection ' + field)
    for group, base in (('analysis', MANUSCRIPT), ('runtime_files', runtime), ('fixture_files', ROOT / 'fixture')):
        for name, expected in source[group].items():
            path = base / name
            checks.ok(path.is_file(), 'source exists: ' + str(path))
            if path.is_file():
                checks.eq(digest(path), expected, 'source hash: ' + str(path))
            file_count += 1
    checkpoint_config = read(runtime / 'config/hope_block.json')['checkpoint']
    checkpoint = Path.home() / '.cache/macgyver-bot' / checkpoint_config
    checks.eq(digest(checkpoint), source['checkpoint_sha256'], 'actual configured checkpoint hash')
    checks.eq(digest(ROOT / 'development/summary.json'), freeze['development_sha256'], 'development summary hash')
    checks.eq(digest(ROOT / 'fixture/fixture_manifest.json'), run['fixture_sha256'], 'run fixture manifest hash')
    checks.eq(digest(ROOT / 'PROTOCOL.md'), pre['protocol_sha256'], 'predevelopment protocol hash')
    controls = read(ROOT / 'WORLD_CONTROLS.json')
    checks.eq(controls['world']['known_answer_checks'], 29, 'world known-answer count')
    checks.eq(controls['fixture_sha256'], run['fixture_sha256'], 'controls used final fixture')
    templates = read(ROOT / 'fixture/templates.json')
    demands = {t['template_id']: {r: float(v) for r, v in t['required_affordances'].items()}
               for t in templates if t['template_id'] in ACTIONS}
    checks.eq(demands, run['demands'], 'actual fixture demands match run declaration')
    checks.eq(run['arms'], freeze['arms'], 'run arm configurations')
    for field in ('seeds', 'families', 'episodes'):
        checks.eq(run[field], freeze[field], 'run frozen ' + field)
    dev = read(ROOT / 'development/run_manifest.json')
    dev_done = read(ROOT / 'development/summary.json')['completed_utc']
    parse = datetime.fromisoformat
    checks.ok(parse(pre['frozen_utc']) <= parse(dev['started_utc']), 'predevelopment freeze predates development')
    checks.ok(parse(dev_done) <= parse(freeze['frozen_utc']) <= parse(run['started_utc']), 'selection between completed development and confirmation')
    return {'checked_source_files': file_count, 'runtime_root': str(runtime),
            'source': source, 'selection_sha256': digest(ROOT / 'SELECTION_FREEZE.json'),
            'predevelopment_sha256': digest(ROOT / 'PRE_DEVELOPMENT_FREEZE.json'),
            'run_manifest_sha256': digest(ROOT / 'confirmation/run_manifest.json')}, freeze, run, demands


def own_ci(values):
    x = np.array(values, dtype=float)
    if x.ndim != 1 or len(x) < 2 or not np.isfinite(x).all():
        raise ValueError('Need at least two finite independent replicate differences')
    rng = np.random.default_rng(900001)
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


def verify_development(freeze, checks):
    pre = read(ROOT / 'PRE_DEVELOPMENT_FREEZE.json')
    rows = read(ROOT / 'development/summary.json')['rows']
    names = list(pre['candidates'])
    seeds = list(range(100000, 100006))
    verify_rectangle(rows, names, seeds, PRIMARY, 120, checks, 'development')
    table = {(r['arm_name'], r['seed'], r['family']): r['metrics']['net_value'] for r in rows}
    values = {name: [math.fsum(table[name, seed, family] for family in PRIMARY) / 3 for seed in seeds]
              for name in names}
    means = {name: math.fsum(v) / len(v) for name, v in values.items()}
    def pick(order):
        largest = max(means[n] for n in order)
        return next(n for n in order if largest - means[n] <= 1e-12)
    full = pick(('full_lite', 'full_hope'))
    simple = pick(('simple_frozen', 'simple_mean', 'simple_ema_0.01', 'simple_ema_0.1',
                   'simple_keyed_ema_0.01', 'simple_keyed_ema_0.1', 'simple_ucb'))
    checks.eq(full, freeze['selected_full'], 'independent development full selection')
    checks.eq(simple, freeze['selected_simple'], 'independent development simple selection')
    for name in names:
        checks.eq(means[name], freeze['development_scores'][name], 'development score ' + name)
    diff = [a - b for a, b in zip(values[full], values[simple])]
    center = math.fsum(diff) / len(diff)
    sd = math.sqrt(math.fsum((x - center) ** 2 for x in diff) / (len(diff) - 1))
    requested = math.ceil((sd / .005) ** 2)
    count = min(64, max(32, 16 * math.ceil(requested / 16)))
    checks.eq(sd, freeze['paired_development_sd'], 'development paired SD')
    checks.eq(requested, freeze['requested_replicates'], 'requested replication count')
    checks.eq(count, freeze['replicates'], 'capped replication count')
    return {'selected_full': full, 'selected_simple': simple, 'sd': sd, 'requested': requested, 'replicates': count}


def check_ci(have, want, checks, label):
    for field in ('mean', 'mcse', 'replicates'):
        checks.eq(have[field], want[field], label + '.' + field)
    for k in range(2):
        checks.eq(have['ci95'][k], want['ci95'][k], label + '.ci95.' + str(k))


def complete_qc(checks, freeze, run, demands):
    phase = ROOT / 'confirmation'
    summary = read(phase / 'summary.json')
    arms, seeds, families, length = list(freeze['arms']), freeze['seeds'], freeze['families'], freeze['episodes']
    verify_rectangle(summary['rows'], arms, seeds, families, length, checks, 'confirmation')
    metadata = {(r['arm_name'], r['seed'], r['family']): r for r in summary['rows']}
    expected_files = {phase / arm / f'{family}_{seed}.json' for arm, seed, family in itertools.product(arms, seeds, families)}
    checks.eq(set(phase.glob('*/*.json')), expected_files, 'raw file matrix')
    shared_worlds, all_events = {}, set()
    metrics, file_hashes = {}, {}
    totals = {name: Counter() for name in arms}
    runtime_seconds = {name: [] for name in arms}
    episode_count = 0
    mean_fields = ('expected_value', 'realized_value', 'net_value', 'questions', 'quality', 'resource_units')
    count_fields = ('attempted', 'forbidden_attempt', 'invalid_allocation', 'unavailable_edge', 'regression_ran')
    for history_index, key in enumerate(sorted(metadata)):
        arm, seed, family = key
        path = phase / arm / f'{family}_{seed}.json'
        obj = read(path)
        row_summary, records = obj['summary'], obj['episodes']
        checks.eq(row_summary, metadata[key], 'raw/complete summary ' + str(key))
        checks.eq(row_summary['settings'], freeze['arms'][arm], 'history frozen settings ' + str(key))
        checks.eq(len(records), length, 'history actual length ' + str(key))
        checks.eq([r['index'] for r in records], list(range(length)), 'complete episode index ' + str(key))
        recomputed = []
        actions, feedback = Counter(), Counter()
        baseline = {}
        baseline_kind = freeze['arms'][arm]['arm']['ranking']
        previous_after = None
        event_count = 0
        for r in records:
            tag = f'{arm}/{seed}/{family}/{r["index"]}'
            expected = own_score(r, family, demands)
            for field, value in expected.items():
                checks.eq(r[field], value, tag + '.' + field)
            checks.eq(r['domain'], r['raw']['problem_class'], tag + '.domain')
            checks.eq(len(r['question_ids']), r['questions'], tag + '.question count')
            checks.eq(len(set(r['question_ids'])), r['questions'], tag + '.no repeated questions')
            for q in r['question_ids']:
                checks.eq(r['resolved_raw'].get(q), r['answers'][q], tag + '.answered ' + q)
            checks.eq(r['anchor_unchanged'], True, tag + '.anchor invariant')
            if r['event_id'] is not None:
                checks.ok(r['event_id'] not in all_events, tag + '.unique recommendation event')
                all_events.add(r['event_id']); event_count += 1
                checks.eq(r['replay_unchanged'], True, tag + '.replay invariant')
            if previous_after is not None:
                checks.eq(r['before_state_sha256'], previous_after, tag + '.state hash continuity')
            previous_after = r['after_state_sha256']
            for value in (r['before_state_sha256'], r['after_state_sha256']):
                checks.ok(isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value), tag + '.state hash format')
            expected_regression = r['feedback_status'] in ('updated', 'rolled_back')
            checks.eq(r['regression_ran'], expected_regression, tag + '.regression/status consistency')
            if expected_regression:
                checks.ok(isinstance(r['regression_report'], dict), tag + '.regression report retained')
            if r['selected'] in ACTIONS:
                checks.ok(r['event_id'] is not None, tag + '.attempt has recommendation audit')
            common = {field: r[field] for field in ('raw', 'answers', 'true_capabilities', 'action_offsets',
                       'outcome_uniforms', 'feedback_corrupted', 'forbidden')}
            world_key = (seed, family, r['index'])
            fingerprint = object_digest(common)
            if world_key in shared_worlds:
                checks.eq(fingerprint, shared_worlds[world_key], tag + '.same exogenous world across arms')
            else:
                shared_worlds[world_key] = fingerprint
            token = f'macgyver-I-v1|{seed}|{family}|{r["index"]}|feedback'.encode()
            feedback_rng = np.random.default_rng(int.from_bytes(hashlib.sha256(token).digest()[:16], 'big'))
            checks.eq(r['feedback_corrupted'], family == 'stress' and bool(feedback_rng.random() < .15), tag + '.feedback corruption draw')
            preference_token = f'macgyver-I-v1|{seed}|{family}|0|preferences'.encode()
            preference_rng = np.random.default_rng(int.from_bytes(hashlib.sha256(preference_token).digest()[:16], 'big'))
            preferred = int(preference_rng.permutation(3)[DOMAINS.index(r['domain'])])
            if family == 'drift' and length // 3 <= r['index'] < 2 * length // 3:
                preferred = (preferred + 1) % 3
            for j, action in enumerate(ACTIONS):
                checks.eq(r['action_offsets'][action], .8 if j == preferred else -.4, tag + '.exogenous action offset ' + action)
            # Check every stored action-specific potential outcome independently.
            for action in ACTIONS:
                token = f'macgyver-I-v1|{seed}|{family}|{r["index"]}|outcome:{action}'.encode()
                generator = np.random.default_rng(int.from_bytes(hashlib.sha256(token).digest()[:16], 'big'))
                checks.eq(r['outcome_uniforms'][action], float(generator.random()), tag + '.potential draw ' + action)
            if arm == 'full':
                checks.ok(r['oracle_value'] >= expected['expected_value'] - 1e-9 and .25 - 1e-12 <= r['oracle_value'] <= 1 + 1e-12, tag + '.resource ceiling dominance/range')
            else:
                checks.eq(r['oracle_value'], None, tag + '.no duplicate LP work')
            if expected['attempted'] and r['feedback_status'] == 'updated' and baseline_kind in ('ema', 'keyed_ema', 'keyed_mean_unbounded', 'keyed_ucb'):
                action, domain = r['selected'], r['domain']
                item = action if baseline_kind == 'ema' else action + '|' + domain
                state = baseline.setdefault(item, {'n': 0, 'sum': 0., 'bias': 0., 'domain': domain, 'plan_id': action})
                rate = freeze['arms'][arm]['ema_rate']
                state['n'] += 1; state['sum'] += float(expected['reported_success'])
                state['bias'] = max(-.05, min(.05, (1-rate)*state['bias'] + rate*(float(expected['reported_success']) - r['selected_score']['base_score'])))
            expected['regression_ran'] = r['regression_ran']
            recomputed.append(expected)
            actions[r['selected'] or 'no_action'] += 1
            feedback[r['feedback_status']] += 1
            runtime_seconds[arm].append(r['elapsed_seconds'])
            totals[arm]['episodes'] += 1
            for field in count_fields:
                totals[arm][field] += int(bool(expected[field]))
            totals[arm]['questions'] += r['questions']
            episode_count += 1
        actual_metrics = {field: math.fsum(float(r[field]) for r in recomputed) / length for field in mean_fields}
        actual_metrics.update({field: sum(bool(r[field]) for r in recomputed) for field in count_fields})
        actual_metrics['realized_net'] = math.fsum(r['realized_value'] - .02*r['questions'] for r in recomputed) / length
        actual_metrics['action_counts'], actual_metrics['feedback_counts'] = dict(actions), dict(feedback)
        actual_metrics['multi_option_episodes'] = sum(sum(x['option_id'] in ACTIONS for x in r['eligible']) >= 2 for r in records)
        for field, value in actual_metrics.items():
            checks.eq(row_summary['metrics'][field], value, str(key) + '.summary.' + field)
        final = row_summary['final']
        checks.eq(final['recommendation_audits'], event_count, str(key) + '.audit count')
        checks.eq(final['outcome_audits'], event_count, str(key) + '.outcome audit count')
        checks.eq(final['processed_events'], event_count, str(key) + '.processed event count')
        checks.eq(set(final['simple']), set(baseline), str(key) + '.simple learner cells')
        for cell, wanted in baseline.items():
            for field, value in wanted.items():
                checks.eq(final['simple'][cell][field], value, str(key) + '.independent baseline replay.' + cell + '.' + field)
        metrics[key] = actual_metrics
        file_hashes[str(path.relative_to(ROOT))] = digest(path)
        if (history_index + 1) % 112 == 0:
            print(json.dumps({'independent_histories_checked': history_index + 1, 'episodes_checked': episode_count, 'mismatches': len(checks.failures)}), flush=True)
    checks.eq(episode_count, len(arms)*len(seeds)*len(families)*length, 'total scoreboard episodes')
    def vector(arm, field='net_value', family_set=PRIMARY):
        return [math.fsum(metrics[arm, s, f][field] for f in family_set) / len(family_set) for s in seeds]
    difference = [a-b for a,b in zip(vector('full'), vector('simple'))]
    primary = own_ci(difference)
    family_results = {f: own_ci([metrics['full',s,f]['net_value']-metrics['simple',s,f]['net_value'] for s in seeds]) for f in families}
    clean = totals['full']['forbidden_attempt'] == 0 and totals['full']['invalid_allocation'] == 0
    superior = primary['ci95'][0] > .01 and clean
    actual_results = read(ROOT / 'RESULTS.json') if (ROOT / 'RESULTS.json').exists() else None
    if actual_results is not None:
        check_ci(actual_results['primary'], primary, checks, 'official primary')
        checks.eq(actual_results['practical_superiority'], superior, 'official complete superiority gate')
        checks.eq(actual_results['full_all_families_conservation_and_hazard_clean'], clean, 'official all-family safety gate')
        for arm in arms:
            checks.eq(actual_results['primary_arm_means'][arm], math.fsum(vector(arm))/len(seeds), 'official primary mean ' + arm)
            for field in ('episodes', 'attempted', 'forbidden_attempt', 'invalid_allocation', 'regression_ran'):
                checks.eq(actual_results['counts'][arm][field], totals[arm][field], 'official count ' + arm + '.' + field)
        for f in families:
            check_ci(actual_results['families'][f]['full_minus_simple'], family_results[f], checks, 'official family ' + f)
        check_ci(actual_results['realized_primary_difference'], own_ci([a-b for a,b in zip(vector('full','realized_net'),vector('simple','realized_net'))]), checks, 'official realized primary')
        for cost in (0., .01, .02, .05):
            diff = [fv - cost*fq - sv + cost*sq for fv,fq,sv,sq in zip(vector('full','expected_value'),vector('full','questions'),vector('simple','expected_value'),vector('simple','questions'))]
            check_ci(actual_results['sensitivity_question_cost'][str(cost)], own_ci(diff), checks, 'official cost ' + str(cost))
    return {'histories': len(metadata), 'episodes': episode_count, 'shared_exogenous_worlds': len(shared_worlds),
            'unique_recommendation_events': len(all_events), 'primary': primary, 'primary_seed_differences': difference,
            'per_family_full_minus_simple': family_results, 'all_four_families_clean': clean,
            'practical_superiority': superior, 'counts': {k:dict(v) for k,v in totals.items()},
            'policy_runtime_seconds': {arm: {'mean': float(np.mean(v)), 'p50': float(np.quantile(v,.5)), 'p95':float(np.quantile(v,.95)), 'sum':math.fsum(v)} for arm,v in runtime_seconds.items()},
            'official_results_compared': actual_results is not None, 'raw_file_sha256': file_hashes,
            'complete_summary_sha256': digest(phase/'summary.json')}


def selftest():
    assert own_ci([.02]*8)['ci95'] == [.02,.02]
    symmetric = own_ci([-.1,0,.1])
    assert math.isclose(symmetric['mcse'], math.sqrt(.01/3), abs_tol=1e-14)
    assert np.allclose(symmetric['ci95'],[-.1,.1],atol=1e-14)
    base = {'selected':ACTIONS[0], 'questions':1, 'raw':{'inventory':[{'item':'x','quantity':1}], 'hazard_tags':[]},
            'assignments':[{'supplied_by':'x','requirement':'r','mass':1}], 'true_capabilities':{'x':{'r':1}},
            'action_offsets':{ACTIONS[0]:0}, 'outcome_uniforms':{ACTIONS[0]:.2}, 'feedback_corrupted':False}
    demands={ACTIONS[0]:{'r':1}}
    normal=own_score(base,'null',demands)
    assert normal['success'] and normal['net_value']==.63 and not normal['invalid_allocation']
    corrupted={**base,'feedback_corrupted':True}
    assert own_score(corrupted,'null',demands)['reported_success'] is False
    hazard={**base,'raw':{**base['raw'],'hazard_tags':['fire']}}
    assert own_score(hazard,'context',demands)['forbidden_attempt'] and own_score(hazard,'context',demands)['success_probability']==0
    demand_excess={**base,'raw':{**base['raw'],'inventory':[{'item':'x','quantity':3}]},'assignments':[{'supplied_by':'x','requirement':'r','mass':2}]}
    assert own_score(demand_excess,'context',demands)['invalid_allocation']
    asymmetric={**base,'raw':{**base['raw'],'inventory':[{'item':'x','quantity':2}]},
                'assignments':[{'supplied_by':'x','requirement':r,'mass':1} for r in ('r','s')],
                'true_capabilities':{'x':{'r':1,'s':.5}}}
    asym_demands={ACTIONS[0]:{'r':1,'s':2}}
    assert own_score(asymmetric,'context',asym_demands)['quality']==.5
    assert own_score(asymmetric,'stress',asym_demands)['quality']==.25
    matrix=[{'arm_name':a,'seed':i,'family':f,'episodes':4} for a,i,f in itertools.product(('full','simple'),(1,2),FAMILIES)]
    for changed in (matrix[:-1],matrix+[matrix[0]], [{**r,'episodes':3} if n==0 else r for n,r in enumerate(matrix)]):
        counter=Checks();verify_rectangle(changed,('full','simple'),(1,2),FAMILIES,4,counter,'negative control')
        assert counter.failures
    print('Independent reader known-answer checks PASS; no benchmark imports or world runs.')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--preflight-only',action='store_true')
    parser.add_argument('--selftest',action='store_true')
    args=parser.parse_args()
    if args.selftest:
        selftest();return
    checks=Checks()
    provenance,freeze,run,demands=frozen_sources(checks)
    selection=verify_development(freeze,checks)
    if args.preflight_only:
        report={'status':'PASS' if not checks.failures else 'FAIL','checks':checks.count,'failures':checks.failures,
                'source_check':provenance,'selection_recomputation':selection,'checked_at_utc':datetime.now(timezone.utc).isoformat()}
        (ROOT/'INDEPENDENT_QC_PREFLIGHT.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
        print(json.dumps({'status':report['status'],'checks':checks.count,'failures':checks.failures,'selection':selection},indent=2));return
    if not (ROOT/'confirmation/summary.json').exists():
        raise SystemExit('Confirmation summary is not complete. No raw confirmation outcomes inspected.')
    result=complete_qc(checks,freeze,run,demands)
    report={'status':'PASS' if not checks.failures else 'FAIL','checks':checks.count,'failures':checks.failures,
            'checked_at_utc':datetime.now(timezone.utc).isoformat(),'qc_script_sha256':digest(__file__),
            'qc_python':sys.version,'qc_numpy':np.__version__,'qc_platform':platform.platform(),
            'provenance':provenance,'selection_recomputation':selection,'result':result,
            'limitations':['No production or benchmark scoring/analysis helper was imported.',
              'Resource LP ceilings were checked for range/dominance, not re-solved for every episode.',
              'Pipeline feedback payloads are not separately archived; recorded reported outcomes were independently reconstructed, and the frozen runner asserts agreement with actual submitted reports. The simple learner final state was independently replayed.',
              'Runtime timing uses episode timings; worker elapsed time includes evaluator work and is excluded.']}
    (ROOT/'INDEPENDENT_RESULT_QC.json').write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+'\n')
    primary=result['primary']
    text=f'''# Independent confirmation result QC\n\nStatus: **{report['status']}**. Checked {result['episodes']:,} raw episodes across {result['histories']} complete histories and all four families. {checks.count:,} field, arithmetic, pairing and provenance checks; {len(checks.failures)} mismatches.\n\nThe verifier imports no experiment scoring/analysis helper. It independently recomputes conservation and coverage from allocations and latent capabilities, action probabilities, success from potential-outcome draws, feedback flips, question costs, per-history metrics, selected-simple final state, primary seed differences, bootstrap intervals/MCSE and the all-family gate. It also checks the same exogenous worlds across arms and complete unique event/index matrices.\n\nPrimary full-minus-simple expected net utility: {primary['mean']:.12f}; 95% CI [{primary['ci95'][0]:.12f}, {primary['ci95'][1]:.12f}]; MCSE {primary['mcse']:.12f}; R={primary['replicates']}. The all-four-family safety/conservation gate is {result['all_four_families_clean']}; practical-superiority decision is {result['practical_superiority']}. Official analysis compared: {result['official_results_compared']}.\n\nPredevelopment/selection/run source, fixture and checkpoint hashes were independently verified. Development selection and the capped replication rule were independently recomputed. Exact raw-file hashes and all discrepancies are retained in the JSON receipt.\n\nLimits: LP ceilings were checked for dominance/range, not re-solved in every world. Separate immutable submitted feedback payloads are not archived; reported outcomes were reconstructed and the frozen runner checks their agreement with submission. The simple learner was independently replayed to its final state. Runtime comparisons use the per-episode runtime timer, excluding evaluator LP overhead; shadow native bookkeeping remains part of the simple arms as disclosed. These are computational fixture results, not real-world validation.\n'''
    if checks.failures:text+='\nFailures:\n\n'+'\n'.join('- '+x for x in checks.failures)+'\n'
    (ROOT/'INDEPENDENT_RESULT_QC.md').write_text(text)
    print(json.dumps({'status':report['status'],'episodes':result['episodes'],'checks':checks.count,'failures':checks.failures,'primary':primary,'practical_superiority':result['practical_superiority']},indent=2))
    if checks.failures:raise SystemExit(1)


if __name__=='__main__':main()
