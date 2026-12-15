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
import hashlib
import json

UNKNOWN = {None, "", "unknown", "none", "general"}
WEIGHT_LIMIT = 1e3


class MemoryConfigurationMismatch(ValueError):
    """A checkpoint requires a different declared model/read configuration."""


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


def encode_tokens(plan_id, context):
    """Exact typed feature identities, without finite hash buckets."""
    features = {}
    def add(parts, value=1.0):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Nonfinite token feature")
        key = json.dumps(parts, ensure_ascii=False, separators=(",", ":"))
        features[key] = features.get(key, 0.0) + float(value)
    add(["plan", str(plan_id)])
    for field in ("domain_cluster", "environment_class", "user_skill"):
        value = context.get(field)
        if value not in UNKNOWN:
            add(["context", field, str(value)])
            add(["interaction", str(plan_id), field, str(value)])
    for name, value in sorted((context.get("numeric") or {}).items()):
        add(["numeric", str(name)], value)
        add(["numeric_interaction", str(plan_id), str(name)], value)
    return features


class HopeLiteMemory:
    """Non-safety self-modifying memory. Its parameters have no path to any frozen value."""

    def __init__(self, input_dim=64, hidden_dim=32, retention_alpha=.999, learning_rate_eta=.01, seed=20261102, frozen_parameter_names=(), feature_encoding="hashed", centered_read=False):
        if type(input_dim) is not int or input_dim < 1 or type(hidden_dim) is not int or hidden_dim < 0:
            raise ValueError("HOPE-lite dimensions must be integers")
        if not 0.0 <= retention_alpha <= 1.0 or not learning_rate_eta >= 0.0:
            raise ValueError("HOPE-lite retention and rate are out of range")
        self.input_dim, self.hidden_dim = input_dim, hidden_dim
        if feature_encoding not in ("hashed", "tokens") or type(centered_read) is not bool:
            raise ValueError("Invalid residual feature encoding or ranking read")
        self.feature_encoding, self.centered_read = feature_encoding, centered_read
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
        if self.feature_encoding == "tokens":
            self.fc1, self.residual = {}, {}
        self.bias = 0.0
        self.updates = 0

    def _hidden(self, x):
        if self.feature_encoding == "tokens":
            columns = {token: self._token_column(token) for token in x}
            return [max(0.0, sum(columns[token][j] * value for token, value in x.items()) + b)
                    for j, b in enumerate(self.fc1_bias)]
        return [max(0.0, sum(row[i] * v for i, v in x.items()) + b) for row, b in zip(self.fc1, self.fc1_bias)]

    def _token_column(self, token):
        if token in self.fc1:
            return self.fc1[token]
        # No cache/parameter insertion during prediction. Lazy decay matches
        # the retention an unseen column would have received at every update.
        seed = int.from_bytes(hashlib.sha256((str(self.seed) + "\0" + token).encode()).digest(), "big")
        rng = random.Random(seed)
        retention = self.retention_alpha ** self.updates if "fc1" not in self.frozen else 1.0
        scale = 1.0 / math.sqrt(self.input_dim)
        return [rng.gauss(0.0, scale) * retention for _ in range(self.hidden_dim)]

    def _forward(self, x):
        hidden = self._hidden(x)
        linear = (sum(self.residual.get(i, 0.0) * v for i, v in x.items()) if self.feature_encoding == "tokens"
                  else sum(self.residual[i] * v for i, v in x.items()))
        out = sum(w * h for w, h in zip(self.fc2, hidden)) + linear + self.bias
        return out, hidden

    def predict(self, plan_id, context):
        x = encode_tokens(plan_id, context) if self.feature_encoding == "tokens" else encode(plan_id, context, self.input_dim)
        return self._forward(x)[0]

    def update(self, plan_id, context, signal):
        """One local L2 step toward the memory's own guess plus the observed residual. Returns the squared error."""
        if not math.isfinite(signal):
            return None
        if self.feature_encoding == "tokens":
            return self._update_tokens(plan_id, context, signal)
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

    def _update_tokens(self, plan_id, context, signal):
        x = encode_tokens(plan_id, context)
        out, hidden = self._forward(x)
        target = out + signal
        gradient = 2.0 * (out - target)
        alpha, eta = self.retention_alpha, self.learning_rate_eta
        if "fc1" not in self.frozen:
            for token in x:
                if token not in self.fc1:
                    self.fc1[token] = self._token_column(token)
            for column in self.fc1.values():
                for j in range(self.hidden_dim):
                    column[j] *= alpha
            for j, h in enumerate(hidden):
                weight = self.fc2[j]
                if h > 0.0:
                    for token, value in x.items():
                        self.fc1[token][j] -= eta * gradient * weight * value
                    self.fc1_bias[j] = alpha * self.fc1_bias[j] - eta * gradient * weight
                else:
                    self.fc1_bias[j] *= alpha
        if "fc2" not in self.frozen:
            for j, h in enumerate(hidden):
                self.fc2[j] = alpha * self.fc2[j] - eta * gradient * h
        if "residual" not in self.frozen:
            for token in self.residual:
                self.residual[token] *= alpha
            for token, value in x.items():
                self.residual[token] = self.residual.get(token, 0.0) - eta * gradient * value
            self.bias = alpha * self.bias - eta * gradient
        self.updates += 1
        return (out - target) ** 2

    def _settings(self):
        return {"seed": self.seed, "retention_alpha": self.retention_alpha,
                "learning_rate_eta": self.learning_rate_eta, "frozen_parameters": sorted(self.frozen)}

    def to_dict(self):
        if self.feature_encoding == "tokens":
            return {"input_dim": self.input_dim, "hidden_dim": self.hidden_dim,
                    "feature_encoding": "tokens", "centered_read": self.centered_read,
                    "settings": self._settings(),
                    "fc1": {key: list(column) for key, column in self.fc1.items()},
                    "fc1_bias": list(self.fc1_bias), "fc2": list(self.fc2),
                    "residual": dict(self.residual), "bias": self.bias, "updates": self.updates}
        return {"input_dim": self.input_dim, "hidden_dim": self.hidden_dim, "fc1": [list(row) for row in self.fc1], "fc1_bias": list(self.fc1_bias),
                "fc2": list(self.fc2), "residual": list(self.residual), "bias": self.bias, "updates": self.updates,
                "feature_encoding": "hashed", "centered_read": self.centered_read, "settings": self._settings()}

    def validate(self, data):
        """Raise ValueError unless the document fits this module exactly. Nothing is applied here."""
        if not isinstance(data, dict):
            raise ValueError("HOPE-lite state must be an object")
        if data.get("input_dim") != self.input_dim or data.get("hidden_dim") != self.hidden_dim:
            raise MemoryConfigurationMismatch("Checkpoint dimensions differ; use its original configuration or a new state directory")
        if data.get("feature_encoding", "hashed") != self.feature_encoding or data.get("centered_read", False) != self.centered_read:
            raise MemoryConfigurationMismatch("Checkpoint feature/read configuration differs; use its original configuration or a new state directory")
        if data.get("settings", self._settings()) != self._settings():
            raise MemoryConfigurationMismatch("Checkpoint training settings differ; use its original configuration or a new state directory")
        if self.feature_encoding == "tokens":
            self._validate_tokens(data)
            return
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

    def _validate_tokens(self, data):
        if "settings" not in data:
            raise ValueError("Token projections require their deterministic settings")
        columns, linear = data.get("fc1"), data.get("residual")
        bias1, fc2 = data.get("fc1_bias"), data.get("fc2")
        if not isinstance(columns, dict) or not isinstance(linear, dict):
            raise ValueError("Token parameters must be mappings")
        if not isinstance(bias1, list) or not isinstance(fc2, list) or len(bias1) != self.hidden_dim or len(fc2) != self.hidden_dim:
            raise ValueError("Token hidden-layer dimensions do not match")
        for token in set(columns) | set(linear):
            if not isinstance(token, str) or not token:
                raise ValueError("Invalid token identity")
            try:
                parts = json.loads(token)
            except (ValueError, TypeError) as exc:
                raise ValueError("Invalid encoded token") from exc
            if not isinstance(parts, list) or not parts or not all(isinstance(part, str) for part in parts):
                raise ValueError("Invalid typed token")
            if json.dumps(parts, ensure_ascii=False, separators=(",", ":")) != token:
                raise ValueError("Noncanonical token identity")
        if any(not isinstance(column, list) or len(column) != self.hidden_dim for column in columns.values()):
            raise ValueError("Token projection shape does not match")
        values = [v for column in columns.values() for v in column] + list(linear.values()) + bias1 + fc2 + [data.get("bias")]
        if any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > WEIGHT_LIMIT for v in values):
            raise ValueError("Token parameter is nonfinite or out of range")
        if type(data.get("updates")) is not int or data["updates"] < 0:
            raise ValueError("Invalid token update count")

    def load_dict(self, data):
        self.validate(data)
        if self.feature_encoding == "tokens":
            self.fc1 = {key: [float(v) for v in column] for key, column in data["fc1"].items()}
            self.residual = {key: float(value) for key, value in data["residual"].items()}
        else:
            self.fc1 = [[float(v) for v in row] for row in data["fc1"]]
            self.residual = [float(v) for v in data["residual"]]
        self.fc1_bias = [float(v) for v in data["fc1_bias"]]
        self.fc2 = [float(v) for v in data["fc2"]]
        self.bias = float(data["bias"])
        self.updates = data["updates"]
