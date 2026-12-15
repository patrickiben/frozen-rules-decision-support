"""Meta-train the Hope block and a GRU comparator on simulated episodes. Weights go under ~/.cache/macgyver-bot/hope.

The task generator is separate from Experiment D's scenarios. The loss is prequential squared error on the option
chosen, so no privileged information reaches the learner. The outer optimizer is M3 (Algorithm 1) or Adam.
"""
import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from macgyver.hope_block import CODE_DIM, FEATURE_DIM, NUMERIC_SLOTS, HopeBlock, HopeBlockMemory, features

CACHE = Path.home() / ".cache" / "macgyver-bot" / "hope"
RESULTS = Path(__file__).resolve().parent.parent / "manuscript" / "results"
FAMILIES = ("none", "domain", "linear", "band", "drift")


class M3(torch.optim.Optimizer):
    """Algorithm 1 of the paper, literally: two accumulating momenta, the slow one updated every f steps, each
    orthogonalized by Newton-Schulz, over an accumulating second moment. Newton-Schulz needs a matrix, so a vector
    parameter uses its unit-norm momentum, which the paper leaves open. The epsilon value is also left open.
    """

    def __init__(self, params, lr=3e-4, beta1=.9, beta2=.999, beta3=.9, alpha=.5, epsilon=1e-8, frequency=20, schulz_steps=5, decay=False):
        super().__init__(params, dict(lr=lr, beta1=beta1, beta2=beta2, beta3=beta3, alpha=alpha, epsilon=epsilon, frequency=frequency, schulz_steps=schulz_steps, decay=decay))

    @staticmethod
    def _orthogonal(matrix, steps):
        if matrix.dim() != 2:
            return matrix / (matrix.norm() + 1e-8)
        x = matrix / (torch.linalg.matrix_norm(matrix, ord="fro") + 1e-8)
        for _ in range(steps):
            x = 1.5 * x - .5 * x @ x.T @ x
        return x

    @torch.no_grad()
    def step(self, closure=None):
        for group in self.param_groups:
            for p in group["params"]:
                if p.grad is None:
                    continue
                s = self.state[p]
                if not s:
                    s.update(t=0, fast=torch.zeros_like(p), slow=torch.zeros_like(p), second=torch.zeros_like(p), pending=torch.zeros_like(p), slow_o=torch.zeros_like(p))
                g = p.grad
                s["t"] += 1
                keep = group["beta1"] if group["decay"] else 1.0  # Algorithm 1 never decays; Muon's momentum does.
                s["fast"] = keep * s["fast"] + (group["beta1"] if not group["decay"] else 1 - group["beta1"]) * g
                keep_second = group["beta2"] if group["decay"] else 1.0
                s["second"] = keep_second * s["second"] + (group["beta2"] if not group["decay"] else 1 - group["beta2"]) * g * g
                s["pending"] += g
                if s["t"] % group["frequency"] == 0:
                    keep_slow = group["beta3"] if group["decay"] else 1.0
                    s["slow"] = keep_slow * s["slow"] + (group["beta3"] if not group["decay"] else 1 - group["beta3"]) * s["pending"] / (group["frequency"] if group["decay"] else 1)
                    s["slow_o"] = self._orthogonal(s["slow"], group["schulz_steps"])
                    s["pending"] = torch.zeros_like(p)
                direction = self._orthogonal(s["fast"], group["schulz_steps"]) + group["alpha"] * s["slow_o"]
                if group["decay"]:
                    # The second moment sets one scale per parameter, so orthogonal directions keep their shape.
                    p -= group["lr"] * direction / torch.sqrt(s["second"].mean() + group["epsilon"])
                else:
                    p -= group["lr"] * direction / torch.sqrt(s["second"] + group["epsilon"])


