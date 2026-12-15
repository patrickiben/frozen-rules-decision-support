"""Independent J runner controls; fixed outcomes only, no policy comparisons."""
import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import run_study as J
from full_system_fixture import raw_case

INVENTORY=[{'item':k,'quantity':v} for k,v in {'duct_tape':.75,'cotton_shirt':.75,'rope':.5,'aluminum_foil':.5}.items()]
RAW=raw_case('cold_exposure',INVENTORY)
ANSWERS={'fluid_type':'water','pressure_level':'none','temperature_level':'cold','electrical_state':'de_energized'}


def fixed_probe(name):
    settings=J.candidates()[name]
    arm=J.FollowupArm(J.OLD if name=='old_full' else J.NEW,settings)
    stats=[]
    for probability in (1.,0.):
        result=arm.run_episode(RAW,ANSWERS,{a:.5 for a in J.ACTIONS},lambda *args:probability)
        selected=result['selected_option_id']
        assert selected in J.ACTIONS,(name,selected)
        assert result['actual_outcome']==int(probability)
        assert result['observed_outcome']==int(probability)
        assert result['feedback_status']=='updated'
        assert result['replay_unchanged'] and result['anchor_unchanged']
        event=result['output']['event_id'];audit=arm.pipeline.feedback.find_recommendation(event)
        assert audit['recommended_plan_id']==selected
        score=result['selected_score']
        assert audit['feasibility_score']==round(score['score'],3)
        if name!='old_full':
            assert audit['base_score']==score['base_score']
            assert audit['decision_score']==score['score']
            assert set(audit['eligible_option_ids'])==set(r['option_id'] for r in result['output']['decision']['ranking_analysis']['eligible_options'] if not r['fallback'])
            assert result['output']['max_tier']['fallback'] is None
            assert result['output']['max_tier']['budget_seconds']==60.
            assert result['rank_bound_applies'] is True,(name,'incorrect bound metadata')
            assert 'public max' in result['scope'].lower(),(name,'incorrect path metadata',result['scope'])
        else:
            assert 'max_tier' not in result['output']
        assert all(abs(r['ranking_bias'])<=.05 for r in result['output']['decision']['ranking_analysis']['eligible_options'])
        stats.append({'event':event,'selected':selected,'audit_match':True})
    assert len(arm.pipeline.feedback.records)==4,(name,'phantom or duplicate audit')
    return {'name':name,'fixed_outcomes_checked':2,'audits_match':True}


