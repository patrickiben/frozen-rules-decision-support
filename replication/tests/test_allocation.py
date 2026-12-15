"""Independent exhaustive small integer oracles for allocation."""
import copy
import itertools
import math
import random
import unittest
from dataclasses import asdict
from macgyver.allocation import allocate_resources
from macgyver.matcher import ResourceMatcher
from macgyver.schemas import IntakeState, InventoryItem, Option, TaskDemand


def exhaustive(supplies, demands, costs):
    available={row['id']:row['capacity'] for row in supplies}
    units=[(row['id'],row.get('safety_critical',False)) for row in demands for _ in range(row['amount'])]
    best=None
    def search(index,critical,unmet,cost):
        nonlocal best
        if index==len(units):
            score=(critical,unmet,cost)
            if best is None or score<best:best=score
            return
        did,safety=units[index]
        search(index+1,critical+int(safety),unmet+1,cost)
        for sid in sorted(available):
            if available[sid] and (sid,did) in costs:
                available[sid]-=1
                search(index+1,critical,unmet,cost+costs[(sid,did)])
                available[sid]+=1
    search(0,0,0,0)
    return best


class AllocationTests(unittest.TestCase):
    def test_exhaustive_integer_oracle(self):
        rng=random.Random(104729)
        for case in range(80):
            supplies=[{'id':f's{i}','capacity':rng.randrange(3)} for i in range(3)]
            demands=[{'id':f'd{i}','amount':rng.randrange(3),'safety_critical':bool(rng.randrange(2))} for i in range(3)]
            costs={(s['id'],d['id']):rng.randrange(6) for s in supplies for d in demands if rng.random()<.65}
            expected=exhaustive(supplies,demands,costs)
            result=allocate_resources(supplies,demands,costs)
            actual=tuple(result['objective'][name] for name in ['critical_unmet','total_unmet','assignment_cost'])
            self.assertEqual(actual,expected,f'Integer oracle mismatch case{case}: {supplies} {demands} {costs}')
            for supply in supplies:
                used=sum(a['amount'] for a in result['assignments'] if a['supply_id']==supply['id'])
                self.assertLessEqual(used,supply['capacity']+1e-9)
            for demand in demands:
                supplied=sum(a['amount'] for a in result['assignments'] if a['demand_id']==demand['id'])
                unmet=sum(g['amount'] for g in result['unmet'] if g['demand_id']==demand['id'])
                self.assertAlmostEqual(supplied+unmet,demand['amount'])
            self.assertTrue(all((a['supply_id'],a['demand_id']) in costs for a in result['assignments']))

    def test_scarce_versatile_resource_trap(self):
        materials={'versatile':{'confidence':'high','affordance_scores':{'common':1,'unique':.9}},
                   'specialist':{'confidence':'high','affordance_scores':{'common':.8}}}
        state=IntakeState(inventory=[InventoryItem('versatile'),InventoryItem('specialist')])
        option=Option('trap','Synthetic allocation trap',required_task_demands=[TaskDemand('common',1,True),TaskDemand('unique',1,True)])
        greedy=ResourceMatcher(materials,{},mode='greedy').match(option,state)
        exact=ResourceMatcher(materials,{},mode='exact_min_cost').match(option,state)
        self.assertTrue(greedy.has_safety_critical_gap,'Fixture no longer engages greedy trap')
        self.assertFalse(exact.has_safety_critical_gap,'Exact allocator failed to reroute versatile supply')
        self.assertEqual(exact.gaps,[])
        self.assertEqual({(a.supplied_by,a.requirement) for a in exact.assignments},{('specialist','common'),('versatile','unique')})
        self.assertLess(exact.total_cost,greedy.total_cost)

    def test_critical_priority_is_lexicographic(self):
        result=allocate_resources([{'id':'s','capacity':1}],
            [{'id':'critical','amount':1,'safety_critical':True},{'id':'optional','amount':1}],
            {('s','critical'):1000000,('s','optional'):0})
        self.assertEqual(result['assignments'][0]['demand_id'],'critical','Huge cost overrode critical-gap priority')
        self.assertEqual(result['objective']['critical_unmet'],0)
        self.assertEqual(result['objective']['total_unmet'],1)

    def test_fractional_conservation_and_unavailable_edges(self):
        result=allocate_resources([{'id':'s','capacity':1}],
            [{'id':'critical','amount':.8,'safety_critical':True},{'id':'optional','amount':.6},{'id':'unavailable','amount':.2}],
            {('s','critical'):.4,('s','optional'):.1})
        self.assertAlmostEqual(sum(a['amount'] for a in result['assignments']),1)
        self.assertAlmostEqual(result['objective']['critical_unmet'],0)
        self.assertAlmostEqual(result['objective']['total_unmet'],.6)
        self.assertFalse(any(a['demand_id']=='unavailable' for a in result['assignments']))

    def test_input_order_and_input_objects_are_invariant(self):
        supplies=[{'id':'b','capacity':1},{'id':'a','capacity':1}]
        demands=[{'id':'y','amount':1},{'id':'x','amount':1}]
        costs={(s['id'],d['id']):0 for s in supplies for d in demands}
        before=copy.deepcopy((supplies,demands,costs))
        first=allocate_resources(supplies,demands,costs)
        second=allocate_resources(list(reversed(supplies)),list(reversed(demands)),dict(reversed(list(costs.items()))))
        self.assertEqual(first,second)
        self.assertEqual((supplies,demands,costs),before)

    def test_matcher_aggregates_duplicate_inventory_without_double_spending(self):
        materials={'cloth':{'confidence':'high','affordance_scores':{'a':1,'b':1}}}
        option=Option('p','p',required_task_demands=[TaskDemand('a',1.5),TaskDemand('b',1.5,True)])
        state=IntakeState(inventory=[InventoryItem('cloth'),InventoryItem('cloth')])
        result=ResourceMatcher(materials,{},'exact_min_cost').match(option,state)
        self.assertAlmostEqual(sum(a.mass for a in result.assignments),2)
        self.assertAlmostEqual(sum(g.unmet_mass for g in result.gaps),1)
        self.assertFalse(result.has_safety_critical_gap)
        reversed_option=copy.deepcopy(option);reversed_option.required_task_demands.reverse()
        self.assertEqual(asdict(result),asdict(ResourceMatcher(materials,{},'exact_min_cost').match(reversed_option,state)))

    def test_invalid_models_fail_closed(self):
        for value in [-1,float('nan'),float('inf'),True]:
            with self.assertRaises(ValueError):allocate_resources([{'id':'s','capacity':value}],[],{})
            with self.assertRaises(ValueError):allocate_resources([], [{'id':'d','amount':value}],{})
        with self.assertRaises(ValueError):allocate_resources([{'id':'s','capacity':1},{'id':'s','capacity':1}],[],{})
        with self.assertRaises(ValueError):allocate_resources([],[],{('missing','missing'):0})
        with self.assertRaises(ValueError):ResourceMatcher({}, {}, 'pretend_ot')
        for supplies, demands, costs in [(None, [], {}), ([None], [], {}), ([], [], []),
            ([{'id':'a','capacity':1e308},{'id':'b','capacity':1e308}], [], {}),
            ([{'id':'s','capacity':1e308}], [{'id':'d','amount':1e308}], {('s','d'):1e308})]:
            with self.assertRaises(ValueError):allocate_resources(supplies,demands,costs)

    def test_missing_capability_never_supplied_even_large_demand(self):
        option=Option('p','p',required_task_demands=[TaskDemand('unknown',2000,True)])
        state=IntakeState(inventory=[InventoryItem('cloth',quantity=3000)])
        for mode in ['greedy','exact_min_cost']:
            result=ResourceMatcher({'cloth':{'affordance_scores':{}}},{},mode).match(option,state)
            self.assertEqual(result.assignments,[],mode+' invented an unavailable capability')
            self.assertAlmostEqual(sum(g.unmet_mass for g in result.gaps),2000)
            self.assertTrue(result.has_safety_critical_gap)


if __name__=='__main__':unittest.main()
