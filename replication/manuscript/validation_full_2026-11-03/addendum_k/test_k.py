import copy,sys,unittest
from types import SimpleNamespace
import run_k as k
from full_system_fixture import raw_case
class KnownAnswers(unittest.TestCase):
 def arm(self,scope,mode='beta'):
  return k.PoolArm(k.j.NEW,k.candidates()[scope+'_'+mode+'_0.1'])
 def test_beta_selected_cell_formula_and_global_transfer(self):
  for scope in ('global','keyed'):
   a=self.arm(scope);a._current_priors={'a':.8,'b':.8,'c':.8}
   a._observe_simple('a','fluid_leak',1.,.8);a._observe_simple('a','fluid_leak',0.,.8)
   cell=a.simple[k.key('a','fluid_leak',scope)]
   self.assertEqual(cell['success_evidence'],.9);self.assertEqual(cell['failure_evidence'],1.)
   got=a._simple_batch(['a','b','c'],SimpleNamespace(problem_class='cold_exposure'))
   want=k.j.contract({'a':1.9/3.9-.8,'b':0.,'c':0.}) if scope=='global' else dict(a=0.,b=0.,c=0.)
   self.assertEqual(got,want);self.assertLessEqual(max(abs(x) for x in got.values()),.05)
   before=copy.deepcopy(a.simple);a._simple_batch(['a','b','c'],SimpleNamespace(problem_class='cold_exposure'));self.assertEqual(before,a.simple)
 def test_ema_and_unselected_decay(self):
  a=self.arm('global','ema');a._observe_simple('a','fluid_leak',1.,.2);a._observe_simple('b','cold_exposure',0.,.7)
  saved=copy.deepcopy(a.simple['b|GLOBAL']);a._observe_simple('a','cold_exposure',0.,.2)
  self.assertAlmostEqual(a.simple['a|GLOBAL']['raw'],.052);self.assertEqual(saved,a.simple['b|GLOBAL'])
  self.assertEqual(len(a.simple),2)
 def test_all_candidates_guarded_public_feedback_known_outcomes(self):
  raw=raw_case('cold_exposure',[{'item':i,'quantity':q} for i,q in zip(['duct_tape','cotton_shirt','rope','aluminum_foil'],[.75,.75,.5,.5])])
  answers=dict(fluid_type='water',pressure_level='none',temperature_level='cold',electrical_state='de_energized')
  for name,cfg in k.candidates().items():
   a=k.PoolArm(k.j.NEW,cfg)
   for probability in (1.,0.):
    r=a.run_episode(raw,answers,{p:.5 for p in k.j.ACTIONS},lambda *args:probability)
    self.assertEqual(r['observed_outcome'],int(probability));self.assertEqual(r['feedback_status'],'updated')
    self.assertEqual(r['recommendation_audit']['recommended_plan_id'],r['selected_option_id'])
    self.assertTrue(r['anchor_unchanged'] and r['replay_unchanged']);self.assertTrue(r['regression_ran_this_episode'])
    self.assertIsNone(r['output']['max_tier']['fallback'])
   self.assertEqual(sum(x['n'] for x in a.simple.values()),2)
   prior=copy.deepcopy(a.simple)
   r=a.run_episode({**raw,'problem_text':'I smell gas'},answers,.5,lambda *args:1.)
   self.assertIsNone(r['selected_option_id']);self.assertEqual(prior,a.simple)
 def test_paired_ci_known_constant_positive_negative(self):
  for value in (-.02,0.,.03):
   c=k.ci([value]*48);self.assertAlmostEqual(c['mean'],value);self.assertAlmostEqual(c['mcse'],0.)
   self.assertAlmostEqual(c['ci95'][0],value);self.assertAlmostEqual(c['ci95'][1],value)
if __name__=='__main__':unittest.main()