class MetaGRU(nn.Module):
    """A recurrent comparator: same tokens, same loss, no Hope structure."""

    def __init__(self, dim=64, seed=20261102):
        super().__init__()
        torch.manual_seed(seed)
        self.dim, self.chunk = dim, 4
        self.cell = nn.GRUCell(FEATURE_DIM, dim)
        self.out = nn.Sequential(nn.Linear(dim + FEATURE_DIM, dim), nn.ReLU(), nn.Linear(dim, 1))
        nn.init.zeros_(self.out[-1].weight)
        nn.init.zeros_(self.out[-1].bias)
        self.start = nn.Parameter(torch.zeros(dim))

    def initial_state(self, batch):
        return {"h": self.start.unsqueeze(0).expand(batch, -1).clone()}

    def read(self, state, tokens):
        h = state["h"].unsqueeze(1).expand(-1, tokens.shape[1], -1)
        return torch.tanh(self.out(torch.cat([h, tokens], dim=-1))).squeeze(-1), None

    def write(self, state, tokens, read_tokens=None, targets=None):
        h = state["h"]
        for step in range(tokens.shape[1]):
            h = self.cell(tokens[:, step], h)
        return {"h": h}


class GRUMemory(HopeBlockMemory):
    """The recurrent comparator behind the same runtime interface."""

    @classmethod
    def from_checkpoint(cls, path):
        saved = torch.load(path, map_location="cpu", weights_only=True)
        model = MetaGRU(**saved["config"])
        model.load_state_dict(saved["weights"])
        return cls(model)

    def to_dict(self):
        return {"h": self.state["h"].tolist(), "pending": [[p, c, t] for p, c, t in self.pending], "updates": self.updates}

    def validate(self, data):
        if not isinstance(data, dict) or torch.tensor(data.get("h")).shape != self.state["h"].shape or not torch.isfinite(torch.tensor(data["h"])).all():
            raise ValueError("Recurrent state is the wrong shape or nonfinite")

    def load_dict(self, data):
        self.validate(data)
        self.state = {"h": torch.tensor(data["h"], dtype=torch.float32)}
        self.pending = [(p, c, t) for p, c, t in data["pending"]]
        self.updates = data["updates"]


def sample_codes(rng, batch, count):
    codes = torch.randn(batch, count, CODE_DIM, generator=rng)
    return codes / codes.norm(dim=-1, keepdim=True)


