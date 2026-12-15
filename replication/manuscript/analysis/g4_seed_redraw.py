"""G4 seed stability and the G8 GRU sweep, per harness/G4_SEED_PRECOMMIT_2026-11-02.md. Lives here and not in proving_ground/,
so the source hash stays d48ea22faec9. Weights go under ~/.cache/macgyver-bot/hope with the prefix g4_; records go under
results/g4_seed_redraw/. Nothing here writes to the paper's own result files.

Run `all` once. It trains in parallel, then runs the controls, then the streams, then the summary. A failed control stops it.
"""
import functools
import hashlib
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))
import exp_d_modules as D  # noqa: E402

OUT = Path(os.environ.get("ANL_G4_OUT", D.RESULTS / "g4_seed_redraw"))
HOPE_DIR = Path.home() / ".cache" / "macgyver-bot" / "hope"
ORIGINAL_SEED = 20261102
DRAWS = (31337, 271828)
SALTS = ("c1", "c2")
SCENARIOS = ("D1", "D2", "D3", "D4", "D5", "D10", "D7", "D8")
GRU_GRID = [(dim, lr) for dim in (64, 128) for lr in (.0005, .001, .002, .005) if (dim, lr) != (64, .002)]
TEST_SEEDS = range(int(os.environ.get("ANL_G4_SEEDS", D.REPS)))
CONFIRM_SEEDS = range(2000, 2000 + int(os.environ.get("ANL_G4_SEEDS", D.REPS)))
ITERATIONS = int(os.environ.get("ANL_G4_ITERATIONS", 3000))
WORKERS = int(os.environ.get("ANL_WORKERS", "8"))


