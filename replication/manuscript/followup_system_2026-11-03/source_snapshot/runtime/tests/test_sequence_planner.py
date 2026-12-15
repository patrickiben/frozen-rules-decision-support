"""Exhaustive small permutation oracle for the declared sequence model."""
import copy
import itertools
import random
import unittest
from macgyver.sequence_planner import plan_sequence


def operator(name, **kwargs):
    return {'id':name,'approved':True,'duration':1,'value':0,**kwargs}


def oracle(steps,resources,budget,goals=None):
    names=[s['id'] for s in steps];lookup={s['id']:s for s in steps}
    goals=set(names) if goals is None else set(goals)
    best_value,best_time=0,0
    for length in range(1,len(names)+1):
        for sequence in itertools.permutations(names,length):
            balance=dict(resources);selected=set();groups=set();duration=0;value=0;valid=True
            for name in sequence:
                row=lookup[name]
                if not row.get('approved',False) or not set(row.get('prerequisites',[]))<=selected:valid=False;break
                group=row.get('exclusive_group')
                if group and group in groups:valid=False;break
                consume=row.get('consumes',{});tools=row.get('tools',{})
                if any(balance.get(r,0)<consume.get(r,0)+tools.get(r,0) for r in set(consume)|set(tools)):valid=False;break
                duration+=row.get('duration',0)
                if duration>budget:valid=False;break
                for r,q in consume.items():balance[r]=balance.get(r,0)-q
                for r,q in row.get('produces',{}).items():balance[r]=balance.get(r,0)+q
                selected.add(name)
                if group:groups.add(group)
                if name in goals:value+=row.get('value',0)
            if valid and (value>best_value or (value==best_value and duration<best_time)):
                best_value,best_time=value,duration
    return best_value,best_time


