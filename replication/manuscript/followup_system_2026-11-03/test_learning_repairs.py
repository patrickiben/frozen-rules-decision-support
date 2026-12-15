"""Known-answer mechanics for the isolated follow-up learner, not outcome trials."""
import copy
import importlib.util
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

STUDY = Path(__file__).resolve().parent
RUNTIME = STUDY / "runtime"
sys.path.insert(0, str(RUNTIME))

from macgyver.decision import DecisionEngine
from macgyver.feedback import FeedbackCollector
from macgyver.hope_lite import HopeLiteMemory, MemoryConfigurationMismatch, encode, encode_tokens
from macgyver.meta import MetaLearner, RegressionReport, context_from_state, enabled_learning_modules
from macgyver.schemas import ConstraintResult, IntakeState, MatchResult, Option, SafetyResult, TaskDemand


def memory(**settings):
    return HopeLiteMemory(hidden_dim=4, learning_rate_eta=.003, feature_encoding="tokens", centered_read=True, **settings)


def item(name, *, fallback=False, approved=True, gap=False, missing=False):
    return {"option": Option(name, name, fallback=fallback,
                             required_task_demands=[TaskDemand("r", 1.)] if missing else []),
            "constraint": ConstraintResult(approved, "safe"),
            "match": MatchResult("test", 0., .5, has_safety_critical_gap=gap)}


def audited_record():
    state = IntakeState(problem_class="context_a", user_skill_level="novice")
    decision = DecisionEngine().decide(state, SafetyResult(), [item("a"), item("fallback", fallback=True)], include_analysis=False)
    collector = FeedbackCollector()
    event = collector.log_recommendation(state, decision, "test")
    return collector.find_recommendation(event), state, decision, collector


class CenterReadTests(unittest.TestCase):
    def make_meta(self):
        mem = memory()
        for name, value in (("a", -.30), ("b", -.20), ("c", -.10)):
            mem.residual[json.dumps(["plan", name], separators=(",", ":"))] = value
        return MetaLearner(hope_lite=mem)

    def test_common_offset_invariance_and_no_read_mutation(self):
        model = self.make_meta()
        first = model.ranking_biases(["a", "b", "c"], {})
        before = model._learning_snapshot()
        model.ranking_biases(["new", "a"], {"domain_cluster": "new_context"})
        self.assertEqual(before, model._learning_snapshot())
        model.hope_lite.bias = 17.25
        shifted = model.ranking_biases(["a", "b", "c"], {})
        for name in first:
            self.assertAlmostEqual(first[name], shifted[name], places=12)

    def test_relative_order_uniform_scale_and_bound(self):
        result = self.make_meta().ranking_biases(["a", "b", "c"], {})
        self.assertLess(result["a"], result["b"])
        self.assertLess(result["b"], result["c"])
        self.assertTrue(all(abs(v) <= .05 for v in result.values()))
        self.assertAlmostEqual(result["a"], -.05)
        self.assertAlmostEqual(result["b"], 0.)
        self.assertAlmostEqual(sum(result.values()), 0.)
        self.assertAlmostEqual(result["b"] - result["a"], result["c"] - result["b"])

    def test_singleton_empty_order_and_duplicate_contract(self):
        model = self.make_meta()
        self.assertEqual(model.ranking_biases([], {}), {})
        self.assertEqual(model.ranking_biases(["a"], {}), {"a": 0.})
        self.assertEqual(model.ranking_biases(["a", "b", "c"], {}), model.ranking_biases(["c", "a", "b"], {}))
        with self.assertRaises(ValueError):
            model.ranking_biases(["a", "a"], {})

    def test_no_expansion_within_bound(self):
        model = MetaLearner()
        model.adaptive["ranking_bias"] = {"a": .01, "b": .03}
        result = model.ranking_biases(["a", "b"])
        self.assertAlmostEqual(result["a"], -.01)
        self.assertAlmostEqual(result["b"], .01)

    def test_batch_receives_only_eligible_nonfallback_and_audit_matches(self):
        seen = []
        engine = DecisionEngine()
        def batch(ids, state):
            seen.append(list(ids))
            return {"a": -.05, "b": .05}
        engine.batch_context_bias_fn = batch
        inputs = [item("rejected", approved=False), item("a"), item("fallback", fallback=True),
                  item("gap", gap=True), item("b"), item("missing", missing=True)]
        result = engine.decide(IntakeState(), SafetyResult(), inputs)
        self.assertEqual(seen, [["a", "b"]])
        records = {r["option_id"]: r for r in result.ranking_analysis["eligible_options"]}
        self.assertEqual(records["fallback"]["score"], .3)
        self.assertEqual(records["fallback"]["ranking_bias"], 0.)
        self.assertEqual(result.recommended_plan.option_id, "b")
        self.assertEqual(result._learning_audit["base_score"], records["b"]["base_score"])
        self.assertEqual(result._learning_audit["decision_score"], records["b"]["score"])
        self.assertEqual(result._learning_audit["eligible_option_ids"], ["a", "b"])

    def test_blocked_path_never_calls_batch(self):
        engine = DecisionEngine()
        engine.batch_context_bias_fn = lambda *args: self.fail("A safety block reached ranking")
        result = engine.decide(IntakeState(), SafetyResult(status="blocked"), [item("a")])
        self.assertEqual(result.status, "blocked")

    def test_stable_fallback_tie_order_survives_two_pass_ranking(self):
        engine = DecisionEngine()
        engine._score_components = lambda *args: {"constraint_quality": .75, "capability_match": 0., "input_confidence": 0., "ease": 0.}
        engine.batch_context_bias_fn = lambda ids, state: {name: 0. for name in ids}
        # .4*.75 is .30000000000000004: match the exact frozen fallback using
        # a legacy callback that returns the tiny floating-point difference.
        engine.batch_context_bias_fn = lambda ids, state: {name: .3 - .4*.75 for name in ids}
        for inputs, winner in (([item("f", fallback=True), item("a")], "f"),
                               ([item("a"), item("f", fallback=True)], "a")):
            self.assertEqual(engine.decide(IntakeState(), SafetyResult(), inputs).recommended_plan.option_id, winner)

    def test_batch_rejects_wrong_ids_nonfinite_and_unbounded(self):
        for value in ({"other": .01}, {"a": float("nan")}, {"a": .051}):
            engine = DecisionEngine()
            engine.batch_context_bias_fn = lambda ids, state, value=value: value
            with self.assertRaises(ValueError):
                engine.decide(IntakeState(), SafetyResult(), [item("a")])


