"""A small instance of Hope (Behrouz et al., Nested Learning, Sections 7 and 8). Max tier only; needs PyTorch.

Five self-referential memories generate their own keys, values, rate and retention. Each is
M(x) = x + W1 relu(W2 x), updated chunk-wise by DGD:
    M_t = M_{t-1} (alpha_t I - eta_t k_t k_t^T) - eta_t grad ||M(k_t) - M(v_t)||^2.
Reads go through a static projection W_q and then a sequential Continuum Memory System: three MLP blocks
whose parameters update in context at three frequencies. Every initial state is meta-learned.

Choices the paper leaves open: the decorrelation term acts on input-side weights, since it is derived for linear
memory; rate and retention are range-limited scalars; in-context CMS updates are first-order; local convolutions
are omitted, because events are not a token sequence. Added for stability, because early training diverged: the
inner error is clipped to unit norm and memory weights are clamped. The only output is a ranking correction that
the caller clips to the bound. Nothing here can read or write a safety parameter.
"""
import math
import zlib

import torch
from torch import nn

MEMORIES = ("k", "v", "eta", "alpha", "memory")
CODE_DIM = 16
NUMERIC_SLOTS = 2
FEATURE_DIM = CODE_DIM * 3 + NUMERIC_SLOTS * (1 + CODE_DIM) + 2
ETA_MAX = 0.5
RETENTION_FLOOR = 0.8
WEIGHT_LIMIT = 1e4
WEIGHT_CLAMP = 20.0


def name_code(name, dim=CODE_DIM):
    """A fixed random unit code for a name. Names are not learned, so a new option or domain needs no retraining."""
    generator = torch.Generator().manual_seed(zlib.crc32(str(name).encode("utf-8")))
    code = torch.randn(dim, generator=generator)
    return code / code.norm()


def features(option_code, domain_code, numeric, target=None):
    """Option, domain, their product, numeric context alone and per option, then the write slot. Last axis is the feature axis."""
    parts = [option_code, domain_code, option_code * domain_code, numeric]
    parts += [option_code * numeric[..., i:i + 1] for i in range(NUMERIC_SLOTS)]
    written = torch.zeros_like(option_code[..., :1]) if target is None else torch.ones_like(option_code[..., :1])
    value = torch.zeros_like(written) if target is None else target.unsqueeze(-1)
    return torch.cat(parts + [value, written], dim=-1)