class AdapterIntegrationTests(unittest.TestCase):
    def test_all_sixteen_candidate_paths_fixed_success_and_failure(self):
        configs=J.candidates();self.assertEqual(len(configs),16)
        old=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--old-probe'],capture_output=True,text=True,timeout=60)
        self.assertEqual(old.returncode,0,old.stderr+old.stdout)
        self.assertEqual(json.loads(old.stdout)['fixed_outcomes_checked'],2)
        for name in configs:
            if name=='old_full':continue
            with self.subTest(candidate=name):self.assertEqual(fixed_probe(name)['fixed_outcomes_checked'],2)

    def test_simple_formula_and_only_selected_cell_updates(self):
        state=SimpleNamespace(problem_class='fluid_leak')
        eta=.1
        a=J.FollowupArm(J.NEW,J.cfg(ranking='keyed_mean_unbounded',eta=eta,simple_mode='centered_ema'))
        a._observe_simple('a','fluid_leak',1.,.2)
        self.assertAlmostEqual(a.simple['a|fluid_leak']['raw'],.08)
        a._observe_simple('b','fluid_leak',0.,.7)
        keep=copy.deepcopy(a.simple['b|fluid_leak'])
        a._observe_simple('a','fluid_leak',0.,.2)
        self.assertAlmostEqual(a.simple['a|fluid_leak']['raw'],.052)
        self.assertEqual(a.simple['b|fluid_leak'],keep)
        out=a._simple_batch(['a','b','c'],state)
        self.assertAlmostEqual(sum(out.values()),0,places=14)
        self.assertLessEqual(max(abs(v) for v in out.values()),.05)
        b=J.FollowupArm(J.NEW,J.cfg(ranking='keyed_mean_unbounded',eta=eta,simple_mode='centered_beta'))
        b._current_priors={'a':.8,'b':.8,'c':.8}
        b._observe_simple('a','fluid_leak',1.,.8)
        b._observe_simple('b','fluid_leak',1.,.8)
        keep=copy.deepcopy(b.simple['b|fluid_leak'])
        b._observe_simple('a','fluid_leak',0.,.8)
        cell=b.simple['a|fluid_leak']
        self.assertAlmostEqual(cell['success_evidence'],.9)
        self.assertAlmostEqual(cell['failure_evidence'],1.)
        self.assertEqual(b.simple['b|fluid_leak'],keep)
        expected={'a':1.9/3.9-.8,'b':2/3-.8,'c':0.}
        self.assertEqual(b._simple_batch(['a','b','c'],state),J.contract(expected))
        before=copy.deepcopy(b.simple);b._simple_batch(['a','b','c'],state);self.assertEqual(before,b.simple)

    def test_simple_and_full_contract_share_exact_arithmetic(self):
        from macgyver.meta import MetaLearner
        m=MetaLearner()
        cases=[{}, {'a':123.}, {'a':1e6+.01,'b':1e6-.02,'c':1e6+.08},
               {'a':-.4,'b':-.2,'c':-.3},{'a':.004,'b':.003,'c':.002}]
        for raw in cases:
            with self.subTest(raw=raw):
                with patch.object(m,'_raw_ranking_bias',side_effect=lambda key,ctx:raw[key]):
                    self.assertEqual(J.contract(raw),m.ranking_biases(list(raw)))
                    self.assertEqual(J.contract(dict(reversed(list(raw.items())))),m.ranking_biases(list(reversed(raw))))

    def test_retained_snapshots_and_before_after_chain_do_not_mutate(self):
        a=J.FollowupArm(J.NEW,J.full(.003))
        first=a.run_episode(RAW,ANSWERS,.5,lambda *args:1.)
        retained=a.snapshot();saved=copy.deepcopy(retained)
        after_first=json.dumps(first['after'],sort_keys=True)
        second=a.run_episode(RAW,ANSWERS,.5,lambda *args:0.)
        self.assertEqual(retained,saved)
        self.assertEqual(json.dumps(first['after'],sort_keys=True),after_first)
        self.assertEqual(json.dumps(second['before'],sort_keys=True),after_first)

    def test_public_max_clarification_and_block_never_create_audit(self):
        a=J.FollowupArm(J.NEW,J.full(.003))
        result=a.run_episode({**RAW,'problem_text':'I smell gas'},ANSWERS,.5,lambda *args:(_ for _ in ()).throw(AssertionError('Outcome oracle on block')))
        self.assertIsNone(result['selected_option_id'])
        self.assertEqual(a.pipeline.feedback.records,[])
        self.assertEqual(result['after']['memory_updates'],0)
        unknown={**RAW,'fluid_type':'unknown','temperature_level':'unknown','pressure_level':'unknown'}
        result=a.run_episode(unknown,ANSWERS,.5,lambda *args:1.)
        self.assertGreater(result['question_count'],0)
        self.assertEqual(len(a.pipeline.feedback.records),2)
        self.assertEqual(result['after']['memory_updates'],1)


class WorldAndStatisticalControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.materials=json.loads((J.FIXTURE/'materials.json').read_text())
        cls.templates=json.loads((J.FIXTURE/'templates.json').read_text())

    def test_secondary_worlds_are_paired_context_response_and_thresholds_exact(self):
        from dataclasses import asdict
        for family,offset in [('shared',17000000),('asynchronous',19000000)]:
            seen=set();preferences=set()
            for index in (0,39,40,41,99,100,101,159,160,161,239):
                for seed in range(17,21):
                    w=J.world(seed,family,index,240,self.materials,self.templates)
                    other=J.world(seed,family,index,240,self.materials,self.templates)
                    self.assertEqual(asdict(w),asdict(other))
                    self.assertEqual(w.family,'context')
                    base=J.make_world(seed+offset,'context',index,240,self.materials,self.templates,J.PATTERNS)
                    wb,bb=asdict(w),asdict(base);wb.pop('action_offsets');bb.pop('action_offsets')
                    self.assertEqual(wb,bb)
                    domain=J.DOMAINS.index(w.raw['problem_class']);seen.add(domain)
                    if family=='shared':p=int(J.rng_for(seed,'shared',0,'global_preference').integers(3))
                    else:
                        p=int(J.rng_for(seed+offset,'context',0,'preferences').permutation(3)[domain])
                        if index>=(40,100,160)[domain]:p=(p+1)%3
                    self.assertEqual(w.action_offsets,{a:(.8 if i==p else -.4) for i,a in enumerate(J.ACTIONS)})
                    for quality in (0.,.5,1.):
                        for action in J.ACTIONS:
                            t=math.log(.65/.35)+3*(quality-.65)+w.action_offsets[action]
                            self.assertAlmostEqual(w._probability_from_quality(action,quality),1/(1+math.exp(-t)))
            self.assertEqual(seen,{0,1,2})

    def test_raw_phase_inventory_hash_content_and_index_mutations_fail(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(J,'HERE',Path(directory)):
            phase=Path(directory)/'known_answer';phase.mkdir()
            rows=[{'arm_name':'a','seed':seed,'family':'null','episodes':2,'metrics':{'net_value':.5}}
                  for seed in [11,12]]
            def reset():
                hashes={}
                for row in rows:
                    rel=f"a/null_{row['seed']}.json"
                    J.dump(phase/rel,{'summary':row,'episodes':[{'index':0},{'index':1}]})
                    hashes[rel]=J.sha(phase/rel)
                aggregate={'rows':rows,'raw_sha256':hashes};J.dump(phase/'summary.json',aggregate)
                return copy.deepcopy(aggregate)
            def check():return J.load_verified_phase('known_answer',['a'],[11,12],['null'],2)
            reset();self.assertEqual(check(),rows)
            aggregate=reset();aggregate['raw_sha256']={};J.dump(phase/'summary.json',aggregate)
            with self.assertRaises(ValueError):check()
            reset();(phase/'a/null_11.json').write_text('{}')
            with self.assertRaises(ValueError):check()
            aggregate=reset();aggregate['rows'][0]['metrics']['net_value']=.8;J.dump(phase/'summary.json',aggregate)
            with self.assertRaises(ValueError):check()
            aggregate=reset();raw=json.loads((phase/'a/null_11.json').read_text());raw['episodes'][1]['index']=0
            J.dump(phase/'a/null_11.json',raw);aggregate['raw_sha256']['a/null_11.json']=J.sha(phase/'a/null_11.json');J.dump(phase/'summary.json',aggregate)
            with self.assertRaises(ValueError):check()
            aggregate=reset();(phase/'a/null_11.json').write_bytes((phase/'a/null_12.json').read_bytes())
            aggregate['raw_sha256']['a/null_11.json']=J.sha(phase/'a/null_11.json');J.dump(phase/'summary.json',aggregate)
            with self.assertRaises(ValueError):check()

    def test_rectangle_pairing_and_known_answer_interval(self):
        rows=[{'arm_name':a,'seed':s,'family':f,'episodes':240,'metrics':{'net_value':(s-2)*.1+(1 if a=='a' else 0)}}
              for a in ['a','b'] for s in [2,3,4] for f in J.PRIMARY]
        J.check_rectangle(rows,['a','b'],[2,3,4],J.PRIMARY,240)
        for value in J.values(rows,'a')-J.values(list(reversed(rows)),'b'):self.assertAlmostEqual(value,1.,places=14)
        ci=J.paired_ci([.125]*32);self.assertEqual(ci['mean'],.125);self.assertEqual(ci['mcse'],0.)
        self.assertEqual(ci['ci95'],[.125,.125])
        for bad in [rows[:-1],rows+[rows[0]],rows[:-1]+[{**rows[-1],'seed':7}],rows[:-1]+[{**rows[-1],'episodes':239}]]:
            with self.assertRaises(ValueError):J.check_rectangle(bad,['a','b'],[2,3,4],J.PRIMARY,240)


if __name__=='__main__':
    if '--old-probe' in sys.argv:
        print(json.dumps(fixed_probe('old_full')))
    else:
        unittest.main(verbosity=2)