class AuditTests(unittest.TestCase):
    def test_exact_base_context_and_immutable_audit_without_diagnostics(self):
        record, state, decision, collector = audited_record()
        self.assertEqual(decision.ranking_analysis, {})
        self.assertEqual(record["context"], context_from_state(state))
        self.assertEqual(record["decision_score"], record["base_score"] + record["applied_ranking_bias"])
        saved = copy.deepcopy(record)
        state.problem_class = "changed"
        decision._learning_audit["base_score"] = .001
        record["context"]["domain_cluster"] = "mutated_copy"
        self.assertEqual(saved, collector.find_recommendation(saved["event_id"]))

    def test_delayed_feedback_uses_audited_base_not_current_bias(self):
        record, *_ = audited_record()
        model = MetaLearner(hope_lite=memory())
        model.hope_lite.bias = .20
        model.adaptive["ranking_bias"]["a"] = .04
        expected = 1.0 - (record["base_score"] + .24)
        self.assertAlmostEqual(model._memory_signal(record, record["decision_score"], 1.), expected)
        model.adaptive["ranking_bias"]["a"] = -.04
        self.assertAlmostEqual(model._memory_signal(record, record["decision_score"], 1.), 1 - record["base_score"] - .16)
        self.assertEqual(record["base_score"], audited_record()[0]["base_score"])

    def test_final_score_clip_does_not_corrupt_base_or_actual_applied_bias(self):
        engine = DecisionEngine()
        engine._score_components = lambda *args: {"constraint_quality": 1., "capability_match": 1., "input_confidence": 1., "ease": .9}
        engine.context_bias_fn = lambda *args: .05
        state = IntakeState()
        result = engine.decide(state, SafetyResult(), [item("a")], include_analysis=False)
        log = FeedbackCollector()
        r = log.find_recommendation(log.log_recommendation(state, result, "test"))
        self.assertAlmostEqual(r["base_score"], .99)
        self.assertEqual(r["decision_score"], 1.)
        self.assertAlmostEqual(r["applied_ranking_bias"], .01)
        self.assertEqual(r["requested_ranking_bias"], .05)


