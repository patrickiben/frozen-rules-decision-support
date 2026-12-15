"""Train H-JEPA-style and comparators on simulated worlds, then score agreement with the simulator once.

Held-out worlds use seen items; held-out items never appear in training. All labels
come from the simulator, so these numbers mean agreement with it and nothing more.
"""
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from macgyver.solvers import hjepa as H, simulator as SIM
from proving_ground import ledger as G, metrics as M

OUT = Path(__file__).resolve().parent / "hjepa_results.json"
CACHE = H.CACHE
SEED = 20261102
DEMANDS = {"cold_exposure": ["insulate", "windproof", "reflect_heat"], "fluid_leak": ["wrap", "create_tension", "seal_low_pressure"], "broken_strap": ["fasten", "bind", "padding"]}
POOL = {"cold_exposure": ["cotton t-shirt", "wool blanket", "cardboard", "plastic sheeting", "plastic bag", "aluminum foil", "emergency blanket", "towel", "newspaper"],
        "fluid_leak": ["duct tape", "electrical tape", "self-fusing silicone tape", "zip tie", "hose clamp", "epoxy putty", "rtv silicone", "super glue", "cotton sock", "rag", "chewing gum", "rubber band", "wire"],
        "broken_strap": ["zip tie", "duct tape", "electrical tape", "shoelace", "paracord", "rope", "wire", "rubber band", "chewing gum", "cotton sock", "hose clamp"]}
HELD_OUT_ITEMS = {"self-fusing silicone tape", "paracord", "wool blanket", "emergency blanket", "rope", "electrical tape"}
EPOCHS = 60
BATCH = 256


def sample_world(rng, cls, pool):
    roles = {}
    for demand in DEMANDS[cls]:
        if rng.random() < 0.85 or not roles:
            roles[demand] = rng.choice(pool)
    if cls == "cold_exposure":
        facts = {"ambient_c": rng.uniform(-20, 20), "wind": rng.choice(["calm", "windy", None]), "wet": rng.choice(["dry", "wet"])}
    elif cls == "fluid_leak":
        facts = {"ambient_c": rng.uniform(-5, 45)}
    else:
        facts = {"load": rng.choice(["light", "heavy"])}
    engine = cls == "fluid_leak" and rng.random() < 0.7
    world = SIM.World(rng)
    states, ok, _ = SIM.run(cls, roles, facts, world, engine)
    S = [H.encode_state(cls, s, facts, engine, i) for i, s in enumerate(states)]
    A = H.plan_actions(roles)
    return {"S": S, "A": A, "M": H.macro(A), "y": float(ok), "cluster": json.dumps([cls, sorted(roles.items())]), "cls": cls}


def dataset(n, seed, allow, need=None):
    rng = random.Random(seed)
    rows = []
    while len(rows) < n:
        cls = rng.choice(H.CLASSES)
        pool = [i for i in POOL[cls] if allow(i)]
        row = sample_world(rng, cls, pool)
        if need is None or any(i in row["cluster"] for i in need):
            rows.append(row)
    return {"S": torch.tensor(np.array([r["S"] for r in rows], np.float32)), "A": torch.tensor(np.array([r["A"] for r in rows], np.float32)),
            "M": torch.tensor(np.array([r["M"] for r in rows], np.float32)), "y": torch.tensor(np.array([r["y"] for r in rows], np.float32)),
            "cluster": [r["cluster"] for r in rows], "cls": [r["cls"] for r in rows]}


class SIGReg(nn.Module):
    """Sketched isotropic Gaussian regularizer, after kevinghst/H-JEPA h_jepa/loss.py (MIT)."""

    def __init__(self, knots=17, projections=256):
        super().__init__()
        self.projections = projections
        t = torch.linspace(0, 3, knots)
        dt = 3 / (knots - 1)
        weights = torch.full((knots,), 2 * dt)
        weights[[0, -1]] = dt
        window = torch.exp(-t.square() / 2)
        self.register_buffer("t", t)
        self.register_buffer("phi", window)
        self.register_buffer("weights", weights * window)

    def forward(self, z):
        A = torch.randn(z.size(-1), self.projections)
        A = A / A.norm(p=2, dim=0)
        x = (z @ A).unsqueeze(-1) * self.t
        err = (x.cos().mean(0) - self.phi).square() + x.sin().mean(0).square()
        return ((err @ self.weights) * z.size(0)).mean()