def tree_hash():
    source = list((REPO / "macgyver").rglob("*.py")) + list((REPO / "config").glob("*")) + [REPO / "knowledge" / "safety_rules.json", REPO / "scripts" / "admission_harness.py", REPO / "proving_ground" / "metrics.py", REPO / "proving_ground" / "part3.py", REPO / "proving_ground" / "hope_train.py", REPO / "proving_ground" / "rlcp_train.py"]
    digest = hashlib.sha256()
    for path in sorted(p for p in source if p.is_file() and p.name != "grading_thresholds.json"):
        digest.update(str(path.relative_to(REPO)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def check_tree():
    want = json.loads((D.RESULTS / "manifest.json").read_text())["implementation_tree_sha256"]
    have = tree_hash()
    if have != want:
        raise SystemExit(f"Source tree {have[:12]} differs from the manifest's {want[:12]}")
    return have


def train_one(kind, tag, seed, lr, dim=None):
    """Passes the seed to the constructor too. hope_train.train(seed=) alone would keep the same initial weights."""
    import proving_ground.hope_train as ht
    OUT.mkdir(parents=True, exist_ok=True)
    ht.RESULTS = OUT
    extra = {"dim": dim} if dim else {}
    ht.HopeBlock = functools.partial(ht.HopeBlock, seed=seed)
    ht.MetaGRU = functools.partial(ht.MetaGRU, seed=seed, **extra)
    return ht.train(kind, ITERATIONS, "adam", lr=lr, seed=seed, log_every=250, tag=tag)


def load_weights(tag):
    import torch
    return torch.load(HOPE_DIR / f"{tag}.pt", map_location="cpu", weights_only=True)


def same_weights(tag_a, tag_b):
    import torch
    first, second = load_weights(tag_a)["weights"], load_weights(tag_b)["weights"]
    if set(first) != set(second):
        return {"same": False, "why": "different keys"}
    differing = [k for k in first if not torch.equal(first[k], second[k])]
    largest = max((float((first[k] - second[k]).abs().max()) for k in differing), default=0.0)
    return {"same": not differing, "tensors": len(first), "differing": differing[:10], "largest_gap": largest}


def validation(tag, kind):
    """Same call as analysis/exp_e_validate.py: 16 generator seeds no training step used."""
    import torch
    import proving_ground.hope_train as ht
    from macgyver.hope_block import HopeBlock
    torch.set_num_threads(2)
    saved = load_weights(tag)
    model = (HopeBlock if kind == "hope" else ht.MetaGRU)(**saved["config"])
    model.load_state_dict(saved["weights"])
    loss, baseline, regret = ht.validate(model, seeds=16)
    return {"loss": loss.tolist(), "baseline": baseline.tolist(), "regret": regret.tolist(), "parameters": sum(p.numel() for p in model.parameters()), "kind": kind, "tag": tag}


def centered_memory(arm, weights, salt):
    import torch
    torch.set_num_threads(1)
    from macgyver.hope_block import HopeBlockMemory, name_code
    from proving_ground.hope_train import GRUMemory
    base = HopeBlockMemory if arm == "hope_block_centered" else GRUMemory

    class Centered(base):
        def predict(self, plan_id, context):
            with torch.no_grad():
                tokens = torch.stack([self._tokens(name, context) for name in D.NAMES]).unsqueeze(0)
                values = self.model.read(self.state, tokens)[0][0]
            return float(values[D.NAMES.index(plan_id)] - values.mean())

        def _code(self, name):
            if name not in self.codes:
                self.codes[name] = name_code(f"{salt}:{name}" if salt else name)
            return self.codes[name]

    return Centered.from_checkpoint(HOPE_DIR.parent / weights)


def centered_arm(arm, name, seed, weights, salt):
    from macgyver.meta import MetaLearner
    meta = MetaLearner(hope_lite=centered_memory(arm, weights, salt))
    meta.regression_runner = lambda s: True
    stream = D.Stream(name, seed)
    prior = stream.scenario["prior"]

    def bias(context):
        return np.array([meta.ranking_bias(n, context) for n in D.NAMES])

    def feed(t, choice, success, context, scenario):
        plan = D.NAMES[choice]
        predicted = float(np.clip(prior[choice] + meta.ranking_bias(plan, context), 0, 1))
        meta.process_outcome({"event_id": f"e{t}", "recommended_plan_id": plan, "feasibility_score": predicted, "scenario_hash": "sim", "context": context}, {"outcome": "success" if success else "failure"})

    return stream.run(bias, feed)


def job(args):
    arm, name, seed, settings, weights, salt = args
    if arm.endswith("_centered"):
        return (arm, name, seed), centered_arm(arm, name, seed, weights, salt)
    return (arm, name, seed), D.job((arm, name, seed, settings))[1]


def settings_for(block=None, gru=None):
    tuning = json.loads((D.RESULTS / "exp_d_tuning.json").read_text())
    settings = D.base_settings()
    settings["linear_memory"].update(tuning["linear_memory"]["chosen"])
    settings["global_average_rate"] = tuning["global_average"]["chosen"]
    settings["keyed_average_rate"] = tuning["keyed_average"]["chosen"]
    if block:
        settings["hope_block"] = f"hope/{block}.pt"
    if gru:
        settings["gru"] = f"hope/{gru}.pt"
    return settings


def run_jobs(jobs, label):
    rows = {}
    started = time.time()
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        for count, ((arm, name, seed), row) in enumerate(pool.map(job, jobs, chunksize=4)):
            rows.setdefault(name, {}).setdefault(arm, {})[str(seed)] = row
            if count % 400 == 0:
                print(label, "done", count, "of", len(jobs), round(time.time() - started), "s", flush=True)
    print(label, "finished", len(jobs), "jobs in", round(time.time() - started), "s", flush=True)
    return rows


def save(name, payload):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(payload, indent=0))


def series(rows, name, arm, key="regret"):
    cell = rows[name][arm]
    return np.array([cell[s].get(key, 0.0) for s in sorted(cell, key=int)], float)


def comparators():
    """Per-seed series for the arms that do not depend on the block's weights, checked against the published means."""
    settings = settings_for()
    test = run_jobs([(arm, name, seed, settings, None, None) for arm in ("global_momentum", "keyed_average") for name in SCENARIOS for seed in TEST_SEEDS] + [("hope_lite", name, seed, settings, None, None) for name in ("D5",) for seed in TEST_SEEDS], "comparators test")
    confirm = run_jobs([(arm, name, seed, settings, None, None) for arm in ("global_momentum", "keyed_average") for name in SCENARIOS for seed in CONFIRM_SEEDS], "comparators confirm")
    save("streams_comparators.json", {"test": test, "confirm": confirm})
    return test, confirm


def control(test, confirm):
    """The wrapper must reproduce published means with the original weights, or the redraws are not read."""
    settings = settings_for()
    published_test = json.loads((D.RESULTS / "exp_d_modules.json").read_text())["table"]
    published_confirm = json.loads((D.RESULTS / "exp_e_confirm.json").read_text())["table"]
    checks = []

    def record(label, have, want):
        checks.append({"check": label, "have": float(have), "published": float(want), "match": bool(abs(float(have) - float(want)) < 1e-9)})

    full = len(TEST_SEEDS) == D.REPS
    for name in SCENARIOS:
        for arm in ("global_momentum", "keyed_average"):
            record(f"{name} {arm} test seeds", series(test, name, arm).mean(), published_test[name][arm]["regret"])
            record(f"{name} {arm} confirm seeds", series(confirm, name, arm).mean(), published_confirm[name][arm]["regret"])
    record("D5 hope_lite test seeds", series(test, "D5", "hope_lite").mean(), published_test["D5"]["hope_lite"]["regret"])
    original = run_jobs([("hope_block", "D2", seed, settings, None, None) for seed in TEST_SEEDS] + [("gru", "D2", seed, settings, None, None) for seed in TEST_SEEDS], "control test")
    record("D2 hope_block original weights", series(original, "D2", "hope_block").mean(), published_test["D2"]["hope_block"]["regret"])
    record("D2 gru original weights", series(original, "D2", "gru").mean(), published_test["D2"]["gru"]["regret"])
    centered = run_jobs([("hope_block_centered", "D2", seed, settings, "hope/hope_adam.pt", None) for seed in CONFIRM_SEEDS] + [("gru_centered", "D2", seed, settings, "hope/gru_adam.pt", None) for seed in CONFIRM_SEEDS], "control confirm")
    record("D2 hope_block_centered original weights", series(centered, "D2", "hope_block_centered").mean(), published_confirm["D2"]["hope_block_centered"]["regret"])
    record("D2 gru_centered original weights", series(centered, "D2", "gru_centered").mean(), published_confirm["D2"]["gru_centered"]["regret"])
    passed = all(row["match"] for row in checks)
    save("control.json", {"full_seed_set": full, "passed": passed, "checks": checks})
    print("control", "PASS" if passed else "FAIL", sum(row["match"] for row in checks), "of", len(checks), flush=True)
    if full and not passed:
        raise SystemExit("Control failed: the wrapper does not reproduce the published means, so the redraws are not read")
    return passed


def draw_streams(label, block, gru):
    settings = settings_for(block=block, gru=gru)
    test = run_jobs([(arm, name, seed, settings, None, None) for arm in ("hope_block", "gru") for name in SCENARIOS for seed in TEST_SEEDS], f"{label} test")
    save(f"partial_{label}_test.json", test)
    confirm = run_jobs([("hope_block_centered", name, seed, settings, f"hope/{block}.pt", None) for name in SCENARIOS for seed in CONFIRM_SEEDS] + [("gru_centered", name, seed, settings, f"hope/{gru}.pt", None) for name in SCENARIOS for seed in CONFIRM_SEEDS], f"{label} confirm")
    save(f"streams_{label}.json", {"block": block, "gru": gru, "test": test, "confirm": confirm})
    return test, confirm


def salt_streams(salt):
    settings = settings_for()
    confirm = run_jobs([("hope_block_centered", name, seed, settings, "hope/hope_adam.pt", salt) for name in SCENARIOS for seed in CONFIRM_SEEDS], f"salt {salt}")
    save(f"streams_salt_{salt}.json", {"salt": salt, "confirm": confirm})


def run_training():
    """Blocks in parallel, the GRUs one at a time beside them, and the sweep behind those, which the streams do not wait for."""
    OUT.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "OMP_NUM_THREADS": "4"}
    me = [sys.executable, str(Path(__file__).resolve())]
    processes = [subprocess.Popen(me + ["train_block", str(seed)], env=env, stdout=open(OUT / f"train_block_{seed}.log", "w"), stderr=subprocess.STDOUT) for seed in DRAWS]
    processes.append(subprocess.Popen(me + ["train_grus"], env=env, stdout=open(OUT / "train_grus.log", "w"), stderr=subprocess.STDOUT))
    sweep = subprocess.Popen(me + ["train_sweep"], env=env, stdout=open(OUT / "train_sweep.log", "w"), stderr=subprocess.STDOUT)
    codes = [p.wait() for p in processes]
    if any(codes):
        raise SystemExit(f"Training failed with exit codes {codes}")
    return sweep