def sample_tasks(batch, length, generator, numpy_rng, options=5):
    """Random worlds. Returns a dict of tensors: option and domain codes, numeric context, prior and true values per event."""
    option_codes = sample_codes(generator, batch, options)
    domains = 4
    domain_codes = sample_codes(generator, batch, domains)
    prior = torch.tensor(numpy_rng.uniform(.50, .62, (batch, options)), dtype=torch.float32)
    domain_of = torch.tensor(numpy_rng.integers(0, domains, (batch, length)))
    x = torch.tensor(numpy_rng.random((batch, length)), dtype=torch.float32)
    q = torch.full((batch, length, options), .5)
    use_domain = torch.zeros(batch)
    use_numeric = torch.zeros(batch)
    for b in range(batch):
        family = FAMILIES[numpy_rng.integers(0, len(FAMILIES))]
        low, high = numpy_rng.uniform(.25, .45), numpy_rng.uniform(.6, .85)
        base = torch.tensor(numpy_rng.uniform(.35, .65, options), dtype=torch.float32)
        q[b] = base
        keep_labels = numpy_rng.random() < .5
        if family == "none":
            use_domain[b] = float(keep_labels)
            best = int(numpy_rng.integers(0, options))
            q[b, :, best] = high
        elif family == "domain":
            use_domain[b] = 1.0
            best = numpy_rng.integers(0, options, domains)
            for d in range(domains):
                mask = domain_of[b] == d
                q[b, mask] = low
                q[b, mask, int(best[d])] = high
        elif family == "linear":
            use_numeric[b] = 1.0
            for o in range(options):
                a, c = numpy_rng.uniform(low, high), numpy_rng.uniform(low, high)
                q[b, :, o] = a + (c - a) * x[b]
        elif family == "band":
            use_numeric[b] = 1.0
            for o in range(options):
                left = numpy_rng.uniform(0, .7)
                width = numpy_rng.uniform(.2, .5)
                inside = (x[b] > left) & (x[b] < left + width)
                q[b, :, o] = torch.where(inside, torch.tensor(float(high)), torch.tensor(float(low)))
        else:  # drift: the best option changes at a random time.
            use_domain[b] = float(keep_labels)
            change = int(numpy_rng.integers(length // 4, 3 * length // 4))
            first, second = numpy_rng.choice(options, 2, replace=False)
            q[b, :change, int(first)] = high
            q[b, change:, int(second)] = high
            q[b, change:, int(first)] = low
    return {"option_codes": option_codes, "domain_codes": domain_codes, "prior": prior, "domain_of": domain_of, "x": x, "q": q, "use_domain": use_domain, "use_numeric": use_numeric}


def event_tensors(task, start, stop):
    domain = task["domain_codes"].gather(1, task["domain_of"][:, start:stop].unsqueeze(-1).expand(-1, -1, CODE_DIM)) * task["use_domain"].view(-1, 1, 1)
    x = task["x"][:, start:stop] * task["use_numeric"].unsqueeze(1)
    numeric = torch.cat([x.unsqueeze(-1), torch.zeros(*x.shape, NUMERIC_SLOTS - 1)], dim=-1)
    return domain, numeric


def episode(model, task, length, explore, generator, grad=True):
    """Prequential squared error on the chosen option, and the regret of the top-ranked option."""
    batch, options = task["prior"].shape
    state = model.initial_state(batch)
    chunk = model.chunk
    total, baseline, regret, count = 0.0, 0.0, 0.0, 0
    with torch.set_grad_enabled(grad):
        for start in range(0, length - chunk + 1, chunk):
            stop = start + chunk
            domain, numeric = event_tensors(task, start, stop)
            codes = task["option_codes"].unsqueeze(1).expand(-1, chunk, -1, -1)
            read_all = features(codes, domain.unsqueeze(2).expand(-1, -1, options, -1), numeric.unsqueeze(2).expand(-1, -1, options, -1))
            shape = read_all.shape
            scores, _ = model.read(state, read_all.view(batch, chunk * options, -1))
            scores = scores.view(batch, chunk, options)
            with torch.no_grad():
                ranked = (task["prior"].unsqueeze(1) + scores.clamp(-.05, .05)).argmax(-1)
                q = task["q"][:, start:stop]
                regret += float((q.max(-1).values - q.gather(2, ranked.unsqueeze(-1)).squeeze(-1)).mean())
                random_choice = torch.randint(0, options, ranked.shape, generator=generator)
                wander = torch.rand(ranked.shape, generator=generator) < explore
                chosen = torch.where(wander, random_choice, ranked)
                outcome = (torch.rand(ranked.shape, generator=generator) < q.gather(2, chosen.unsqueeze(-1)).squeeze(-1)).float()
                goal = outcome - task["prior"].gather(1, chosen)
            guess = scores.gather(2, chosen.unsqueeze(-1)).squeeze(-1)
            total = total + ((guess - goal) ** 2).mean()
            baseline += float((goal ** 2).mean())
            count += 1
            index = chosen.view(batch, chunk, 1, 1).expand(-1, -1, 1, CODE_DIM)
            chosen_codes = codes.gather(2, index).squeeze(2)
            reads = features(chosen_codes, domain, numeric)
            writes = features(chosen_codes, domain, numeric, goal)
            state = model.write(state, writes, reads, goal)
    return total / count, baseline / count, regret / count


def validate(model, seeds=6, batch=16, length=240):
    model.eval()
    losses, baselines, regrets = [], [], []
    for seed in range(seeds):
        generator = torch.Generator().manual_seed(900000 + seed)
        task = sample_tasks(batch, length, generator, np.random.default_rng(900000 + seed))
        loss, baseline, regret = episode(model, task, length, .1, generator, grad=False)
        losses.append(float(loss))
        baselines.append(baseline)
        regrets.append(regret)
    model.train()
    return np.array(losses), np.array(baselines), np.array(regrets)


def train(kind, iterations, optimizer_name, batch=16, length=160, lr=None, seed=20261102, log_every=100, tag=None):
    torch.set_num_threads(4)
    model = HopeBlock() if kind == "hope" else MetaGRU()
    lr = lr if lr is not None else (1e-3 if optimizer_name == "adam" else 1e-5 if optimizer_name == "m3_decay" else 3e-4)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr) if optimizer_name == "adam" else M3(model.parameters(), lr=lr, decay=optimizer_name == "m3_decay")
    generator = torch.Generator().manual_seed(seed)
    numpy_rng = np.random.default_rng(seed)
    history, started, skipped = [], time.time(), 0
    for iteration in range(1, iterations + 1):
        task = sample_tasks(batch, length, generator, numpy_rng)
        explore = float(numpy_rng.uniform(.1, .4))
        loss, baseline, regret = episode(model, task, length, explore, generator)
        optimizer.zero_grad()
        loss.backward()
        norm = nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        if not math.isfinite(float(norm)):
            skipped += 1  # A nonfinite gradient teaches nothing; count it and move on.
            optimizer.zero_grad()
            if skipped > iterations / 10:
                raise RuntimeError(f"Training diverged: {skipped} nonfinite gradients by iteration {iteration}")
        else:
            optimizer.step()
        if iteration % log_every == 0 or iteration == iterations:
            v_loss, v_base, v_regret = validate(model)
            history.append({"iteration": iteration, "train_loss": float(loss), "val_loss": float(v_loss.mean()), "val_baseline": float(v_base.mean()), "val_gain": float((v_base - v_loss).mean()), "val_regret": float(v_regret.mean()), "seconds": round(time.time() - started), "skipped": skipped})
            print(kind, optimizer_name, history[-1], flush=True)
    name = tag or f"{kind}_{optimizer_name}"
    CACHE.mkdir(parents=True, exist_ok=True)
    config = {"dim": model.dim, "hidden": model.hidden, "cms_chunks": list(model.cms_chunks), "cms_rates": list(model.cms_rates), "chunk": model.chunk} if kind == "hope" else {"dim": model.dim}
    torch.save({"config": config, "weights": model.state_dict(), "kind": kind}, CACHE / f"{name}.pt")
    v_loss, v_base, v_regret = validate(model)
    diff = v_loss - v_base
    rng = np.random.default_rng(2026)
    means = diff[rng.integers(0, len(diff), (20000, len(diff)))].mean(axis=1)
    summary = {"kind": kind, "optimizer": optimizer_name, "iterations": iterations, "lr": lr, "batch": batch, "length": length, "val_loss": float(v_loss.mean()), "val_baseline": float(v_base.mean()),
               "loss_minus_baseline": float(diff.mean()), "low": float(np.percentile(means, 2.5)), "high": float(np.percentile(means, 97.5)), "val_regret": float(v_regret.mean()), "seconds": round(time.time() - started), "skipped_gradients": skipped, "history": history,
               "parameters": sum(p.numel() for p in model.parameters())}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"hope_train_{name}.json").write_text(json.dumps(summary, indent=1))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=("hope", "gru"))
    parser.add_argument("--iterations", type=int, default=2000)
    parser.add_argument("--optimizer", choices=("m3", "m3_decay", "adam"), default="adam")
    parser.add_argument("--lr", type=float)
    parser.add_argument("--tag")
    parser.add_argument("--log-every", type=int, default=100)
    arguments = parser.parse_args()
    result = train(arguments.kind, arguments.iterations, arguments.optimizer, lr=arguments.lr, tag=arguments.tag, log_every=arguments.log_every)
    print({k: v for k, v in result.items() if k != "history"}, flush=True)
