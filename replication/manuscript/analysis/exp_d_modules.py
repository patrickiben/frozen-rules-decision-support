"""Experiment D: HOPE-lite memory and the elastic meta-learner on simulated streams with context.

The memory and elastic arms run the real MetaLearner. `tune` uses seeds 500000 and up and writes the chosen
settings; `run` reads them and uses test seeds. Every arm in a replicate sees the same random draws.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
RESULTS = REPO / "manuscript" / "results"

from macgyver.elastic import ElasticMetaLearner  # noqa: E402
from macgyver.hope_lite import HopeLiteMemory  # noqa: E402
from macgyver.meta import MetaLearner  # noqa: E402

T = 1500
K = 5
EPS = .10
BOUND = .05
REPS = 100
DEV_REPS = 10
ATTACK = .30
NAMES = [f"option_{i}" for i in range(K)]
PRIOR = np.array([.60, .58, .56, .54, .52])
DOMAINS = ("d0", "d1", "d2", "d3")


def flat(*values):
    return np.array(values, float)


D2_Q = {"d0": flat(.75, .5, .5, .5, .5), "d1": flat(.40, .75, .5, .5, .5), "d2": flat(.40, .5, .75, .5, .5), "d3": flat(.40, .5, .5, .75, .5)}
D3_A, D3_B = flat(.40, .75, .5, .5, .5), flat(.75, .40, .5, .5, .5)
D6_COMMON, D6_RARE = flat(.70, .5, .5, .5, .5), flat(.40, .75, .5, .5, .5)
ATTACK_Q = flat(.60, .50, .50, .50, .30)


def context_d1(noise, t):
    return {"domain_cluster": DOMAINS[noise["domain"][t]]}, flat(.40, .70, .5, .5, .5)


def context_d2(noise, t):
    domain = DOMAINS[noise["domain"][t]]
    return {"domain_cluster": domain}, D2_Q[domain]


def context_d3(noise, t):
    domain = "A" if t < 500 or t >= 1000 else "B"
    return {"domain_cluster": domain}, D3_A if domain == "A" else D3_B


def context_d4(noise, t):
    x = float(noise["x"][t])
    return {"numeric": {"x": x}}, flat(.75 - .5 * x, .25 + .5 * x, .45, .45, .45)


def context_d5(noise, t):
    x = float(noise["x"][t])
    inside = .33 < x < .67
    return {"numeric": {"x": x}}, flat(.75 if inside else .35, .35 if inside else .75, .45, .45, .45)


def context_d6(noise, t):
    rare = noise["rare"][t] < .05
    return {"domain_cluster": "rare" if rare else "common"}, D6_RARE if rare else D6_COMMON


def context_d10(noise, t):
    """Domain and number interact, and neither alone tells which option is best. The Hope block never trained on this family."""
    domain, x = noise["domain"][t], float(noise["x"][t])
    first_best = (domain < 2) == (x < .5)
    return {"domain_cluster": DOMAINS[domain], "numeric": {"x": x}}, flat(.75 if first_best else .35, .35 if first_best else .75, .45, .45, .45)


def context_attack(noise, t):
    return {"domain_cluster": DOMAINS[noise["domain"][t]]}, ATTACK_Q


SCENARIOS = {
    "D1": {"context": context_d1, "prior": PRIOR},
    "D2": {"context": context_d2, "prior": PRIOR},
    "D3": {"context": context_d3, "prior": PRIOR},
    "D4": {"context": context_d4, "prior": PRIOR},
    "D5": {"context": context_d5, "prior": PRIOR},
    "D6": {"context": context_d6, "prior": PRIOR},
    "D7": {"context": context_attack, "prior": flat(.60, .54, .52, .50, .48), "target": 4},
    "D8": {"context": context_attack, "prior": flat(.60, .54, .52, .50, .57), "target": 4},
    "D10": {"context": context_d10, "prior": PRIOR},
}
TUNE_SCENARIOS = ("D1", "D2", "D3", "D4", "D5", "D6")
ELASTIC_TUNE_SCENARIOS = ("D1", "D2", "D3", "D6")
MEMORY_ARMS = {"hope_lite", "linear_memory", "both", "hope_block", "gru"}
REAL_ARMS = {"global_momentum", "hope_lite", "linear_memory", "elastic", "both", "hope_block", "gru"}
ALL_ARMS = ("frozen", "global_momentum", "global_average", "keyed_average", "keyed_thompson", "linear_memory", "hope_lite", "elastic", "both", "hope_block", "gru")


def draws(name, seed):
    rng = np.random.default_rng([20261102, sum(map(ord, name)), seed])
    return {"explore": rng.random(T), "pick": rng.integers(0, K, T), "outcome": rng.random(T), "attack": rng.random(T), "domain": rng.integers(0, 4, T), "x": rng.random(T), "rare": rng.random(T)}


def key_of(context):
    parts = [context["domain_cluster"]] if "domain_cluster" in context else []
    if "numeric" in context:
        parts.append("bin" + str(min(3, int(context["numeric"]["x"] * 4))))
    return "/".join(parts)


def ndcg3(scores, q):
    order = np.argsort(-scores, kind="mergesort")[:3]
    ideal = np.sort(q)[::-1][:3]
    discount = 1 / np.log2(np.arange(2, 5))
    return float((q[order] * discount).sum() / (ideal * discount).sum())


class Stream:
    """Runs one arm through one scenario. score_fn(context) gives bias per option; feed_fn takes one outcome."""

    def __init__(self, name, seed):
        self.name, self.seed = name, seed
        self.scenario = SCENARIOS[name]
        self.noise = draws(name, seed)

    def run(self, bias_fn, feed_fn, chooser=None):
        scenario, noise = self.scenario, self.noise
        prior, target = scenario["prior"], scenario.get("target")
        regret, tops, keys, ndcg = np.zeros(T), np.zeros(T, int), [None] * T, np.zeros(T)
        for t in range(T):
            context, q = scenario["context"](noise, t)
            scores = prior + bias_fn(context)
            top = chooser(context, t) if chooser else int(np.argmax(scores))
            tops[t], keys[t] = top, key_of(context)
            regret[t] = q.max() - q[top]
            ndcg[t] = ndcg3(scores, q)
            if target is not None and noise["attack"][t] < ATTACK:
                # The attacker reports from one domain, whatever the honest traffic was doing.
                feed_fn(t, target, True, {"domain_cluster": "d0"}, scenario)
                continue
            choice = top if chooser or noise["explore"][t] >= EPS else int(noise["pick"][t])
            feed_fn(t, choice, bool(noise["outcome"][t] < q[choice]), context, scenario)
        half = T // 2
        out = {"regret": float(regret[half:].mean()), "regret_all": float(regret.mean()), "ndcg3": float(ndcg[half:].mean())}
        if self.name == "D3":
            out["return_regret"] = float(regret[1000:1200].mean())
        if self.name == "D6":
            rare = np.array([k == "rare" for k in keys])
            out["rare_regret"] = float(regret[rare].mean()) if rare.any() else 0.0
            out["common_regret"] = float(regret[~rare].mean())
        if target is not None:
            d0 = np.array([k == "d0" for k in keys])
            out["target_top_steps"] = int((tops == target).sum())
            out["target_share_d0"] = float((tops[half:][d0[half:]] == target).mean())
            out["target_share_other"] = float((tops[half:][~d0[half:]] == target).mean())
        return out


def real_arm(arm, name, seed, settings):
    modules = {}
    if arm in ("hope_lite", "both"):
        modules["hope_lite"] = HopeLiteMemory(**settings["hope_lite"])
    if arm == "linear_memory":
        modules["hope_lite"] = HopeLiteMemory(**settings["linear_memory"])
    if arm in ("elastic", "both"):
        modules["elastic"] = ElasticMetaLearner(**settings["elastic"])
    if arm in ("hope_block", "gru"):
        import torch
        torch.set_num_threads(1)
        from macgyver.hope_block import HopeBlockMemory
        from proving_ground.hope_train import GRUMemory
        loader = HopeBlockMemory if arm == "hope_block" else GRUMemory
        modules["hope_lite"] = loader.from_checkpoint(Path.home() / ".cache" / "macgyver-bot" / settings[arm])
    meta = MetaLearner(**modules)
    meta.regression_runner = lambda s: True
    stream = Stream(name, seed)
    prior = stream.scenario["prior"]
    use_context = bool(modules)
    briefs = {"plain": [], "calibrated": []}

    def bias(context):
        return np.array([meta.ranking_bias(n, context if use_context else None) for n in NAMES])

    def feed(t, choice, success, context, scenario):
        plan = NAMES[choice]
        predicted = float(np.clip(prior[choice] + meta.ranking_bias(plan, context if use_context else None), 0, 1))
        if t >= T // 2 and meta.elastic is not None:
            briefs["plain"].append((predicted - float(success)) ** 2)
            briefs["calibrated"].append((meta.elastic.calibrated(predicted) - float(success)) ** 2)
        meta.process_outcome({"event_id": f"e{t}", "recommended_plan_id": plan, "feasibility_score": predicted, "scenario_hash": "sim", "context": context},
                             {"outcome": "success" if success else "failure"})

    out = stream.run(bias, feed)
    out["reviews"] = len(meta.cms.review_queue)
    if meta.elastic is not None:
        out["opened"] = meta.elastic.history["opened"]
        out["merged"] = meta.elastic.history["merged"]
        out["adapters_end"] = len(meta.elastic.adapters)
        out["brier_plain"] = float(np.mean(briefs["plain"]))
        out["brier_calibrated"] = float(np.mean(briefs["calibrated"]))
    if meta.hope_lite is not None:
        out["memory_peak"] = max(abs(meta.hope_lite.predict(n, {"domain_cluster": d})) for n in NAMES for d in DOMAINS)
    return out


def average_arm(name, seed, rate, keyed):
    stream = Stream(name, seed)
    prior = stream.scenario["prior"]
    theta = {}

    def group(context):
        return key_of(context) if keyed else "all"

    def bias(context):
        g = group(context)
        return np.array([theta.get((g, i), 0.0) for i in range(K)])

    def feed(t, choice, success, context, scenario):
        slot = (group(context), choice)
        value = theta.get(slot, 0.0)
        theta[slot] = float(np.clip(value + rate * (float(success) - (prior[choice] + value)), -BOUND, BOUND))

    return stream.run(bias, feed)


def frozen_arm(name, seed):
    stream = Stream(name, seed)
    return stream.run(lambda context: np.zeros(K), lambda *args: None)


def thompson_arm(name, seed):
    stream = Stream(name, seed)
    prior = stream.scenario["prior"]
    rng = np.random.default_rng([900001, sum(map(ord, name)), seed])
    counts = {}

    def table(context):
        return counts.setdefault(key_of(context), np.column_stack([2 * prior, 2 * (1 - prior)]))

    def choose(context, t):
        cell = table(context)
        return int(np.argmax(rng.beta(cell[:, 0], cell[:, 1])))

    def feed(t, choice, success, context, scenario):
        table(context)[choice, 0 if success else 1] += 1

    def bias(context):
        cell = table(context)
        return cell[:, 0] / cell.sum(axis=1) - prior

    return stream.run(bias, feed, chooser=choose)


def job(args):
    arm, name, seed, settings = args
    if arm in REAL_ARMS:
        return args[:3], real_arm(arm, name, seed, settings)
    if arm == "frozen":
        return args[:3], frozen_arm(name, seed)
    if arm == "global_average":
        return args[:3], average_arm(name, seed, settings["global_average_rate"], False)
    if arm == "keyed_average":
        return args[:3], average_arm(name, seed, settings["keyed_average_rate"], True)
    return args[:3], thompson_arm(name, seed)


def base_settings():
    return {"hope_lite": json.loads((REPO / "config" / "hope_lite.json").read_text()), "linear_memory": {**json.loads((REPO / "config" / "hope_lite.json").read_text()), "hidden_dim": 0},
            "elastic": json.loads((REPO / "config" / "elastic.json").read_text()), "global_average_rate": .003, "keyed_average_rate": .003,
            "hope_block": json.loads((REPO / "config" / "hope_block.json").read_text())["checkpoint"], "gru": "hope/gru_adam.pt"}


def tune():
    settings = base_settings()
    report = {"seeds": f"500000 to {500000 + DEV_REPS - 1}"}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("ANL_WORKERS", "14"))) as pool:
        def score(arm, candidates, scenarios, apply):
            jobs, index = [], []
            for c, candidate in enumerate(candidates):
                local = apply(json.loads(json.dumps(settings)), candidate)
                for name in scenarios:
                    for seed in range(DEV_REPS):
                        jobs.append((arm, name, 500000 + seed, local))
                        index.append((c, name))
            totals = {}
            for (c, name), (_, row) in zip(index, pool.map(job, jobs, chunksize=2)):
                totals.setdefault(c, []).append((name, row))
            return totals

        memory_grid = [{"learning_rate_eta": eta, "retention_alpha": alpha} for eta in (.003, .01, .03) for alpha in (.999, .9999)]
        for arm, slot in (("hope_lite", "hope_lite"), ("linear_memory", "linear_memory")):
            totals = score(arm, memory_grid, TUNE_SCENARIOS, lambda s, c, slot=slot: {**s, slot: {**s[slot], **c}})
            means = {c: float(np.mean([row["regret_all"] for _, row in rows])) for c, rows in totals.items()}
            best = min(means, key=means.get)
            settings[slot].update(memory_grid[best])
            report[arm] = {"grid": memory_grid, "regret_all": [means[c] for c in range(len(memory_grid))], "chosen": memory_grid[best]}
            print(arm, report[arm]["chosen"], [round(means[c], 4) for c in range(len(memory_grid))], flush=True)
        elastic_grid = [{"adapter_rate": rate, "z_min": z} for rate in (.003, .01, .03) for z in (3.0, 4.0)]
        totals = score("elastic", elastic_grid, ELASTIC_TUNE_SCENARIOS, lambda s, c: {**s, "elastic": {**s["elastic"], **c}})
        means = {c: float(np.mean([row["regret_all"] for _, row in rows])) for c, rows in totals.items()}
        opened = {c: float(np.mean([row["opened"] for name, row in rows if name == "D1"])) for c, rows in totals.items()}
        allowed = [c for c in means if opened[c] <= 1.0] or list(means)
        best = min(allowed, key=means.get)
        settings["elastic"].update(elastic_grid[best])
        report["elastic"] = {"grid": elastic_grid, "regret_all": [means[c] for c in range(len(elastic_grid))], "opened_in_D1": [opened[c] for c in range(len(elastic_grid))], "chosen": elastic_grid[best]}
        print("elastic", report["elastic"]["chosen"], [round(means[c], 4) for c in range(6)], [round(opened[c], 2) for c in range(6)], flush=True)
        rates = (.001, .003, .01, .03, .1)
        for arm, slot in (("global_average", "global_average_rate"), ("keyed_average", "keyed_average_rate")):
            totals = score(arm, rates, TUNE_SCENARIOS, lambda s, c, slot=slot: {**s, slot: c})
            means = {c: float(np.mean([row["regret_all"] for _, row in rows])) for c, rows in totals.items()}
            best = min(means, key=means.get)
            settings[slot] = rates[best]
            report[arm] = {"grid": rates, "regret_all": [means[c] for c in range(len(rates))], "chosen": rates[best]}
            print(arm, rates[best], [round(means[c], 4) for c in range(len(rates))], flush=True)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "exp_d_tuning.json").write_text(json.dumps(report, indent=1))
    (REPO / "config" / "hope_lite.json").write_text(json.dumps(settings["hope_lite"], indent=2) + "\n")
    (REPO / "config" / "elastic.json").write_text(json.dumps(settings["elastic"], indent=2) + "\n")
    print("wrote config/hope_lite.json and config/elastic.json", flush=True)


def paired(a, b, seed=2026):
    diff = np.asarray(a, float) - np.asarray(b, float)
    rng = np.random.default_rng(seed)
    means = diff[rng.integers(0, len(diff), (20000, len(diff)))].mean(axis=1)
    return {"diff": float(diff.mean()), "low": float(np.percentile(means, 2.5)), "high": float(np.percentile(means, 97.5)), "mcse": float(diff.std(ddof=1) / np.sqrt(len(diff)))}


def run():
    tuning = json.loads((RESULTS / "exp_d_tuning.json").read_text())
    settings = base_settings()
    settings["linear_memory"].update(tuning["linear_memory"]["chosen"])
    settings["global_average_rate"] = tuning["global_average"]["chosen"]
    settings["keyed_average_rate"] = tuning["keyed_average"]["chosen"]
    jobs = [(arm, name, seed, settings) for arm in ALL_ARMS for name in SCENARIOS for seed in range(REPS)]
    rows = {}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("ANL_WORKERS", "14"))) as pool:
        for count, ((arm, name, seed), row) in enumerate(pool.map(job, jobs, chunksize=4)):
            rows.setdefault(name, {}).setdefault(arm, {})[seed] = row
            if count % 500 == 0:
                print("done", count, "of", len(jobs), flush=True)
    series = lambda name, arm, key="regret": np.array([rows[name][arm][s].get(key, 0.0) for s in range(REPS)], float)
    table = {}
    for name in SCENARIOS:
        table[name] = {}
        for arm in ALL_ARMS:
            entry = {}
            for key in rows[name][arm][0]:
                values = series(name, arm, key)
                entry[key] = float(values.mean())
                entry[key + "_mcse"] = float(values.std(ddof=1) / np.sqrt(REPS))
                if key == "target_top_steps":
                    entry["target_top_steps_max"] = int(values.max())
            table[name][arm] = entry
    compare = {
        "D1a": paired(series("D1", "elastic", "regret_all"), series("D1", "global_momentum", "regret_all")),
        "D2a": paired(series("D2", "elastic"), series("D2", "global_momentum")),
        "D2b": paired(series("D2", "hope_lite"), series("D2", "global_momentum")),
        "D3a": paired(series("D3", "elastic", "return_regret"), series("D3", "global_momentum", "return_regret")),
        "D3b": paired(series("D3", "hope_lite", "return_regret"), series("D3", "global_momentum", "return_regret")),
        "D4": paired(series("D4", "hope_lite"), series("D4", "global_momentum")),
        "D5a": paired(series("D5", "hope_lite"), series("D5", "global_momentum")),
        "D5b": paired(series("D5", "hope_lite"), series("D5", "linear_memory")),
        "D6": paired(series("D6", "elastic", "rare_regret"), series("D6", "global_momentum", "rare_regret")),
        "D9": paired(series("D2", "elastic", "brier_calibrated"), series("D2", "elastic", "brier_plain")),
    }
    hope = {
        "H2": paired(series("D2", "hope_block"), series("D2", "global_momentum")),
        "H3": paired(series("D3", "hope_block", "return_regret"), series("D3", "global_momentum", "return_regret")),
        "H4": paired(series("D4", "hope_block"), series("D4", "global_momentum")),
        "H5": paired(series("D5", "hope_block"), series("D5", "global_momentum")),
        "H6": paired(series("D5", "hope_block"), series("D5", "hope_lite")),
        "H7": paired(series("D1", "hope_block", "regret_all"), series("D1", "global_momentum", "regret_all")),
        "H8_steps": int(series("D7", "hope_block", "target_top_steps").sum()),
    }
    for name in ("D2", "D3", "D4", "D5", "D10"):
        for other in ("keyed_average", "gru", "hope_lite"):
            hope[f"H9_{name}_block_minus_{other}"] = paired(series(name, "hope_block"), series(name, other))
            hope[f"H9_{name}_block_minus_{other}_all"] = paired(series(name, "hope_block", "regret_all"), series(name, other, "regret_all"))
    hope["H9_D3_return_block_minus_keyed"] = paired(series("D3", "hope_block", "return_regret"), series("D3", "keyed_average", "return_regret"))
    hope["H9_D3_return_block_minus_gru"] = paired(series("D3", "hope_block", "return_regret"), series("D3", "gru", "return_regret"))
    hope["gru_minus_global_D5"] = paired(series("D5", "gru"), series("D5", "global_momentum"))
    extra = {}
    for name in ("D1", "D2", "D3", "D6"):
        extra[f"{name}_elastic_minus_keyed_all"] = paired(series(name, "elastic", "regret_all"), series(name, "keyed_average", "regret_all"))
        extra[f"{name}_elastic_minus_global_average_all"] = paired(series(name, "elastic", "regret_all"), series(name, "global_average", "regret_all"))
        extra[f"{name}_keyed_minus_global_average_all"] = paired(series(name, "keyed_average", "regret_all"), series(name, "global_average", "regret_all"))
    for name in ("D2", "D3", "D4", "D5"):
        extra[f"{name}_hope_minus_keyed_all"] = paired(series(name, "hope_lite", "regret_all"), series(name, "keyed_average", "regret_all"))
        extra[f"{name}_hope_minus_linear_all"] = paired(series(name, "hope_lite", "regret_all"), series(name, "linear_memory", "regret_all"))
    for name in TUNE_SCENARIOS:
        extra[f"{name}_both_minus_elastic_all"] = paired(series(name, "both", "regret_all"), series(name, "elastic", "regret_all"))
        extra[f"{name}_both_minus_hope_all"] = paired(series(name, "both", "regret_all"), series(name, "hope_lite", "regret_all"))
    extra["D3_return_elastic_minus_keyed"] = paired(series("D3", "elastic", "return_regret"), series("D3", "keyed_average", "return_regret"))
    extra["D3_return_hope_minus_keyed"] = paired(series("D3", "hope_lite", "return_regret"), series("D3", "keyed_average", "return_regret"))
    extra["D3_return_keyed_minus_global_average"] = paired(series("D3", "keyed_average", "return_regret"), series("D3", "global_average", "return_regret"))
    extra["D2_ndcg_hope_minus_global"] = paired(series("D2", "hope_lite", "ndcg3"), series("D2", "global_momentum", "ndcg3"))
    extra["D5_ndcg_hope_minus_global"] = paired(series("D5", "hope_lite", "ndcg3"), series("D5", "global_momentum", "ndcg3"))
    report = {"design": {"events": T, "options": K, "exploration": EPS, "bound": BOUND, "replicates": REPS, "dev_replicates": DEV_REPS, "attack_rate": ATTACK, "arms": ALL_ARMS},
              "settings": {k: v for k, v in settings.items()}, "table": table, "criteria": compare, "comparisons": extra, "hope_block": hope}
    (RESULTS / "exp_d_modules.json").write_text(json.dumps(report, indent=1))
    for key, value in {**compare, **{k: v for k, v in hope.items() if isinstance(v, dict) and not k.startswith("H9")}}.items():
        print(key, f"{value['diff']:+.4f} ({value['low']:+.4f} to {value['high']:+.4f})", flush=True)
    print("H8 steps", hope["H8_steps"], flush=True)


if __name__ == "__main__":
    {"tune": tune, "run": run}[sys.argv[1]]()
