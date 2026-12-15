"""HOPE-lite: a 2-layer residual memory for non-safety ranking. Off unless its flag is on.

Follows the design: out = fc2(relu(fc1(x))) + residual(x), trained on a local squared-error
objective by the retention-gated update theta <- alpha * theta - eta * gradient. The target is
generated from the memory's own guess plus the observed residual. Pure Python, so it runs
wherever the Core runs. It reads no safety parameter, and its only output is a ranking
correction that the caller clips to the bound. Setting hidden_dim to 0 gives the same model
without its hidden layer, which is the comparator for whether that layer adds anything.
"""
import math
import random
import zlib

UNKNOWN = {None, "", "unknown", "none", "general"}
WEIGHT_LIMIT = 1e3


def encode(plan_id, context, dim):
    """Sparse features for one option in one context. Hash buckets are stable across runs."""
    features = {}

    def add(token, value=1.0):
        index = zlib.crc32(token.encode("utf-8")) % dim
        features[index] = features.get(index, 0.0) + value

    plan = f"plan={plan_id}"
    add(plan)
    for field in ("domain_cluster", "environment_class", "user_skill"):
        value = context.get(field)
        if value not in UNKNOWN:
            add(f"{field}={value}")
            add(f"{plan}|{field}={value}")
    for name, value in sorted((context.get("numeric") or {}).items()):
        add(f"num={name}", value)
        add(f"{plan}|num={name}", value)
    return features


class HopeLiteMemory:
    """Non-safety self-modifying memory. Its parameters have no path to any frozen value."""

    def __init__(self, input_dim=64, hidden_dim=32, retention_alpha=.999, learning_rate_eta=.01, seed=20261102, frozen_parameter_names=()):
        if type(input_dim) is not int or input_dim < 1 or type(hidden_dim) is not int or hidden_dim < 0:
            raise ValueError("HOPE-lite dimensions must be integers")
        if not 0.0 <= retention_alpha <= 1.0 or not learning_rate_eta >= 0.0:
            raise ValueError("HOPE-lite retention and rate are out of range")
        self.input_dim, self.hidden_dim = input_dim, hidden_dim
        self.retention_alpha, self.learning_rate_eta = float(retention_alpha), float(learning_rate_eta)
        self.seed = seed
        self.frozen = set(frozen_parameter_names)
        self.reset()

    def reset(self):
        rng = random.Random(self.seed)
        scale = 1.0 / math.sqrt(self.input_dim)
        self.fc1 = [[rng.gauss(0.0, scale) for _ in range(self.input_dim)] for _ in range(self.hidden_dim)]
        self.fc1_bias = [rng.gauss(0.0, scale) for _ in range(self.hidden_dim)]
        self.fc2 = [0.0] * self.hidden_dim
        self.residual = [0.0] * self.input_dim
        self.bias = 0.0
        self.updates = 0

    def _hidden(self, x):
        return [max(0.0, sum(row[i] * v for i, v in x.items()) + b) for row, b in zip(self.fc1, self.fc1_bias)]

    def _forward(self, x):
        hidden = self._hidden(x)
        out = sum(w * h for w, h in zip(self.fc2, hidden)) + sum(self.residual[i] * v for i, v in x.items()) + self.bias
        return out, hidden

    def predict(self, plan_id, context):
        return self._forward(encode(plan_id, context, self.input_dim))[0]

    def update(self, plan_id, context, signal):
        """One local L2 step toward the memory's own guess plus the observed residual. Returns the squared error."""
        if not math.isfinite(signal):
            return None
        x = encode(plan_id, context, self.input_dim)
        out, hidden = self._forward(x)
        target = out + signal
        gradient = 2.0 * (out - target)
        alpha, eta = self.retention_alpha, self.learning_rate_eta
        # Each parameter's gradient is read from the pre-update values, as in a single backward pass.
        if "fc1" not in self.frozen:
            for j, h in enumerate(hidden):
                weight = self.fc2[j]
                row = self.fc1[j]
                for i in range(self.input_dim):
                    row[i] *= alpha
                if h > 0.0:
                    for i, v in x.items():
                        row[i] -= eta * gradient * weight * v
                    self.fc1_bias[j] = alpha * self.fc1_bias[j] - eta * gradient * weight
                else:
                    self.fc1_bias[j] *= alpha
        if "fc2" not in self.frozen:
            for j, h in enumerate(hidden):
                self.fc2[j] = alpha * self.fc2[j] - eta * gradient * h
        if "residual" not in self.frozen:
            for i in range(self.input_dim):
                self.residual[i] *= alpha
            for i, v in x.items():
                self.residual[i] -= eta * gradient * v
            self.bias = alpha * self.bias - eta * gradient
        self.updates += 1
        return (out - target) ** 2

    def to_dict(self):
        return {"input_dim": self.input_dim, "hidden_dim": self.hidden_dim, "fc1": [list(row) for row in self.fc1], "fc1_bias": list(self.fc1_bias),
                "fc2": list(self.fc2), "residual": list(self.residual), "bias": self.bias, "updates": self.updates}

    def validate(self, data):
        """Raise ValueError unless the document fits this module exactly. Nothing is applied here."""
        if not isinstance(data, dict) or data.get("input_dim") != self.input_dim or data.get("hidden_dim") != self.hidden_dim:
            raise ValueError("HOPE-lite shape does not match")
        rows, bias1, fc2, residual = data.get("fc1"), data.get("fc1_bias"), data.get("fc2"), data.get("residual")
        if not all(isinstance(v, list) for v in (rows, bias1, fc2, residual)):
            raise ValueError("HOPE-lite parameters must be lists")
        if len(rows) != self.hidden_dim or len(bias1) != self.hidden_dim or len(fc2) != self.hidden_dim or len(residual) != self.input_dim:
            raise ValueError("HOPE-lite parameter sizes do not match")
        if any(not isinstance(row, list) or len(row) != self.input_dim for row in rows):
            raise ValueError("HOPE-lite row sizes do not match")
        values = [v for row in rows for v in row] + bias1 + fc2 + residual + [data.get("bias")]
        if any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > WEIGHT_LIMIT for v in values):
            raise ValueError("HOPE-lite parameter is nonfinite or out of range")
        if type(data.get("updates")) is not int or data["updates"] < 0:
            raise ValueError("HOPE-lite update count is invalid")

    def load_dict(self, data):
        self.validate(data)
        self.fc1 = [[float(v) for v in row] for row in data["fc1"]]
        self.fc1_bias = [float(v) for v in data["fc1_bias"]]
        self.fc2 = [float(v) for v in data["fc2"]]
        self.residual = [float(v) for v in data["residual"]]
        self.bias = float(data["bias"])
        self.updates = data["updates"]