class HopeBlock(nn.Module):
    def __init__(self, dim=32, hidden=32, cms_chunks=(8, 32, 128), cms_rates=(.02, .01, .005), chunk=4, seed=20261102):
        super().__init__()
        torch.manual_seed(seed)
        self.dim, self.hidden, self.chunk = dim, hidden, chunk
        self.cms_chunks, self.cms_rates = tuple(cms_chunks), tuple(cms_rates)
        self.write_in = nn.Linear(FEATURE_DIM, dim, bias=False)
        self.query = nn.Linear(FEATURE_DIM, dim, bias=False)  # W_q: the only non-adaptive projection.
        self.initial = nn.ParameterDict()
        for name in MEMORIES:
            self.initial[f"{name}_1"] = nn.Parameter(torch.randn(dim, hidden) * .02)
            self.initial[f"{name}_2"] = nn.Parameter(torch.randn(hidden, dim) * .1)
        for level in range(len(self.cms_chunks)):
            self.initial[f"cms{level}_1"] = nn.Parameter(torch.randn(dim, hidden) * .02)
            self.initial[f"cms{level}_2"] = nn.Parameter(torch.randn(hidden, dim) * .1)
        self.rate_out = nn.Linear(dim, 1)
        self.retain_out = nn.Linear(dim, 1)
        nn.init.constant_(self.rate_out.bias, -1.0)
        nn.init.constant_(self.retain_out.bias, 4.0)
        self.head = nn.Linear(dim, 1)
        nn.init.zeros_(self.head.weight)
        nn.init.zeros_(self.head.bias)

    def initial_state(self, batch):
        state = {name: param.unsqueeze(0).expand(batch, -1, -1).clone() for name, param in self.initial.items()}
        state["cms_buffers"] = [[] for _ in self.cms_chunks]
        state["seen"] = 0
        return state

    @staticmethod
    def _apply(first, second, x):
        return x + torch.relu(x @ second.transpose(1, 2)) @ first.transpose(1, 2)

    def _memory(self, state, name, x):
        return self._apply(state[f"{name}_1"], state[f"{name}_2"], x)

    def _stack(self, state, x):
        for level in range(len(self.cms_chunks)):
            x = self._apply(state[f"cms{level}_1"], state[f"cms{level}_2"], x)
        return x

    def read(self, state, tokens):
        """tokens: batch, n, features. Returns the correction per token, batch by n, and the memory's output."""
        q = nn.functional.normalize(self.query(tokens), dim=-1)
        o = self._memory(state, "memory", q)
        return torch.tanh(self.head(self._stack(state, o))).squeeze(-1), o

    def write(self, state, tokens, read_tokens=None, targets=None):
        """DGD for one chunk. tokens: batch, chunk, features, carrying the correction target."""
        x = self.write_in(tokens)
        k = nn.functional.normalize(self._memory(state, "k", x), dim=-1)
        v = self._memory(state, "v", x)
        eta = ETA_MAX * torch.sigmoid(self.rate_out(self._memory(state, "eta", x)))
        alpha = RETENTION_FLOOR + (1 - RETENTION_FLOOR) * torch.sigmoid(self.retain_out(self._memory(state, "alpha", x)))
        new = {}
        for name in MEMORIES:
            first, second = state[f"{name}_1"], state[f"{name}_2"]
            target = self._apply(first, second, v)  # Generating its own values for each memory.
            pre = k @ second.transpose(1, 2)
            hidden = torch.relu(pre)
            error = k + hidden @ first.transpose(1, 2) - target
            error = error / error.norm(dim=-1, keepdim=True).clamp(min=1.0)
            pull = (error @ first) * (pre > 0).float()
            for step in range(k.shape[1]):
                key = k[:, step:step + 1]
                e, a = eta[:, step:step + 1], alpha[:, step:step + 1]
                first_grad = 2 * error[:, step].unsqueeze(2) * hidden[:, step].unsqueeze(1)
                second_grad = 2 * pull[:, step].unsqueeze(2) * key
                first = a * first - e * first_grad
                second = a * second - e * (second @ key.transpose(1, 2)) @ key - e * second_grad
            new[f"{name}_1"], new[f"{name}_2"] = first.clamp(-WEIGHT_CLAMP, WEIGHT_CLAMP), second.clamp(-WEIGHT_CLAMP, WEIGHT_CLAMP)
        state = {**state, **new}
        state["seen"] = state["seen"] + k.shape[1]
        if read_tokens is not None:
            state = self._cms_step(state, read_tokens, targets)
        return state

    def _cms_step(self, state, read_tokens, targets):
        """Equation 71: each block's parameters take the summed gradient of the task loss every C steps."""
        q = nn.functional.normalize(self.query(read_tokens), dim=-1)
        o = self._memory(state, "memory", q).detach()
        buffers = [list(b) + [(o, targets.detach())] for b in state["cms_buffers"]]
        new = {"cms_buffers": buffers}
        for level, (size, rate) in enumerate(zip(self.cms_chunks, self.cms_rates)):
            if state["seen"] % size:
                continue
            window = buffers[level]
            buffers[level] = []
            if not window:
                continue
            first, second = state[f"cms{level}_1"], state[f"cms{level}_2"]
            leaf_first, leaf_second = first.detach().requires_grad_(), second.detach().requires_grad_()
            trial = {**state, f"cms{level}_1": leaf_first, f"cms{level}_2": leaf_second}
            with torch.enable_grad():
                inputs = torch.cat([w[0] for w in window], dim=1)
                goal = torch.cat([w[1] for w in window], dim=1)
                prediction = torch.tanh(self.head(self._stack(trial, inputs))).squeeze(-1)
                loss = ((prediction - goal) ** 2).sum()
                grads = torch.autograd.grad(loss, (leaf_first, leaf_second))
            new[f"cms{level}_1"] = first - rate * grads[0].detach()
            new[f"cms{level}_2"] = second - rate * grads[1].detach()
        return {**state, **new}