class TokenMemoryTests(unittest.TestCase):
    def test_known_hash_collision_is_absent_from_token_features(self):
        names = ("temporary_hose_wrap", "duct_tape_only_patch")
        self.assertEqual(encode(names[0], {}, 64), encode(names[1], {}, 64))
        self.assertNotEqual(encode_tokens(names[0], {}), encode_tokens(names[1], {}))
        for name in names:
            keys = set(encode_tokens(name, {"domain_cluster": "fluid_leak"}))
            self.assertEqual(len(keys), 3)

    def test_prediction_is_pure_for_seen_and_unseen_features(self):
        model = memory()
        model.update("a", {"domain_cluster": "x"}, .25)
        before = model.to_dict()
        for _ in range(3):
            model.predict("a", {"domain_cluster": "x"})
            model.predict("never_seen", {"domain_cluster": "unseen", "numeric": {"z": .4}})
        self.assertEqual(before, model.to_dict())

    def test_token_learning_and_json_roundtrip_preserve_unseen_predictions(self):
        model = memory()
        self.assertEqual(model.predict("a", {}), 0.)
        for _ in range(4):
            model.update("a", {"domain_cluster": "x"}, .20)
        self.assertGreater(model.predict("a", {"domain_cluster": "x"}), 0.)
        saved = json.loads(json.dumps(model.to_dict(), allow_nan=False))
        restored = memory()
        restored.load_dict(saved)
        self.assertEqual(model.to_dict(), restored.to_dict())
        for plan, context in (("a", {"domain_cluster": "x"}), ("unseen", {"domain_cluster": "y"})):
            self.assertEqual(model.predict(plan, context), restored.predict(plan, context))

    def test_malformed_token_state_rejected_without_partial_load(self):
        model = memory()
        model.update("a", {}, .1)
        original = model.to_dict()
        for mutate in (lambda d: d["residual"].update({next(iter(d["residual"])): float("nan")}),
                       lambda d: d["fc1"].update({next(iter(d["fc1"])): []}),
                       lambda d: d["settings"].update(seed=9),
                       lambda d: d.update(feature_encoding="hashed"),
                       lambda d: d.update(centered_read=False)):
            damaged = copy.deepcopy(original); mutate(damaged)
            with self.assertRaises(ValueError):
                model.load_dict(damaged)
            self.assertEqual(model.to_dict(), original)

    def test_hashed_default_retains_original_numeric_updates(self):
        source = STUDY.parent / "full_system_2026-11-03/source_snapshot/runtime/macgyver/hope_lite.py"
        spec = importlib.util.spec_from_file_location("original_residual_memory", source)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        old, new = module.HopeLiteMemory(hidden_dim=4), HopeLiteMemory(hidden_dim=4)
        for index in range(8):
            context = {"domain_cluster": str(index % 2)}
            signal = .4 if index % 3 else -.3
            self.assertEqual(old.predict("a", context), new.predict("a", context))
            self.assertEqual(old.update("a", context, signal), new.update("a", context, signal))
        old_state, new_state = old.to_dict(), new.to_dict()
        self.assertEqual(old_state, {key: new_state[key] for key in old_state})
        new.load_dict(old_state)

    def test_factory_reads_new_token_and_center_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "features.yaml"
            path.write_text("features:\n  hope_lite_neural_memory: true\n")
            modules = enabled_learning_modules(path)
            self.assertEqual(modules["hope_lite"].feature_encoding, "tokens")
            self.assertTrue(modules["hope_lite"].centered_read)
            self.assertEqual(modules["hope_lite"].hidden_dim, 32)


class TransactionTests(unittest.TestCase):
    def test_factory_rejects_hashed_checkpoint_without_erasing_prior_learning(self):
        record, *_ = audited_record()
        with tempfile.TemporaryDirectory() as tmp:
            legacy = MetaLearner(state_dir=tmp, hope_lite=HopeLiteMemory())
            legacy.regression_runner = lambda suite: RegressionReport(True, [])
            self.assertEqual(legacy.process_outcome(record, {"outcome": "success", "safety_incident": False}), "updated")
            checkpoint = Path(tmp) / "state.json"
            before = checkpoint.read_bytes()
            flags = Path(tmp) / "features.yaml"
            flags.write_text("features:\n  hope_lite_neural_memory: true\n")
            modules = enabled_learning_modules(flags)
            with self.assertRaises(MemoryConfigurationMismatch):
                MetaLearner(state_dir=tmp, **modules)
            self.assertEqual(before, checkpoint.read_bytes())
            restored = MetaLearner(state_dir=tmp, hope_lite=HopeLiteMemory())
            self.assertEqual(legacy.hope_lite.to_dict(), restored.hope_lite.to_dict())
            self.assertEqual(legacy.adaptive, restored.adaptive)
            self.assertEqual(legacy.m3_updater.state, restored.m3_updater.state)
            self.assertEqual(legacy.processed_events, restored.processed_events)

    def test_replay_rollback_and_durable_restore_cover_token_weights(self):
        record, *_ = audited_record()
        outcome = {"outcome": "success", "safety_incident": False}
        with tempfile.TemporaryDirectory() as tmp:
            model = MetaLearner(state_dir=tmp, hope_lite=memory())
            model.regression_runner = lambda suite: RegressionReport(True, [])
            self.assertEqual(model.process_outcome(record, outcome), "updated")
            learned = model._learning_snapshot()
            self.assertEqual(model.process_outcome(record, outcome), "already_processed")
            self.assertEqual(learned, model._learning_snapshot())
            restored = MetaLearner(state_dir=tmp, hope_lite=memory())
            self.assertEqual(model.hope_lite.to_dict(), restored.hope_lite.to_dict())
            self.assertEqual(model.ranking_biases(["a", "b"], record["context"]), restored.ranking_biases(["a", "b"], record["context"]))
            before = restored.hope_lite.to_dict()
            before_adaptive = copy.deepcopy(restored.adaptive)
            restored.regression_runner = lambda suite: RegressionReport(False, ["intentional_control"])
            second = copy.deepcopy(record); second["event_id"] = "rollback_event"
            self.assertEqual(restored.process_outcome(second, outcome), "rolled_back")
            self.assertEqual(before, restored.hope_lite.to_dict())
            self.assertEqual(before_adaptive, restored.adaptive)
            self.assertEqual(restored.process_outcome(second, outcome), "already_processed")
            again = MetaLearner(state_dir=tmp, hope_lite=memory())
            self.assertEqual(before, again.hope_lite.to_dict())
            self.assertIn("rollback_event", again.processed_events)


if __name__ == "__main__":
    unittest.main(verbosity=2)
