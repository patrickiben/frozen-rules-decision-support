"""Independent numerical/interface checks; no arm performance outcomes."""
import copy
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import tempfile

STUDY = Path(__file__).resolve().parent
RUNTIME = STUDY / "runtime"
sys.path.insert(0, str(RUNTIME))
from macgyver.hope_lite import HopeLiteMemory, encode_tokens
from macgyver.meta import MetaLearner, RegressionReport, enabled_learning_modules
from macgyver.pipeline import MacGyverPipeline


def main():
    assertions = 0
    def check(condition, message):
        nonlocal assertions
        assertions += 1
        if not condition:
            raise AssertionError(message)

    # Central differences of a fixed local squared-error target independently
    # check every active parameter, including both neural layers and residuals.
    memory = HopeLiteMemory(hidden_dim=2, retention_alpha=1., learning_rate_eta=.003,
                            feature_encoding="tokens", centered_read=True)
    context = {"domain_cluster": "independent_context", "numeric": {"x": .3}}
    keys = list(encode_tokens("independent_plan", context))
    memory.fc1 = {key: [.2, .3] for key in keys}
    memory.fc1_bias = [.3, .4]
    memory.fc2 = [.4, -.2]
    memory.residual = {key: .1 for key in keys}
    memory.bias = -.1
    saved = memory.to_dict()
    initial = memory.predict("independent_plan", context)
    signal = -.23
    target = initial + signal
    paths = [("fc1", key, j) for key in keys for j in range(2)]
    paths += [("fc1_bias", j) for j in range(2)] + [("fc2", j) for j in range(2)]
    paths += [("residual", key) for key in keys] + [("bias",)]
    def get(document, path):
        value = document
        for key in path:
            value = value[key]
        return value
    def perturb(document, path, amount):
        out = copy.deepcopy(document)
        parent = out
        for key in path[:-1]:
            parent = parent[key]
        parent[path[-1]] += amount
        return out
    def loss(document):
        clone = HopeLiteMemory(hidden_dim=2, retention_alpha=1., learning_rate_eta=.003,
                               feature_encoding="tokens", centered_read=True)
        clone.load_dict(document)
        return (clone.predict("independent_plan", context) - target) ** 2
    step = 1e-6
    gradients = {path: (loss(perturb(saved, path, step)) - loss(perturb(saved, path, -step))) / (2*step) for path in paths}
    memory.update("independent_plan", context, signal)
    updated = memory.to_dict()
    errors = []
    for path, gradient in gradients.items():
        expected = get(saved, path) - .003 * gradient
        error = abs(get(updated, path) - expected)
        errors.append(error)
        check(error < 2e-10, "Finite-difference gradient mismatch: " + repr(path))

    # Joint readout math, with independently generated raw corrections and a
    # common shift. No serialized parameters or private updater are reused.
    rng = random.Random(42991)
    model = MetaLearner()
    max_shift_error = 0.
    max_sum = 0.
    for case in range(300):
        ids = ["plan_" + str(i) for i in range(rng.randrange(1, 10))]
        values = {name: rng.uniform(-50., 50.) for name in ids}
        shift = rng.uniform(-1e4, 1e4)
        model._raw_ranking_bias = lambda name, context=None: values[name]
        first = model.ranking_biases(ids, {})
        model._raw_ranking_bias = lambda name, context=None: values[name] + shift
        second = model.ranking_biases(list(reversed(ids)), {})
        for name in ids:
            error = abs(first[name] - second[name])
            max_shift_error = max(max_shift_error, error)
            check(error < 1e-10, "Readout changed under common offset")
            check(abs(first[name]) <= .05 and abs(second[name]) <= .05, "Readout escaped strict bound")
        max_sum = max(max_sum, abs(math.fsum(first.values())))
        check(abs(math.fsum(first.values())) < 1e-12, "Readout failed to center")
        ordered = sorted(ids, key=values.get)
        check(all(first[a] <= first[b] for a, b in zip(ordered, ordered[1:])), "Readout reversed raw ordering")
        if len(ids) == 1:
            check(first == {ids[0]: 0.}, "Singleton received an absolute correction")

    # JSON snapshots must preserve arbitrary future unseen-token predictions;
    # predicting them cannot add columns or alter the dictionary.
    restored = HopeLiteMemory(hidden_dim=2, retention_alpha=1., learning_rate_eta=.003,
                              feature_encoding="tokens", centered_read=True)
    restored.load_dict(json.loads(json.dumps(updated, sort_keys=True)))
    before_read = restored.to_dict()
    for case in range(20):
        plan, ctx = "unseen_" + str(case), {"domain_cluster": "new_" + str(case)}
        check(memory.predict(plan, ctx) == restored.predict(plan, ctx), "Unseen prediction changed after serialization")
    check(restored.to_dict() == before_read, "Unseen prediction inserted learned state")

    # A genuine old-format dense checkpoint is valid with the explicit legacy
    # configuration. The new public token factory must refuse incompatible
    # settings visibly, rather than zeroing the whole transaction as corruption.
    with tempfile.TemporaryDirectory(prefix="learning-migration-crosscheck-") as tmp:
        directory = Path(tmp)
        dense = HopeLiteMemory(hidden_dim=32, learning_rate_eta=.003)
        writer = MetaLearner(state_dir=directory, hope_lite=dense)
        writer.adaptive["ranking_bias"]["saved_plan"] = .037
        dense.update("saved_plan", {"domain_cluster": "saved_domain"}, .2)
        writer._save_adaptive()
        document = json.loads((directory / "state.json").read_text())
        for key in ("feature_encoding", "centered_read", "settings"):
            document["hope_lite"].pop(key)
        (directory / "state.json").write_text(json.dumps(document))
        original_bytes = (directory / "state.json").read_bytes()
        legacy = MetaLearner(state_dir=directory, hope_lite=HopeLiteMemory(hidden_dim=32, learning_rate_eta=.003))
        check(legacy.adaptive["ranking_bias"].get("saved_plan") == .037, "Legacy compatible state was reset")
        check(legacy.hope_lite.predict("saved_plan", {"domain_cluster": "saved_domain"}) == dense.predict("saved_plan", {"domain_cluster": "saved_domain"}), "Legacy dense prediction changed")
        features = directory / "features.yaml"
        features.write_text("features:\n  hope_lite_neural_memory: true\n")
        modules = enabled_learning_modules(features)
        check(modules["hope_lite"].feature_encoding == "tokens", "Public factory did not enable token encoding")
        check(modules["hope_lite"].centered_read, "Public factory did not enable centered readout")
        caught = None
        try:
            MacGyverPipeline(state_dir=directory, learning_modules=modules)
        except ValueError as exc:
            caught = type(exc).__name__
        check(caught == "MemoryConfigurationMismatch", "Valid old checkpoint was silently reset instead of explicit migration refusal")
        check((directory / "state.json").read_bytes() == original_bytes, "Migration refusal changed the valid checkpoint")

    files = ["macgyver/meta.py", "macgyver/decision.py", "macgyver/feedback.py", "macgyver/hope_lite.py", "config/hope_lite.json"]
    receipt = {"status": "PASS", "scope": "Independent numerical and persistence/interface controls only; no outcome or utility experiment.",
               "assertions": assertions, "finite_difference_parameters": len(paths), "maximum_parameter_error": max(errors),
               "generated_readout_cases": 300, "maximum_common_shift_difference": max_shift_error,
               "maximum_centering_sum": max_sum, "legacy_dense_restore": "PASS", "explicit_factory_migration_refusal": "PASS",
               "source_sha256": {name: hashlib.sha256((RUNTIME / name).read_bytes()).hexdigest() for name in files},
               "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (STUDY / "INDEPENDENT_LEARNING_CROSSCHECK.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
