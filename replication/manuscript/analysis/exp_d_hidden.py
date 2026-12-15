"""Post hoc, after D5 was read: how much of the small memory's output on the band comes through its hidden layer."""
import json
import math
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from macgyver.hope_lite import HopeLiteMemory, encode  # noqa: E402

PRIOR = {"option_0": .60, "option_1": .58}


def truth(plan, x):
    inside = .33 < x < .67
    return (.75 if inside else .35) if plan == "option_0" else (.35 if inside else .75)


def spread(values):
    return (sum(v * v for v in values) / len(values) - (sum(values) / len(values)) ** 2) ** .5


def fit(hidden, eta, events, alpha):
    memory = HopeLiteMemory(input_dim=64, hidden_dim=hidden, retention_alpha=alpha, learning_rate_eta=eta)
    rng = random.Random(1)
    for _ in range(events):
        plan, x = rng.choice(list(PRIOR)), rng.random()
        context = {"numeric": {"x": x}}
        outcome = 1.0 if rng.random() < truth(plan, x) else 0.0
        memory.update(plan, context, outcome - PRIOR[plan] - memory.predict(plan, context))
    grid = [(plan, (i + .5) / 50) for plan in PRIOR for i in range(50)]
    error = [(memory.predict(p, {"numeric": {"x": x}}) - (truth(p, x) - PRIOR[p])) ** 2 for p, x in grid]
    through_hidden, through_linear = [], []
    for plan, x in grid:
        features = encode(plan, {"numeric": {"x": x}}, 64)
        _, activations = memory._forward(features)
        through_hidden.append(sum(w * v for w, v in zip(memory.fc2, activations)))
        through_linear.append(sum(memory.residual[i] * v for i, v in features.items()) + memory.bias)
    return {"rmse": (sum(error) / len(error)) ** .5, "sd_hidden": spread(through_hidden), "sd_linear": spread(through_linear)}


zero = math.sqrt(sum((truth(p, (i + .5) / 50) - PRIOR[p]) ** 2 for p in PRIOR for i in range(50)) / 100)
report = {"zero_correction_rmse": zero, "tuned": fit(32, .003, 1500, .999), "tuned_no_hidden": fit(0, .003, 1500, .999), "long_tuned": fit(32, .003, 20000, .999),
          "long_no_retention_decay": fit(32, .03, 20000, 1.0), "long_no_hidden": fit(0, .03, 20000, 1.0)}
(REPO / "manuscript" / "results" / "exp_d_hidden.json").write_text(json.dumps(report, indent=1))
print(json.dumps(report))
