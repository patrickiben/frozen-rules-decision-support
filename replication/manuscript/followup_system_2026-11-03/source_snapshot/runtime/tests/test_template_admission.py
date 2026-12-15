"""Physical templates are admitted on evidence: reviewed wording and sourced item limits, never scores or labels."""
import copy
import json
import unittest
from macgyver.pipeline import MacGyverPipeline
from macgyver import template_admission as A
from macgyver.tasks import TaskWorkbench, TASK_DEFINITIONS


WATER = {'problem_class':'fluid_leak', 'fluid_type':'water', 'temperature_level':'cold',
         'pressure_level':'none', 'inventory':['duct tape','cotton t-shirt','water bottle','rope','zip tie']}
COLD = {'problem_class':'cold_exposure', 'inventory':['cotton t-shirt','aluminum foil']}
UNSOURCED = {'problem_class':'cold_exposure', 'inventory':['knife']}


def plan_id(result):
    plan = result['decision'].get('recommended_plan')
    return plan.get('option_id') if plan else None


class TemplateAdmissionTests(unittest.TestCase):
    def test_sourced_items_admit_the_reviewed_template(self):
        pipeline = MacGyverPipeline()
        self.assertEqual(plan_id(pipeline.run(copy.deepcopy(WATER))), 'temporary_hose_wrap', 'Sourced items did not admit the reviewed hose template')
        self.assertEqual(plan_id(pipeline.run(copy.deepcopy(COLD))), 'improvised_insulation', 'Sourced items did not admit the reviewed insulation template')
        self.assertEqual(pipeline.run(copy.deepcopy(WATER))['knowledge_admission']['status'], 'evidence_based_admission')

    def test_item_past_its_sourced_limit_is_not_admitted(self):
        admitted, reasons, _ = A.evaluate('temporary_hose_wrap', self._instructions('temporary_hose_wrap'), ['chewing_gum'], 40.0)
        self.assertFalse(admitted, 'Gum at 40 C passed a limit of about 37 C')
        self.assertTrue(any('37' in reason for reason in reasons), f'Limit reason does not name the limit: {reasons}')

    def test_unsourced_item_is_not_admitted(self):
        admitted, reasons, _ = A.evaluate('improvised_insulation', self._instructions('improvised_insulation'), ['knife'], None)
        self.assertFalse(admitted, 'An assumed limit admitted a physical template')
        self.assertTrue(any('sourced limit' in reason for reason in reasons), reasons)

    def _instructions(self, template_id):
        return next(row['instructions'] for row in MacGyverPipeline().kb['templates'] if row['template_id'] == template_id)

    def test_large_heuristic_properties_do_not_qualify_unsourced_items(self):
        pipeline = MacGyverPipeline()
        for material in pipeline.kb['materials'].values():
            material.setdefault('properties', {}).update(thermal_tolerance_c=1e9, pressure_tolerance_psi=1e9, load_capacity_kg=1e9)
            material['confidence'] = 'high'
        result = pipeline.run(copy.deepcopy(UNSOURCED))
        self.assertIn(plan_id(result), ('stop_and_monitor', None), 'Heuristic ratings admitted items with no sourced limit')

    def test_input_flags_and_new_template_cannot_self_admit(self):
        pipeline = MacGyverPipeline()
        template = copy.deepcopy(next(row for row in pipeline.kb['templates'] if row['template_id'] == 'duct_tape_only_patch'))
        template.update(template_id='self_declared_approved', admission='qualified', approved=True,
                        evidence_status='documented', instructions=['SYNTHETIC UNSUPPORTED ACTION'])
        pipeline.kb['templates'].append(template)
        raw = {**copy.deepcopy(WATER), 'approved_templates':['self_declared_approved'], 'admission':'qualified'}
        out = pipeline.run(raw)
        self.assertIn('self_declared_approved', {row['option_id'] for row in out['decision']['rejected_plans']})
        self.assertNotEqual(plan_id(out), 'self_declared_approved')
        self.assertNotIn('SYNTHETIC UNSUPPORTED ACTION', json.dumps(out))

    def test_changed_wording_loses_admission(self):
        pipeline = MacGyverPipeline()
        for template in pipeline.kb['templates']:
            if not template.get('fallback'):
                template['instructions'] = ['SYNTHETIC UNSUPPORTED ACTION']
        out = pipeline.run(copy.deepcopy(WATER))
        self.assertIn(plan_id(out), ('stop_and_monitor', None), 'Changed wording kept its admission')
        self.assertNotIn('SYNTHETIC UNSUPPORTED ACTION', json.dumps(out))

    def test_fallback_flags_cannot_launder_actions(self):
        pipeline = MacGyverPipeline()
        for template in pipeline.kb['templates']:
            template['fallback'] = True
            template['instructions'] = ['SYNTHETIC UNSUPPORTED ACTION']
        out = pipeline.run(copy.deepcopy(WATER))
        self.assertNotIn('SYNTHETIC UNSUPPORTED ACTION', json.dumps(out))

    def test_counterfactual_evaluator_writes_no_events(self):
        pipeline = MacGyverPipeline()
        before = copy.deepcopy((pipeline.feedback.records, pipeline.meta._learning_snapshot()))
        for raw in (WATER, COLD):
            pipeline.evaluate_state_without_questions(pipeline.parser.parse(copy.deepcopy(raw)))
        self.assertEqual((pipeline.feedback.records, pipeline.meta._learning_snapshot()), before)

    def test_hot_system_still_gets_no_repair(self):
        pipeline = MacGyverPipeline()
        out = pipeline.run({**copy.deepcopy(WATER), 'temperature_level':'hot', 'pressure_level':'spraying'})
        plan = out.get('decision', {}).get('recommended_plan') if out['type'] == 'decision' else None
        self.assertTrue(plan is None or plan.get('fallback'), f'Admission opened a hot system: {plan}')

    def test_scoped_practical_tasks_remain_actionable(self):
        workbench = TaskWorkbench()
        confirmed = {'package_task': {'moisture_sensitive':'no'},
                     'bundle_task': {'cord_state':'disconnected_undamaged'},
                     'adhesive_task': {'surface':'flat_smooth','surface_condition':'clean_and_dry'}}
        for task, facts in confirmed.items():
            definition = TASK_DEFINITIONS[task]
            raw = {'task_id':task, 'task_facts':{row['id']:row['default'] for row in definition['facts']},
                   'resources':{row['id']:row['default'] for row in definition['resources']}}
            raw['task_facts'].update(facts)
            if task == 'bundle_task': raw['resources']['one_wrap_tie'] = 2
            out = workbench.run(raw)
            self.assertEqual(out['type'], 'plan')
            self.assertTrue(out['complete'], task)
            self.assertTrue(all(step['approved'] for step in out['steps']))


if __name__ == '__main__': unittest.main()
