"""Practical-task integration checks independent of the UI presentation."""
import copy
import json
import unittest
from macgyver.tasks import TaskWorkbench, TASK_DEFINITIONS


def fixture(task_id, **facts):
    definition = TASK_DEFINITIONS[task_id]
    known = {row['id']: row['default'] for row in definition['facts']}
    known.update(facts)
    return {'task_id': task_id, 'task_facts': known,
            'resources': {row['id']: row['default'] for row in definition['resources']},
            'time_budget_minutes': definition['default_time']}


class TaskTests(unittest.TestCase):
    def setUp(self):
        self.workbench = TaskWorkbench()

    def test_package_complete_conserves_intermediates(self):
        raw = fixture('package_task', moisture_sensitive='no')
        out = self.workbench.run(raw)
        self.assertEqual(out['type'], 'plan')
        self.assertTrue(out['complete'])
        plan = out['plan']
        self.assertEqual(plan['sequence'], ['inspect_box', 'prepare_dry_contents', 'cushion_contents', 'seal_package'])
        self.assertEqual(plan['resources_remaining']['closed_package'], 1)
        self.assertEqual(plan['resources_remaining']['item'], 0)
        self.assertEqual(plan['resources_remaining']['packing_tape_set'], 0)
        self.assertEqual(plan['resources_remaining']['plastic_bag'], 1)
        self.assertTrue(all(step['approved'] for step in out['steps']))

    def test_moisture_and_tape_are_actual_requirements(self):
        raw = fixture('package_task', moisture_sensitive='yes')
        self.assertTrue(self.workbench.run(raw)['complete'])
        for resource in ('plastic_bag', 'packing_tape_set', 'cushioning_batch'):
            bad = copy.deepcopy(raw); bad['resources'][resource] = 0
            bad['resources']['duct_tape_set'] = 10
            out = self.workbench.run(bad)
            self.assertFalse(out['complete'], resource + ' requirement was bypassed')
            self.assertNotIn('seal_package', out['plan']['sequence'])
        bad = copy.deepcopy(raw); bad['task_facts']['box_condition'] = 'damaged'
        self.assertFalse(self.workbench.run(bad)['complete'])

    def test_bundle_priority_conserves_ties(self):
        raw = fixture('bundle_task', cord_state='disconnected_undamaged')
        out = self.workbench.run(raw)
        self.assertEqual(out['plan']['achieved_goal_ids'], ['secure_b'])
        self.assertEqual(out['plan']['resources_consumed']['one_wrap_tie'], 1)
        raw['priorities'] = {'secure_a': 10, 'secure_b': 1}
        self.assertEqual(self.workbench.run(raw)['plan']['achieved_goal_ids'], ['secure_a'])
        raw['resources']['one_wrap_tie'] = 2
        both = self.workbench.run(raw)
        self.assertTrue(both['complete'])
        self.assertEqual(both['plan']['resources_consumed']['one_wrap_tie'], 2)

    def test_adhesive_deadline_and_tools(self):
        raw = fixture('adhesive_task', surface='flat_smooth', surface_condition='needs_cleaning_and_drying')
        out = self.workbench.run(raw)
        self.assertTrue(out['complete'])
        self.assertEqual(out['plan']['total_duration'], 1446)
        self.assertEqual(out['plan']['resources_remaining']['cleaning_cloth'], 1)
        raw['time_budget_minutes'] = 1445
        self.assertFalse(self.workbench.run(raw)['complete'])
        raw['time_budget_minutes'] = 1500; raw['resources']['cleaning_cloth'] = 0
        self.assertFalse(self.workbench.run(raw)['complete'])
        raw['task_facts']['surface_condition'] = 'clean_and_dry'
        self.assertTrue(self.workbench.run(raw)['complete'])
        for bad_surface in ('rough', 'fabric', 'flexible_vinyl'):
            raw['task_facts']['surface'] = bad_surface
            self.assertFalse(self.workbench.run(raw)['complete'])

    def test_unknowns_and_budget_do_not_invent_facts(self):
        raw = fixture('adhesive_task', surface='unknown', location='unknown', surface_condition='unknown')
        out = self.workbench.run(raw)
        self.assertEqual(out['type'], 'clarification')
        self.assertGreater(out['question_analysis']['completion_count'], 1)
        for _ in range(5):
            if out['type'] != 'clarification': break
            raw['task_facts'][out['query']['fact_id']] = 'unknown'
            raw.setdefault('asked_queries', []).append(out['query']['query_id'])
            out = self.workbench.run(raw)
        self.assertEqual(out['type'], 'plan')
        self.assertFalse(out['complete'])
        self.assertEqual(out['plan']['sequence'], [])

    def test_hazards_precede_questions(self):
        for raw in [fixture('bundle_task', cord_state='connected'),
                    fixture('bundle_task', cord_state='damaged'),
                    fixture('package_task', contents_type='hazardous'),
                    {**fixture('package_task'), 'problem_text': 'There is a gas smell.'},
                    {**fixture('package_task'), 'hazard_tags': ['fire']}]:
            self.assertEqual(self.workbench.run(raw)['type'], 'blocked', str(raw))

    def test_evidence_removed_or_changed_withholds_plan(self):
        raw = fixture('package_task', moisture_sensitive='no')
        self.assertTrue(self.workbench.run(raw)['complete'])
        self.workbench.evidence.sources.pop('fedex_packaging_guide')
        out = self.workbench.run(raw)
        self.assertFalse(out['complete'])
        self.assertTrue(any('Evidence' in reason for row in out['plan']['unmet_steps'] for reason in row['reasons']))

    def test_conflicting_qualified_claim_withholds_plan(self):
        claim = copy.deepcopy(self.workbench.evidence.claims['fedex_pressure_sensitive_plastic_tape'])
        claim.update(claim_id='contradictory_tape', source_fact_id='contradictory_tape', value='not_suitable')
        source = self.workbench.evidence.sources[claim['source_id']]
        source['facts']['contradictory_tape'] = {key: copy.deepcopy(claim[key]) for key in ('subject','property','value','unit','conditions')}
        source['facts']['contradictory_tape']['locator'] = 'Synthetic conflict fixture'
        self.workbench.evidence.claims[claim['claim_id']] = claim
        self.assertTrue(self.workbench.evidence.inspect(claim['claim_id'])['qualified'], 'Conflict fixture did not qualify')
        out = self.workbench.run(fixture('package_task', moisture_sensitive='no'))
        self.assertFalse(out['complete'], 'Task bypassed a contradictory applicable source')

    def test_rebound_semantic_claim_invalidates_operator(self):
        claim = self.workbench.evidence.claims['velcro_sticky_back_supported_surface']
        claim['value'] = 'rough'
        self.workbench.evidence.sources[claim['source_id']]['facts'][claim['source_fact_id']]['value'] = 'rough'
        self.assertTrue(self.workbench.evidence.inspect(claim['claim_id'])['qualified'], 'Changed source fixture did not qualify')
        out = self.workbench.run(fixture('adhesive_task', surface='flat_smooth', surface_condition='clean_and_dry'))
        self.assertFalse(out['complete'], 'Source semantics changed but old hardcoded applicability survived')

    def test_input_validation(self):
        for update in ({'priorities': None}, {'asked_queries': None}, {'task_facts': []}, {'resources': []},
                       {'time_budget_minutes': float('nan')}, {'resources': {'box': -.1}},
                       {'resources': {'box': .5}}, {'hazard_tags': 3}):
            raw = {**fixture('package_task', moisture_sensitive='no'), **update}
            with self.assertRaises(ValueError, msg=str(update)):
                self.workbench.run(raw)

    def test_dependency_reconfirmation_and_input_immutability(self):
        raw = fixture('package_task', moisture_sensitive='no'); before = copy.deepcopy(raw)
        out = self.workbench.run(raw)
        self.assertEqual(raw, before)
        json.dumps(out, allow_nan=False)
        claim_ids = [row['claim_id'] for row in out['evidence']]
        self.assertTrue(self.workbench.evidence.check_dependencies(out['dependencies'], out['input'], claim_ids)['matches'])
        changed = copy.deepcopy(out['input']); changed['resources']['box'] = 0
        self.assertFalse(self.workbench.evidence.check_dependencies(out['dependencies'], changed, claim_ids)['matches'])

    def test_question_policy_comparators_are_explicit(self):
        raw = fixture('adhesive_task', surface='unknown', surface_condition='unknown')
        adaptive = self.workbench.run(raw)
        fixed = self.workbench.run(raw, question_policy='fixed')
        none = self.workbench.run(raw, question_policy='none')
        self.assertEqual(adaptive['question_analysis']['method'], 'bounded_decision_contrasts')
        self.assertEqual(fixed['question_analysis']['method'], 'fixed_order_comparator')
        self.assertEqual(none['question_analysis']['method'], 'no_questions_comparator')
        self.assertEqual(none['type'], 'plan')
        self.assertFalse(none['complete'])
        with self.assertRaises(ValueError): self.workbench.run(raw, question_policy='imaginary_evsi')


if __name__ == '__main__': unittest.main()
