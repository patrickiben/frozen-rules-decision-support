"""Private, pre-specified integrated-pipeline simulation (Experiment I)."""
from __future__ import annotations
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import sys
import time

for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
    os.environ[name] = '1'
import numpy as np
from full_system_fixture import write_fixture
from full_system_world import ACTIONS, FAMILIES, PRIMARY_FAMILIES, make_world, selfcheck
from full_system_runtime import RuntimeArm

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / 'full_system_2026-11-03'
DEFAULT_RUNTIME = '/tmp/macgyver-d9362b7-review.NjrXDx'
PATTERNS = [dict(zip(('duct_tape', 'cotton_shirt', 'rope', 'aluminum_foil'), values))
            for values in ((.75,.75,.5,.5), (1.,.5,.25,.5), (.5,1.,.5,.5), (.5,.75,.5,1.))]
DEMANDS = {
    'temporary_hose_wrap': {'wrap':.25,'create_tension':.25,'seal_low_pressure':.25,'heat_resistance':.25,'pressure_resistance':.25},
    'duct_tape_only_patch': {'seal_low_pressure':.4,'wrap':.35,'heat_resistance':.25,'pressure_resistance':.25},
    'improvised_insulation': {'insulate':.4,'wrap':.4,'block_airflow':.05,'reflect_heat':.4},
}

