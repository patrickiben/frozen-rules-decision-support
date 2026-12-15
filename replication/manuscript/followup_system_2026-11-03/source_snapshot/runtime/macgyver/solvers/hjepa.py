"""An H-JEPA-style world model over simulated states. Local Max tier only; needs PyTorch.

The hierarchy and SIGReg follow kevinghst/H-JEPA (MIT): stacked JEPA levels, each encoding
the level below, trained end to end. Their work is on visual control; this is my own compact
version on low-dimensional simulator states, so "style" is literal. It predicts what the
simulator would do, which is agreement with the simulator and nothing more.
"""
import os
from pathlib import Path

from macgyver.solvers import simulator as SIM, text as T

CACHE = Path.home() / ".cache" / "macgyver-bot" / "hjepa"
NAME = "H-JEPA-style world model"
ROLES = ["wrap", "create_tension", "seal_low_pressure", "insulate", "windproof", "reflect_heat", "fasten", "bind", "padding"]
CLASSES = ["cold_exposure", "fluid_leak", "broken_strap"]
STATE_DIM = 15
ACTION_DIM = len(ROLES) + 10
MAX_ROLES = 3
SEGMENT = 4
LATENT = 32


def _nominal(item, path, default=0.0):
    entry = SIM.physics()["items"].get(T.item_key(item), {})
    for part in path:
        entry = entry.get(part, {}) if isinstance(entry, dict) else {}
    return entry.get("value", default) if isinstance(entry, dict) and entry else default


def encode_action(role, item):
    row = [0.0] * ACTION_DIM
    if role is None:
        return row
    row[ROLES.index(role)] = 1.0
    key = T.item_key(item)
    limit = T.limits()[key]["max_service"]["value_c"] if key else 100.0
    thickness, k = _nominal(item, ("layer", "thickness_m")), _nominal(item, ("layer", "k"), 1.0)
    base = len(ROLES)
    row[base:base + 10] = [min(limit, 500) / 300.0, _nominal(item, ("strength_n_per_cm",)) / 50.0, min(_nominal(item, ("strength_total_n",)), 3000) / 1000.0,
                           thickness / max(k, 1e-6) * 5, _nominal(item, ("layer", "coverage")), _nominal(item, ("reflect",)), _nominal(item, ("windproof",)),
                           _nominal(item, ("seal_factor",), 1.0), _nominal(item, ("bond_n_per_cm",)) / 20.0, _nominal(item, ("knot_factor",), 1.0)]
    return row


def encode_state(problem_class, state, facts, engine_running, step):
    """Observable state. Failure can only show after the items are on, from step 3."""
    row = [0.0] * STATE_DIM
    row[CLASSES.index(problem_class)] = 1.0
    ambient = facts.get("ambient_c")
    row[3] = (ambient if ambient is not None else (5.0 if problem_class == "cold_exposure" else 25.0)) / 40.0
    row[4] = {"calm": 0.03, "windy": 0.6}.get(facts.get("wind"), 0.2) if problem_class == "cold_exposure" else 0.0
    row[5] = float(facts.get("wet") == "wet")
    row[6] = float(facts.get("load") == "heavy")
    row[7] = float(engine_running)
    row[8] = step / SIM.STEPS
    row[9] = 1.0 if step < MAX_ROLES else float(state["ok"])
    if step >= MAX_ROLES:
        if problem_class == "cold_exposure":
            row[10], row[11] = state["loss_w"] / 300.0, min(state["drop_c"], 6) / 3.0
        elif problem_class == "fluid_leak":
            row[10], row[11], row[12] = state["temp_c"] / 100.0, state["pressure_pa"] / 150e3, min(state["lost_share"], 1.0)
        else:
            row[10], row[11] = state["load_n"] / 200.0, min(state["capacity_n"], 1000) / 500.0
    return row


def plan_actions(roles):
    actions = [encode_action(role, item) for role, item in list(roles.items())[:MAX_ROLES]]
    return actions + [encode_action(None, None)] * (SIM.STEPS - len(actions))


def macro(actions):
    """Mean action per segment, over the twelve steps."""
    out = []
    for start in range(0, SIM.STEPS, SEGMENT):
        chunk = actions[start:start + SEGMENT]
        out.append([sum(col) / len(chunk) for col in zip(*chunk)])
    return out


def available():
    if not (CACHE / "model.pt").exists():
        return False
    try:
        import torch  # noqa: F401
    except ImportError:
        return False
    return True


def build_models():
    import torch
    from torch import nn

    def mlp(a, b, hidden=128):
        return nn.Sequential(nn.Linear(a, hidden), nn.LayerNorm(hidden), nn.GELU(), nn.Linear(hidden, hidden), nn.GELU(), nn.Linear(hidden, b))

    class Model(nn.Module):
        def __init__(self):
            super().__init__()
            self.enc1 = mlp(STATE_DIM, LATENT)
            self.pred1 = mlp(LATENT + ACTION_DIM, LATENT)
            self.enc2 = mlp(LATENT, LATENT)
            self.pred2 = mlp(LATENT + ACTION_DIM, LATENT)
            self.probe = mlp(LATENT, 1, 64)
            self.flat_probe = mlp(LATENT, 1, 64)

        def rollout_high(self, s0, macros):
            z = self.enc2(self.enc1(s0))
            for index in range(macros.shape[1]):
                z = self.pred2(torch.cat([z, macros[:, index]], -1))
            return z

        def rollout_flat(self, s0, actions):
            z = self.enc1(s0)
            for index in range(actions.shape[1]):
                z = self.pred1(torch.cat([z, actions[:, index]], -1))
            return z

    return Model()


class Head:
    def __init__(self):
        import torch
        self.torch = torch
        self.model = build_models()
        self.model.load_state_dict(torch.load(CACHE / "model.pt", map_location="cpu", weights_only=True))
        self.model.eval()

    def vote(self, problem_class, roles, facts):
        """P(the simulator says this holds), with the engine running for leaks. None outside the model."""
        if problem_class not in CLASSES or not roles:
            return None
        torch = self.torch
        engine = problem_class == "fluid_leak"
        first = SIM.run(problem_class, roles, facts, SIM.World(), engine)[0][0]
        s0 = torch.tensor([encode_state(problem_class, first, facts, engine, 0)], dtype=torch.float32)
        macros = torch.tensor([macro(plan_actions(roles))], dtype=torch.float32)
        with torch.no_grad():
            return float(torch.sigmoid(self.model.probe(self.model.rollout_high(s0, macros)))[0, 0])


def load():
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    return Head()