def train_jepa(model, data, epochs=EPOCHS, lam=0.02):
    params = list(model.enc1.parameters()) + list(model.pred1.parameters()) + list(model.enc2.parameters()) + list(model.pred2.parameters())
    opt = torch.optim.AdamW(params, lr=1e-3, weight_decay=1e-4)
    reg = SIGReg()
    n = len(data["y"])
    total = 0.0
    for _ in range(epochs):
        order = torch.randperm(n)
        total = 0.0
        for start in range(0, n, BATCH):
            idx = order[start:start + BATCH]
            s, a, mac = data["S"][idx], data["A"][idx], data["M"][idx]
            z1 = model.enc1(s)
            pred1 = model.pred1(torch.cat([z1[:, :-1], a], -1))
            loss1 = (pred1 - z1[:, 1:]).square().mean()
            z2 = model.enc2(z1[:, ::H.SEGMENT])
            pred2 = model.pred2(torch.cat([z2[:, :-1], mac], -1))
            loss2 = (pred2 - z2[:, 1:]).square().mean()
            loss = loss1 + loss2 + lam * (reg(z1.flatten(0, 1)) + reg(z2.flatten(0, 1)))
            opt.zero_grad(); loss.backward(); opt.step()
            total += float(loss) * len(idx)
    return total / n


def train_probe(probe, make_latent, data, epochs=30):
    opt = torch.optim.AdamW(probe.parameters(), lr=2e-3)
    n = len(data["y"])
    with torch.no_grad():
        z = make_latent(data)
    for _ in range(epochs):
        order = torch.randperm(n)
        for start in range(0, n, BATCH):
            idx = order[start:start + BATCH]
            loss = nn.functional.binary_cross_entropy_with_logits(probe(z[idx])[:, 0], data["y"][idx])
            opt.zero_grad(); loss.backward(); opt.step()


def direct_features(data):
    return torch.cat([data["S"][:, 0], data["A"][:, :H.MAX_ROLES].flatten(1)], -1)


def train_direct(data, epochs=30):
    X = direct_features(data)
    net = nn.Sequential(nn.Linear(X.shape[1], 128), nn.GELU(), nn.Linear(128, 128), nn.GELU(), nn.Linear(128, 1))
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3)
    for _ in range(epochs):
        order = torch.randperm(len(X))
        for start in range(0, len(X), BATCH):
            idx = order[start:start + BATCH]
            loss = nn.functional.binary_cross_entropy_with_logits(net(X[idx])[:, 0], data["y"][idx])
            opt.zero_grad(); loss.backward(); opt.step()
    return net


def predictions(model, net, logistic, base, data, seed=7):
    s0, A, mac = data["S"][:, 0], data["A"], data["M"]
    gen = torch.Generator().manual_seed(seed)
    shuffle = torch.randperm(len(s0), generator=gen)
    with torch.no_grad():
        out = {"majority": np.full(len(s0), base),
               "h_jepa": torch.sigmoid(model.probe(model.rollout_high(s0, mac)))[:, 0].numpy(),
               "flat_jepa": torch.sigmoid(model.flat_probe(model.rollout_flat(s0, A)))[:, 0].numpy(),
               "direct_mlp": torch.sigmoid(net(direct_features(data)))[:, 0].numpy(),
               "teeth_shuffled_actions": torch.sigmoid(model.probe(model.rollout_high(s0, mac[shuffle])))[:, 0].numpy()}
    out["logistic"] = logistic.predict_proba(direct_features(data).numpy())[:, 1]
    return out


def score(preds, data):
    y = data["y"].numpy()
    table = {}
    for name, p in preds.items():
        correct = ((p >= .5) == y.astype(bool)).astype(float)
        mean, low, high = M.boot_ci(correct, data["cluster"])
        table[name] = {"accuracy": mean, "accuracy_ci": [low, high], "brier": M.brier(p, y), "ece": M.ece(p, y)}
    table["_n"] = len(y)
    table["_clusters"] = len(set(data["cluster"]))
    table["_base_rate"] = float(y.mean())
    return table