class HopeBlockMemory:
    """Runtime wrapper with the same interface as the small residual memory. Its state is bound to the anchor by the caller."""

    def __init__(self, model):
        self.model = model.eval()
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)
        self.codes = {}
        self.reset()

    @classmethod
    def from_checkpoint(cls, path):
        saved = torch.load(path, map_location="cpu", weights_only=True)
        model = HopeBlock(**saved["config"])
        model.load_state_dict(saved["weights"])
        return cls(model)

    def reset(self):
        self.state = self.model.initial_state(1)
        self.pending = []
        self.updates = 0

    def _code(self, name):
        if name not in self.codes:
            self.codes[name] = name_code(name)
        return self.codes[name]

    def _tokens(self, plan_id, context, target=None):
        domain = context.get("domain_cluster")
        domain_code = torch.zeros(CODE_DIM) if domain in (None, "", "unknown") else self._code(domain)
        values = list((context.get("numeric") or {}).values())[:NUMERIC_SLOTS]
        numeric = torch.tensor(values + [0.0] * (NUMERIC_SLOTS - len(values)), dtype=torch.float32)
        return features(self._code(plan_id), domain_code, numeric, None if target is None else torch.tensor(float(target)))

    @torch.no_grad()
    def predict(self, plan_id, context):
        out, _ = self.model.read(self.state, self._tokens(plan_id, context).view(1, 1, -1))
        return float(out[0, 0])

    @torch.no_grad()
    def update(self, plan_id, context, signal):
        """The target is the memory's guess plus the residual of its unclipped sum. Writes happen a chunk at a time."""
        if not math.isfinite(signal):
            return None
        target = self.predict(plan_id, context) + signal
        self.pending.append((plan_id, dict(context), target))
        self.updates += 1
        if len(self.pending) >= self.model.chunk:
            writes = torch.stack([self._tokens(p, c, t) for p, c, t in self.pending]).unsqueeze(0)
            reads = torch.stack([self._tokens(p, c) for p, c, _ in self.pending]).unsqueeze(0)
            goals = torch.tensor([t for _, _, t in self.pending], dtype=torch.float32).unsqueeze(0)
            self.state = self.model.write(self.state, writes, reads, goals)
            self.pending = []
        return signal * signal

    def to_dict(self):
        tensors = {k: v.tolist() for k, v in self.state.items() if isinstance(v, torch.Tensor)}
        buffers = [[(o.tolist(), g.tolist()) for o, g in level] for level in self.state["cms_buffers"]]
        return {"tensors": tensors, "buffers": buffers, "seen": self.state["seen"], "pending": [[p, c, t] for p, c, t in self.pending], "updates": self.updates}

    def validate(self, data):
        if not isinstance(data, dict) or not isinstance(data.get("tensors"), dict):
            raise ValueError("Hope block state must be a mapping")
        expected = {k: v.shape for k, v in self.model.initial_state(1).items() if isinstance(v, torch.Tensor)}
        if set(data["tensors"]) != set(expected):
            raise ValueError("Hope block state has the wrong memories")
        for name, shape in expected.items():
            tensor = torch.tensor(data["tensors"][name], dtype=torch.float32)
            if tensor.shape != shape or not torch.isfinite(tensor).all() or tensor.abs().max() > WEIGHT_LIMIT:
                raise ValueError("Hope block state is the wrong shape, nonfinite or out of range")
        if type(data.get("seen")) is not int or type(data.get("updates")) is not int or not isinstance(data.get("pending"), list) or not isinstance(data.get("buffers"), list):
            raise ValueError("Hope block counters are invalid")

    def load_dict(self, data):
        self.validate(data)
        state = {k: torch.tensor(v, dtype=torch.float32) for k, v in data["tensors"].items()}
        state["cms_buffers"] = [[(torch.tensor(o, dtype=torch.float32), torch.tensor(g, dtype=torch.float32)) for o, g in level] for level in data["buffers"]]
        state["seen"] = data["seen"]
        self.state = state
        self.pending = [(p, c, t) for p, c, t in data["pending"]]
        self.updates = data["updates"]