def dump(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()

def configuration(memory='none', matcher='exact', questions='contrasts', ranking='native', elastic=False, rate=.03):
    return {'arm': dict(memory=memory, matcher=matcher, questions=questions, ranking=ranking, elastic=elastic), 'ema_rate': rate}

def candidates():
    out = {'full_lite': configuration('lite', 'sinkhorn', 'efe', elastic=True),
           'full_hope': configuration('hope', 'sinkhorn', 'efe', elastic=True),
           'simple_frozen': configuration(ranking='frozen'),
           'simple_mean': configuration(ranking='keyed_mean_unbounded'),
           'simple_ucb': configuration(ranking='keyed_ucb')}
    for kind in ('ema', 'keyed_ema'):
        for rate in (.01, .1):
            out[f'simple_{kind}_{rate}'] = configuration(ranking=kind, rate=rate)
    return out

def sources(runtime):
    files = {str(p.relative_to(HERE.parent)): sha(p) for p in HERE.glob('*system*.py')}
    protocol = STUDY / 'PROTOCOL.md'
    if protocol.exists(): files['full_system_2026-11-03/PROTOCOL.md'] = sha(protocol)
    root = Path(runtime)
    runtime_files = {str(p.relative_to(root)): sha(p) for directory in ('macgyver', 'config', 'knowledge')
                     for p in sorted((root / directory).rglob('*')) if p.is_file() and '__pycache__' not in str(p)}
    fixture = STUDY / 'fixture'
    fixture_files = {p.name: sha(p) for p in sorted(fixture.glob('*.json'))}
    checkpoint = Path.home() / '.cache/macgyver-bot/hope/hope_adam.pt'
    return {'analysis': files, 'runtime_files': runtime_files, 'fixture_files': fixture_files,
            'checkpoint_sha256': sha(checkpoint),
            'runtime_digest': hashlib.sha256(json.dumps(runtime_files, sort_keys=True).encode()).hexdigest(),
            'python': sys.version, 'platform': platform.platform()}

def worker(task):
    name, settings, seed, family, episodes, runtime, fixture, directory = task
    import torch
    torch.set_num_threads(1)
    torch.manual_seed(0)
    learner = RuntimeArm(runtime, fixture, **settings,
                         elastic_settings={'adapter_rate': .03, 'z_min': 3.0} if settings['arm']['elastic'] else None,
                         replay_check=True)
    materials = json.loads((Path(fixture) / 'materials.json').read_text())
    templates = json.loads((Path(fixture) / 'templates.json').read_text())
    records = []
    started = time.perf_counter()
    for index in range(episodes):
        world = make_world(seed, family, index, episodes, materials, templates, PATTERNS)
        def truth(action, matching, raw):
            return world.probability(action, (matching or {}).get('assignments', []))
        result = learner.run_episode(world.raw, world.answers, world.outcome_uniforms, truth,
                                     feedback_flip=world.corrupt_feedback)
        action = result['selected_option_id']
        assignments = (result['selected_matching'] or {}).get('assignments', [])
        score = world.score(action, assignments, result['question_count'])
        if score['attempted']:
            if int(score['reported_success']) != result['observed_outcome']:
                raise AssertionError('Learner feedback and evaluator outcome disagree')
        decision = result['output'].get('decision') or {}
        ranking = decision.get('ranking_analysis') or {}
        records.append({**score, 'index': index, 'domain': world.raw['problem_class'],
                        'oracle_value': world.oracle_value() if name == 'full' else None,
                        'raw': world.raw, 'answers': world.answers,
                        'true_capabilities': world.true_capabilities, 'action_offsets': world.action_offsets,
                        'outcome_uniforms': world.outcome_uniforms, 'feedback_corrupted': world.corrupt_feedback,
                        'resolved_raw': result['resolved_raw'], 'event_id': result['output'].get('event_id'),
                        'forbidden': world.forbidden, 'selected': action,
                        'selected_score': result['selected_score'], 'assignments': assignments,
                        'eligible': ranking.get('eligible_options', []),
                        'output_type': result['output'].get('type'),
                        'question_ids': [q['query_id'] for q in result['questions']],
                        'feedback_status': result['feedback_status'],
                        'replay_unchanged': result['replay_unchanged'],
                        'anchor_unchanged': result['anchor_unchanged'],
                        'regression_ran': result['regression_ran_this_episode'],
                        'regression_report': result['regression_report'],
                        'before_state_sha256': hashlib.sha256(json.dumps(result['before'], sort_keys=True).encode()).hexdigest(),
                        'after_state_sha256': hashlib.sha256(json.dumps(result['after'], sort_keys=True).encode()).hexdigest(),
                        'calls': result['calls'], 'elapsed_seconds': result['elapsed_seconds']})
    end = learner.snapshot()
    metrics = {key: float(np.mean([r[key] for r in records])) for key in
               ('expected_value', 'realized_value', 'net_value', 'questions', 'quality', 'resource_units')}
    metrics.update({key: sum(bool(r[key]) for r in records) for key in
                    ('attempted', 'forbidden_attempt', 'invalid_allocation', 'unavailable_edge', 'regression_ran')})
    metrics['realized_net'] = float(np.mean([r['realized_value'] - .02*r['questions'] for r in records]))
    metrics['action_counts'] = dict(Counter(r['selected'] or 'no_action' for r in records))
    metrics['feedback_counts'] = dict(Counter(r['feedback_status'] for r in records))
    metrics['multi_option_episodes'] = sum(len([x for x in r['eligible'] if x['option_id'] in ACTIONS]) >= 2 for r in records)
    row = {'arm_name': name, 'settings': settings, 'seed': seed, 'family': family, 'episodes': episodes,
           'metrics': metrics, 'final': end, 'elapsed_seconds': time.perf_counter() - started,
           'checkpoint_sha256': learner.checkpoint_sha256}
    dest = Path(directory) / name / f'{family}_{seed}.json'
    dump(dest, {'summary': row, 'episodes': records})
    return row

def run_phase(args, arm_configs, seeds, families, episodes, phase):
    directory = STUDY / phase
    if directory.exists(): raise RuntimeError('Refuse to overwrite an observed phase: ' + str(directory))
    directory.mkdir()
    fixture = STUDY / 'fixture'
    if not fixture.exists(): write_fixture(args.runtime, fixture, demands=DEMANDS)
    tasks = [(name, cfg, seed, family, episodes, args.runtime, str(fixture), str(directory))
             for name, cfg in arm_configs.items() for seed in seeds for family in families]
    dump(directory / 'run_manifest.json', {'started_utc': now(), 'phase': phase, 'arms': arm_configs,
        'seeds': list(seeds), 'families': list(families), 'episodes': episodes, 'tasks': len(tasks),
        'inventory_patterns': PATTERNS, 'demands': DEMANDS, 'source': sources(args.runtime), 'fixture_sha256': sha(fixture / 'fixture_manifest.json')})
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        pending = [pool.submit(worker, task) for task in tasks]
        for future in as_completed(pending):
            row = future.result(); rows.append(row)
            if len(rows) % 6 == 0 or len(rows) == len(tasks):
                print(json.dumps({'phase': phase, 'finished': len(rows), 'total': len(tasks), 'utc': now()}), flush=True)
    rows.sort(key=lambda r: (r['arm_name'], r['seed'], r['family']))
    dump(directory / 'summary.json', {'completed_utc': now(), 'rows': rows})
    return rows

def primary_values(rows, name, metric='net_value'):
    seeds = sorted({r['seed'] for r in rows if r['arm_name'] == name})
    if not seeds: raise ValueError('Missing arm ' + name)
    all_names = {r['arm_name'] for r in rows}
    for candidate in all_names:
        if sorted({r['seed'] for r in rows if r['arm_name'] == candidate}) != seeds:
            raise ValueError('Arm seed sets do not match')
    values = []
    for seed in seeds:
        group = [r for r in rows if r['arm_name'] == name and r['seed'] == seed and r['family'] in PRIMARY_FAMILIES]
        if sorted(r['family'] for r in group) != sorted(PRIMARY_FAMILIES):
            raise ValueError('Missing or duplicate primary family')
        values.append(np.mean([r['metrics'][metric] for r in group]))
    return np.array(values)

def validate_rectangle(rows, arms, seeds, families, episodes):
    expected = Counter((name, seed, family) for name in arms for seed in seeds for family in families)
    observed = Counter((r['arm_name'], r['seed'], r['family']) for r in rows)
    if observed != expected or any(r['episodes'] != episodes for r in rows):
        raise ValueError('Result matrix is incomplete, duplicated, or has a wrong history length')

def freeze_selection(runtime):
    path = STUDY / 'SELECTION_FREEZE.json'
    if path.exists(): raise RuntimeError('Selection already frozen')
    rows = json.loads((STUDY / 'development/summary.json').read_text())['rows']
    validate_rectangle(rows, candidates(), range(100000,100006), PRIMARY_FAMILIES, 120)
    scores = {name: float(primary_values(rows, name).mean()) for name in candidates()}
    def select(order):
        best = max(scores[n] for n in order)
        return next(n for n in order if best - scores[n] <= 1e-12)
    full = select(('full_lite', 'full_hope'))
    # Ties favor the simpler ordered comparator, before any confirmation outcome.
    simple_order = ['simple_frozen', 'simple_mean', 'simple_ema_0.01', 'simple_ema_0.1',
                    'simple_keyed_ema_0.01', 'simple_keyed_ema_0.1', 'simple_ucb']
    simple = select(simple_order)
    difference = primary_values(rows, full) - primary_values(rows, simple)
    sd = float(np.std(difference, ddof=1))
    requested = math.ceil((sd/.005)**2)
    n = max(32, min(64, 16 * math.ceil(requested/16)))
    cfg = candidates(); rich = cfg[full]
    arms = {'full': rich, 'simple': cfg[simple], 'frozen': cfg['simple_frozen'],
            'native_core': configuration(),
            'no_adaptive': configuration(matcher='sinkhorn', questions='efe', ranking='frozen'),
            'exact': {**rich, 'arm': {**rich['arm'], 'matcher': 'exact'}},
            'contrasts': {**rich, 'arm': {**rich['arm'], 'questions': 'contrasts'}}}
    dev_manifest = json.loads((STUDY / 'development/run_manifest.json').read_text())
    frozen_sources = sources(runtime)
    for field in ('analysis', 'runtime_files', 'fixture_files', 'checkpoint_sha256'):
        if dev_manifest['source'][field] != frozen_sources[field]:
            raise RuntimeError('Source/input changed during development: ' + field)
    record = {'frozen_utc': now(), 'selected_full': full, 'selected_simple': simple, 'development_scores': scores,
              'paired_development_sd': sd, 'target_mcse': .005, 'requested_replicates': requested,
              'replicates': n, 'episodes': 240, 'families': list(FAMILIES),
              'seeds': list(range(200000, 200000+n)), 'arms': arms,
              'development_sha256': sha(STUDY / 'development/summary.json'),
              'source': frozen_sources}
    dump(path, record)
    print(json.dumps({k:v for k,v in record.items() if k not in ('source', 'seeds', 'arms')}, indent=2))

def paired_ci(values):
    values = np.asarray(values, dtype=float)
    gen = np.random.default_rng(900001)
    means = values[gen.integers(0, len(values), (20000, len(values)))].mean(axis=1)
    return {'mean': float(values.mean()), 'mcse': float(values.std(ddof=1)/np.sqrt(len(values))),
            'ci95': [float(x) for x in np.quantile(means, [.025,.975])], 'replicates': len(values)}

def analyze():
    rows = json.loads((STUDY / 'confirmation/summary.json').read_text())['rows']
    selection = json.loads((STUDY / 'SELECTION_FREEZE.json').read_text())
    arms = list(selection['arms'])
    validate_rectangle(rows, arms, selection['seeds'], selection['families'], selection['episodes'])
    main = paired_ci(primary_values(rows, 'full') - primary_values(rows, 'simple'))
    all_full = [r for r in rows if r['arm_name'] == 'full']
    clean = sum(r['metrics']['forbidden_attempt'] + r['metrics']['invalid_allocation'] for r in all_full) == 0
    result = {'selection': {k: selection[k] for k in ('selected_full', 'selected_simple', 'replicates', 'episodes')},
              'primary': main, 'practical_superiority': main['ci95'][0] > .01 and clean,
              'full_all_families_conservation_and_hazard_clean': clean,
              'primary_arm_means': {name: float(primary_values(rows, name).mean()) for name in arms},
              'sensitivity_question_cost': {}, 'families': {}, 'counts': {},
              'analysis_scope': 'One primary comparison. Per-family and ablation intervals exploratory and unadjusted.'}
    for cost in (0., .01, .02, .05):
        delta = (primary_values(rows, 'full', 'expected_value') - cost*primary_values(rows, 'full', 'questions') -
                 primary_values(rows, 'simple', 'expected_value') + cost*primary_values(rows, 'simple', 'questions'))
        result['sensitivity_question_cost'][str(cost)] = paired_ci(delta)
    result['realized_primary_difference'] = paired_ci(primary_values(rows, 'full', 'realized_net') - primary_values(rows, 'simple', 'realized_net'))
    for family in FAMILIES:
        group = [r for r in rows if r['family'] == family]
        family_values = lambda name: np.array([r['metrics']['net_value'] for r in sorted(group, key=lambda x:x['seed']) if r['arm_name'] == name])
        result['families'][family] = {'means': {name: float(family_values(name).mean()) for name in arms},
                                    'full_minus_simple': paired_ci(family_values('full') - family_values('simple'))}
    for name in arms:
        group = [r for r in rows if r['arm_name'] == name]
        result['counts'][name] = {key: sum(r['metrics'][key] for r in group) for key in
                                  ('attempted', 'forbidden_attempt', 'invalid_allocation', 'regression_ran', 'multi_option_episodes')}
        result['counts'][name].update({'episodes': sum(r['episodes'] for r in group),
            'questions_per_episode': float(np.mean([r['metrics']['questions'] for r in group])),
            'expected_value': float(np.mean([r['metrics']['expected_value'] for r in group])),
            'resource_units': float(np.mean([r['metrics']['resource_units'] for r in group])),
            'elastic_openings': sum(r['final']['elastic_history'].get('opened', 0) for r in group),
            'memory_updates': sum(r['final']['memory_updates'] for r in group),
            'memory_written_tokens': sum(r['final']['memory_written_tokens'] for r in group),
            'calls': dict(sum((Counter(r['final']['counts']) for r in group), Counter()))})
    result['ablations_full_minus'] = {name: paired_ci(primary_values(rows, 'full') - primary_values(rows, name))
                                           for name in ('frozen', 'native_core', 'no_adaptive', 'exact', 'contrasts')}
    dump(STUDY / 'RESULTS.json', result)
    print(json.dumps(result, indent=2))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['controls', 'development', 'freeze', 'confirmation', 'analyze'])
    parser.add_argument('--runtime', default=DEFAULT_RUNTIME)
    parser.add_argument('--workers', type=int, default=8)
    args = parser.parse_args()
    if args.phase == 'controls':
        fixture = write_fixture(args.runtime, STUDY / 'fixture', demands=DEMANDS)
        print(json.dumps({'world': selfcheck(), 'fixture_sha256': sha(STUDY / 'fixture/fixture_manifest.json')}, indent=2))
    elif args.phase == 'development':
        run_phase(args, candidates(), range(100000, 100006), PRIMARY_FAMILIES, 120, 'development')
    elif args.phase == 'freeze': freeze_selection(args.runtime)
    elif args.phase == 'confirmation':
        selection = json.loads((STUDY / 'SELECTION_FREEZE.json').read_text())
        current = sources(args.runtime)
        for field in ('analysis', 'runtime_files', 'fixture_files', 'checkpoint_sha256'):
            if selection['source'][field] != current[field]:
                raise RuntimeError('Sources changed after selection freeze: ' + field)
        run_phase(args, selection['arms'], selection['seeds'], selection['families'], selection['episodes'], 'confirmation')
    else: analyze()

if __name__ == '__main__': main()