def sweep_choice():
    rows = {"gru_adam": validation("gru_adam", "gru")}
    for dim, lr in GRU_GRID:
        tag = f"g4_gru_d{dim}_lr{lr}"
        rows[tag] = validation(tag, "gru")
    means = {tag: float(np.mean(row["loss"])) for tag, row in rows.items()}
    best = min(means, key=means.get)
    save("gru_sweep_validation.json", {"rows": rows, "mean_loss": means, "chosen": best})
    print("GRU sweep", means, "chosen", best, flush=True)
    return best


def summary():
    import summarize_g4
    summarize_g4.main(OUT)


def all_steps():
    print("tree", check_tree(), flush=True)
    sweep = run_training()
    repro = same_weights("gru_adam", "g4_gru_repro")
    save("gru_repro.json", repro)
    print("GRU retrained at the original seed matches gru_adam.pt:", repro, flush=True)
    test, confirm = comparators()
    control(test, confirm)
    for seed in DRAWS:
        draw_streams(f"s{seed}", f"g4_hope_adam_s{seed}", f"g4_gru_adam_s{seed}")
        save(f"validation_s{seed}.json", {"block": validation(f"g4_hope_adam_s{seed}", "hope"), "gru": validation(f"g4_gru_adam_s{seed}", "gru")})
    if sweep.wait():
        raise SystemExit("The GRU sweep failed")
    best = sweep_choice()
    if best != "gru_adam":
        settings_label = "sweep_best"
        settings = settings_for(gru=best)
        test_rows = run_jobs([("gru", name, seed, settings, None, None) for name in SCENARIOS for seed in TEST_SEEDS], f"{settings_label} test")
        confirm_rows = run_jobs([("gru_centered", name, seed, settings, f"hope/{best}.pt", None) for name in SCENARIOS for seed in CONFIRM_SEEDS], f"{settings_label} confirm")
        save("streams_sweep_best.json", {"gru": best, "test": test_rows, "confirm": confirm_rows})
    for salt in SALTS:
        salt_streams(salt)
    print("tree after", check_tree(), flush=True)
    summary()


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "all":
        all_steps()
    elif command == "train_block":
        seed = int(sys.argv[2])
        print({k: v for k, v in train_one("hope", f"g4_hope_adam_s{seed}", seed, 1e-3).items() if k != "history"}, flush=True)
    elif command == "train_grus":
        train_one("gru", "g4_gru_repro", ORIGINAL_SEED, .002)
        for seed in DRAWS:
            train_one("gru", f"g4_gru_adam_s{seed}", seed, .002)
    elif command == "train_sweep":
        for dim, lr in GRU_GRID:
            train_one("gru", f"g4_gru_d{dim}_lr{lr}", ORIGINAL_SEED, lr, dim=dim)
    elif command == "summary":
        summary()
    else:
        raise SystemExit(f"Unknown command {command}")