class SequencePlannerTests(unittest.TestCase):
    def test_exhaustive_permutation_oracle(self):
        rng=random.Random(65537)
        for case in range(30):
            steps=[]
            for i in range(5):
                steps.append(operator(f'op{i}',prerequisites=[f'op{j}' for j in range(i) if rng.random()<.18],
                    consumes={'r':rng.randrange(2)},produces={'r':rng.randrange(2)},tools={'tool':rng.randrange(2)},
                    duration=rng.randrange(1,4),value=rng.randrange(6),approved=rng.random()>.15,
                    exclusive_group='choice' if rng.random()<.3 else None))
            resources={'r':2,'tool':1};budget=6
            expected=oracle(steps,resources,budget)
            result=plan_sequence(steps,resources,budget)
            self.assertTrue(result['optimal'],f'Small exhaustive case {case} truncated unexpectedly')
            self.assertEqual((result['goal_value'],result['total_duration']),expected,f'Permutation oracle mismatch case {case}')
            self.assertEqual(result['value_upper_bound'],result['goal_value'])
            self.assertEqual(result['absolute_optimality_gap_bound'],0)

    def test_tool_use_before_consumption_is_found(self):
        steps=[operator('a_consume',consumes={'cord':1},value=2),operator('z_use_tool',tools={'cord':1},value=5)]
        result=plan_sequence(steps,{'cord':1},2)
        self.assertEqual(result['sequence'],['z_use_tool','a_consume'],'Canonical order lost feasible tool-before-consumption plan')
        self.assertEqual(result['goal_value'],7)
        self.assertEqual(result['resources_consumed'],{'cord':1})

    def test_produced_intermediates_and_shared_prerequisites(self):
        steps=[operator('prepare',consumes={'sheet':1},produces={'pieces':2},tools={'scissors':1}),
               operator('pack_a',prerequisites=['prepare'],consumes={'pieces':1},produces={'packed_a':1},tools={'scissors':1},value=3),
               operator('pack_b',prerequisites=['prepare'],consumes={'pieces':1},produces={'packed_b':1},tools={'scissors':1},value=4)]
        result=plan_sequence(steps,{'sheet':1,'scissors':1},3)
        self.assertEqual(result['sequence'].count('prepare'),1)
        self.assertEqual(result['goal_value'],7)
        self.assertEqual(result['total_duration'],3)
        self.assertEqual(result['resources_consumed'],{'pieces':2,'sheet':1})
        self.assertEqual(result['resources_remaining']['scissors'],1,'Reusable tool was consumed or double-counted')
        self.assertEqual(result['resources_remaining']['pieces'],0)
        self.assertEqual(result['resources_remaining']['packed_a'],1)
        self.assertEqual(result['resources_remaining']['packed_b'],1)

    def test_non_greedy_time_budget_and_exclusive_alternatives(self):
        steps=[operator('high_first',duration=3,value=5,exclusive_group='route'),
               operator('small_a',duration=1.5,value=3,exclusive_group='route'),
               operator('small_b',duration=1.5,value=3)]
        result=plan_sequence(steps,{},3)
        self.assertEqual(set(result['sequence']),{'small_a','small_b'},'Greedy highest-value choice blocked better combined plan')
        self.assertEqual(result['goal_value'],6)
        self.assertLessEqual(result['total_duration'],3)

    def test_tools_cannot_be_the_same_units_consumed_in_a_step(self):
        result=plan_sequence([operator('overlap',tools={'cord':1},consumes={'cord':1},value=5)],{'cord':1},1)
        self.assertEqual(result['sequence'],[],'One unit simultaneously used as tool and consumed unit')
        valid=plan_sequence([operator('overlap',tools={'cord':1},consumes={'cord':1},value=5)],{'cord':2},1)
        self.assertEqual(valid['sequence'],['overlap'])
        self.assertEqual(valid['resources_remaining']['cord'],1)

    def test_explicit_approval_goals_and_input_invariance(self):
        steps=[operator('prep',value=50,produces={'token':1}),
               operator('goal',prerequisites=['prep'],consumes={'token':1},value=2),
               {'id':'unapproved','value':100,'withheld_reason':'No evidence qualification'}]
        resources={};before=copy.deepcopy((steps,resources))
        result=plan_sequence(steps,resources,2,goals=['goal','unapproved'])
        self.assertEqual(result['goal_value'],2,'Non-goal prerequisite value was counted as free goal credit')
        self.assertNotIn('unapproved',result['sequence'])
        reason=next(r for r in result['unmet_steps'] if r['id']=='unapproved')
        self.assertIn('No evidence qualification',reason['reasons'])
        self.assertEqual((steps,resources),before)
        self.assertEqual(result,plan_sequence(list(reversed(steps)),resources,2,goals=['unapproved','goal']))

    def test_truncation_returns_feasible_incumbent_and_honest_bound(self):
        steps=[operator('a',value=3),operator('b',value=4),operator('c',value=5)]
        result=plan_sequence(steps,{},3,max_states=1)
        exact=plan_sequence(steps,{},3)
        self.assertEqual(result['status'],'truncated')
        self.assertFalse(result['optimal'])
        self.assertLessEqual(result['states_expanded'],1)
        self.assertLessEqual(result['goal_value'],exact['goal_value'])
        self.assertGreaterEqual(result['value_upper_bound'],exact['goal_value'])
        self.assertLessEqual(result['total_duration'],3)
        self.assertEqual(result['absolute_optimality_gap_bound'],result['value_upper_bound']-result['goal_value'])

    def test_cycles_dangling_and_invalid_numbers_fail_closed(self):
        for steps in [[operator('a',prerequisites=['missing'])],[operator('a',prerequisites=['b']),operator('b',prerequisites=['a'])],[operator('a'),operator('a')]]:
            with self.assertRaises(ValueError):plan_sequence(steps,{},1)
        for value in [-1,float('nan'),float('inf'),True]:
            with self.assertRaises(ValueError):plan_sequence([],{'r':value},1)
            with self.assertRaises(ValueError):plan_sequence([],{},value)
            with self.assertRaises(ValueError):plan_sequence([operator('x',produces={'r':value})],{},1)
            with self.assertRaises(ValueError):plan_sequence([operator('x',value=value)],{},1)
        with self.assertRaises(ValueError):plan_sequence([operator('a')],{},1,goals=['missing'])
        with self.assertRaises(ValueError):plan_sequence([],{},1,max_states=0)
        with self.assertRaises(ValueError):plan_sequence([operator('x',produces={'r':1e308})],{'r':1e308},1)
        with self.assertRaises(ValueError):plan_sequence([operator('a',value=1e308),operator('b',value=1e308)],{},1)


if __name__=='__main__':unittest.main()