def compare(preds, data, a, b):
    y = data["y"].numpy()
    return M.paired_boot(-(preds[a] - y) ** 2, -(preds[b] - y) ** 2, data["cluster"])


def main(split):
    from sklearn.linear_model import LogisticRegression
    torch.manual_seed(SEED); random.seed(SEED); np.random.seed(SEED)
    torch.set_num_threads(6)
    start = time.time()
    train = dataset(30000, SEED, lambda i: i not in HELD_OUT_ITEMS)
    dev = dataset(3000, SEED + 1, lambda i: i not in HELD_OUT_ITEMS)
    print("data", round(time.time() - start, 1), "base", float(train["y"].mean()), flush=True)
    model = H.build_models()
    final = train_jepa(model, train)
    print("jepa", round(final, 4), round(time.time() - start, 1), flush=True)
    train_probe(model.probe, lambda d: model.rollout_high(d["S"][:, 0], d["M"]), train)
    train_probe(model.flat_probe, lambda d: model.rollout_flat(d["S"][:, 0], d["A"]), train)
    net = train_direct(train)
    logistic = LogisticRegression(C=1.0, max_iter=1000).fit(direct_features(train).numpy(), train["y"].numpy())
    base = float(train["y"].mean())
    untrained = H.build_models()
    train_probe(untrained.probe, lambda d: untrained.rollout_high(d["S"][:, 0], d["M"]), train)
    CACHE.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), CACHE / "model.pt")
    config = {"epochs": EPOCHS, "latent": H.LATENT, "train": 30000, "seed": SEED, "held_out_items": sorted(HELD_OUT_ITEMS)}
    if split == "dev":
        table = score(predictions(model, net, logistic, base, dev), dev)
        print({k: (round(v["brier"], 4), round(v["accuracy"], 3)) for k, v in table.items() if not k.startswith("_")}, table["_base_rate"], table["_clusters"])
        G.log_run("h_jepa", "simulator_agreement", "dev", config, {k: v for k, v in table.items() if not k.startswith("_")})
        return
    worlds = dataset(5000, SEED + 2, lambda i: i not in HELD_OUT_ITEMS)
    items = dataset(5000, SEED + 3, lambda i: True, need=HELD_OUT_ITEMS)
    report = {"note": "Agreement with the simulator on simulated worlds. Not a real-world measurement.", "config": config, "seconds": time.time() - start}
    for name, data in (("held_out_worlds", worlds), ("held_out_items", items)):
        preds = predictions(model, net, logistic, base, data)
        with torch.no_grad():
            preds["teeth_untrained_encoder"] = torch.sigmoid(untrained.probe(untrained.rollout_high(data["S"][:, 0], data["M"])))[:, 0].numpy()
        report[name] = {"table": score(preds, data), "compare": {f"h_jepa-{other}": compare(preds, data, "h_jepa", other) for other in ("flat_jepa", "logistic", "direct_mlp", "majority", "teeth_shuffled_actions", "teeth_untrained_encoder")}}
    pair = ["h_jepa-flat_jepa", "h_jepa-logistic"]
    for key, value in zip(pair, M.holm([report["held_out_items"]["compare"][k]["p"] for k in pair])):
        report["held_out_items"]["compare"][key]["p_holm"] = value
    OUT.write_text(json.dumps(report, indent=1, default=float))
    G.log_run("h_jepa", "simulator_agreement", "heldout", config, {"held_out_items_brier": report["held_out_items"]["table"]["h_jepa"]["brier"], "held_out_worlds_brier": report["held_out_worlds"]["table"]["h_jepa"]["brier"]})
    for name in ("held_out_worlds", "held_out_items"):
        block = report[name]
        print(name, block["table"]["_n"], block["table"]["_clusters"], round(block["table"]["_base_rate"], 3), {m: (round(v["brier"], 4), round(v["accuracy"], 3)) for m, v in block["table"].items() if not m.startswith("_")})
        print({k: f"{v['diff']:+.4f} ({v['low']:+.4f},{v['high']:+.4f})" for k, v in block["compare"].items()})


if __name__ == "__main__":
    main(sys.argv[1])
