"""Read the G4 redraw records and write the table the gate asks for: each headline cell by draw, its between-draw spread beside
its within-draw MCSE, and whether a pre-declared verdict flips. Rules are in harness/G4_SEED_PRECOMMIT_2026-11-02.md."""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
import exp_d_modules as D  # noqa: E402


def series(rows, name, arm, key="regret"):
    cell = rows[name][arm]
    return np.array([cell[s].get(key, 0.0) for s in sorted(cell, key=int)], float)


def below(cell):
    return cell["high"] < 0


def limit(cell):
    return cell["high"] <= .01


def three_way(cell):
    return "win" if cell["high"] < 0 else "loss" if cell["low"] > 0 else "tie"


def pass_fail(rule):
    return lambda cell: "pass" if rule(cell) else "fail"


TEST_CELLS = {
    "H2 block minus current, D2": ("D2", "hope_block", "global_momentum", "regret", pass_fail(below), "H2"),
    "H3 block minus current, D3 return": ("D3", "hope_block", "global_momentum", "return_regret", pass_fail(below), "H3"),
    "H4 block minus current, D4": ("D4", "hope_block", "global_momentum", "regret", pass_fail(below), "H4"),
    "H5 block minus current, D5": ("D5", "hope_block", "global_momentum", "regret", pass_fail(below), "H5"),
    "H6 block minus small memory, D5": ("D5", "hope_block", "hope_lite", "regret", pass_fail(below), "H6"),
    "H7 block minus current, D1 all": ("D1", "hope_block", "global_momentum", "regret_all", pass_fail(limit), "H7"),
    "H9 block minus GRU, D2": ("D2", "hope_block", "gru", "regret", three_way, "H9_D2_block_minus_gru"),
    "H9 block minus GRU, D3 return": ("D3", "hope_block", "gru", "return_regret", three_way, "H9_D3_return_block_minus_gru"),
    "H9 block minus GRU, D4": ("D4", "hope_block", "gru", "regret", three_way, "H9_D4_block_minus_gru"),
    "H9 block minus GRU, D5": ("D5", "hope_block", "gru", "regret", three_way, "H9_D5_block_minus_gru"),
    "H9 block minus GRU, D10": ("D10", "hope_block", "gru", "regret", three_way, "H9_D10_block_minus_gru"),
    "H9 block minus keyed, D2": ("D2", "hope_block", "keyed_average", "regret", three_way, "H9_D2_block_minus_keyed_average"),
    "H9 block minus keyed, D3 return": ("D3", "hope_block", "keyed_average", "return_regret", three_way, "H9_D3_return_block_minus_keyed"),
    "H9 block minus keyed, D4": ("D4", "hope_block", "keyed_average", "regret", three_way, "H9_D4_block_minus_keyed_average"),
    "H9 block minus keyed, D5": ("D5", "hope_block", "keyed_average", "regret", three_way, "H9_D5_block_minus_keyed_average"),
    "H9 block minus keyed, D10": ("D10", "hope_block", "keyed_average", "regret", three_way, "H9_D10_block_minus_keyed_average"),
}
CONFIRM_CELLS = {
    "H12a centered minus current, D1 all": ("D1", "hope_block_centered", "global_momentum", "regret_all", pass_fail(limit), "D1_all_centered_minus_global"),
    "H12b centered minus current, D2": ("D2", "hope_block_centered", "global_momentum", "regret", pass_fail(below), "D2_centered_minus_global"),
    "H12c centered minus current, D3 return": ("D3", "hope_block_centered", "global_momentum", "return_regret", pass_fail(below), "D3_return_centered_minus_global"),
    "H12d centered minus current, D4": ("D4", "hope_block_centered", "global_momentum", "regret", pass_fail(below), "D4_centered_minus_global"),
    "H12e centered minus current, D5": ("D5", "hope_block_centered", "global_momentum", "regret", pass_fail(below), "D5_centered_minus_global"),
    "H12g centered minus keyed, D1 all": ("D1", "hope_block_centered", "keyed_average", "regret_all", three_way, "D1_all_centered_minus_keyed"),
    "H12g centered minus keyed, D2": ("D2", "hope_block_centered", "keyed_average", "regret", three_way, "D2_centered_minus_keyed"),
    "H12g centered minus keyed, D3 return": ("D3", "hope_block_centered", "keyed_average", "return_regret", three_way, "D3_return_centered_minus_keyed"),
    "H12g centered minus keyed, D4": ("D4", "hope_block_centered", "keyed_average", "regret", three_way, "D4_centered_minus_keyed"),
    "H12g centered minus keyed, D5": ("D5", "hope_block_centered", "keyed_average", "regret", three_way, "D5_centered_minus_keyed"),
    "H12g centered minus keyed, D10": ("D10", "hope_block_centered", "keyed_average", "regret", three_way, "D10_centered_minus_keyed"),
    "H12h centered block minus centered GRU, D2": ("D2", "hope_block_centered", "gru_centered", "regret", three_way, "D2_centered_minus_gru_centered"),
    "H12h centered block minus centered GRU, D3 return": ("D3", "hope_block_centered", "gru_centered", "return_regret", three_way, "D3_return_centered_minus_gru_centered"),
    "H12h centered block minus centered GRU, D4": ("D4", "hope_block_centered", "gru_centered", "regret", three_way, "D4_centered_minus_gru_centered"),
    "H12h centered block minus centered GRU, D5": ("D5", "hope_block_centered", "gru_centered", "regret", three_way, "D5_centered_minus_gru_centered"),
    "H12h centered block minus centered GRU, D10": ("D10", "hope_block_centered", "gru_centered", "regret", three_way, "D10_centered_minus_gru_centered"),
}


def cells_from(rows, comparators, cells, block_arm, gru_arm):
    """rows hold the draw's learned arms; comparators hold the arms that do not depend on the weights."""
    out = {}
    merged = {name: {**comparators.get(name, {}), **rows.get(name, {})} for name in set(comparators) | set(rows)}
    for label, (name, arm, other, key, verdict, _) in cells.items():
        cell = D.paired(series(merged, name, arm, key), series(merged, name, other, key))
        cell["verdict"] = verdict(cell)
        out[label] = cell
    return out


def published(cells, source):
    out = {}
    for label, (_, _, _, _, verdict, key) in cells.items():
        cell = dict(source[key])
        cell["verdict"] = verdict(cell)
        out[label] = cell
    return out


def main(out_dir):
    out_dir = Path(out_dir)
    modules = json.loads((D.RESULTS / "exp_d_modules.json").read_text())
    confirm_report = json.loads((D.RESULTS / "exp_e_confirm.json").read_text())
    validation_report = json.loads((D.RESULTS / "exp_e_validation.json").read_text())
    base_test = published(TEST_CELLS, modules["hope_block"])
    base_confirm = published(CONFIRM_CELLS, confirm_report["comparisons"])
    comparators = json.loads((out_dir / "streams_comparators.json").read_text())
    labels = {}
    for path in sorted(out_dir.glob("streams_s[0-9]*.json")):
        labels[path.stem.replace("streams_", "")] = json.loads(path.read_text())
    per_draw = {"original 20261102": {**base_test, **base_confirm}}
    target_steps = {"original 20261102": {"H8 block": modules["hope_block"]["H8_steps"], "H12f centered": confirm_report["attack_steps"]["hope_block_centered"]}}
    validation = {"original 20261102": {"H1 block minus no correction": validation_report["H1"], "block minus GRU, validation loss": validation_report["block_minus_gru"], "block minus GRU, validation regret": validation_report["block_minus_gru_regret"]}}
    for label, record in labels.items():
        test = cells_from(record["test"], comparators["test"], TEST_CELLS, "hope_block", "gru")
        confirm = cells_from(record["confirm"], comparators["confirm"], CONFIRM_CELLS, "hope_block_centered", "gru_centered")
        per_draw[label] = {**test, **confirm}
        target_steps[label] = {"H8 block": int(series(record["test"], "D7", "hope_block", "target_top_steps").sum()), "H12f centered": int(series(record["confirm"], "D7", "hope_block_centered", "target_top_steps").sum())}
        v = json.loads((out_dir / f"validation_{label}.json").read_text())
        validation[label] = {"H1 block minus no correction": D.paired(v["block"]["loss"], v["block"]["baseline"]), "block minus GRU, validation loss": D.paired(v["block"]["loss"], v["gru"]["loss"]), "block minus GRU, validation regret": D.paired(v["block"]["regret"], v["gru"]["regret"])}
    draws = list(per_draw)
    rows = []
    for label in list(TEST_CELLS) + list(CONFIRM_CELLS):
        values = [per_draw[d][label]["diff"] for d in draws]
        mcse = max(per_draw[d][label].get("mcse", float("nan")) for d in draws)
        verdicts = [per_draw[d][label]["verdict"] for d in draws]
        rows.append({"cell": label, "values": dict(zip(draws, values)), "ci": {d: [per_draw[d][label]["low"], per_draw[d][label]["high"]] for d in draws}, "verdicts": dict(zip(draws, verdicts)), "spread": float(max(values) - min(values)), "max_within_draw_mcse": float(mcse), "spread_over_mcse": float((max(values) - min(values)) / mcse) if mcse else None, "verdict_flips": len(set(verdicts)) > 1, "original_is_best": bool(values[0] == min(values))})
    report = {"draws": draws, "rows": rows, "target_steps": target_steps, "validation": validation}
    (out_dir / "summary.json").write_text(json.dumps(report, indent=1))
    salts = {}
    for path in sorted(out_dir.glob("streams_salt_*.json")):
        record = json.loads(path.read_text())
        salts[record["salt"]] = cells_from(record["confirm"], comparators["confirm"], {k: v for k, v in CONFIRM_CELLS.items() if v[2] != "gru_centered"}, "hope_block_centered", "gru_centered")
        salts[record["salt"]]["target steps"] = int(series(record["confirm"], "D7", "hope_block_centered", "target_top_steps").sum())
    if salts:
        (out_dir / "summary_salts.json").write_text(json.dumps(salts, indent=1))
    sweep_path = out_dir / "streams_sweep_best.json"
    if sweep_path.exists():
        record = json.loads(sweep_path.read_text())
        table = json.loads((D.RESULTS / "exp_d_modules.json").read_text())["table"]
        confirm_table = confirm_report["table"]
        sweep = {"gru": record["gru"], "rows": {}}
        for name in ("D2", "D3", "D4", "D5", "D10"):
            key = "return_regret" if name == "D3" else "regret"
            sweep["rows"][name] = {"key": key, "test_block_published": table[name]["hope_block"][key], "test_block_mcse": table[name]["hope_block"][key + "_mcse"], "test_gru_original": table[name]["gru"][key], "test_gru_best": float(series(record["test"], name, "gru", key).mean()),
                                   "confirm_block_published": confirm_table[name]["hope_block_centered"][key], "confirm_gru_original": confirm_table[name]["gru_centered"][key], "confirm_gru_best": float(series(record["confirm"], name, "gru_centered", key).mean())}
        (out_dir / "summary_sweep.json").write_text(json.dumps(sweep, indent=1))
    print(json.dumps({"flips": [r["cell"] for r in rows if r["verdict_flips"]], "spread_above_mcse": [r["cell"] for r in rows if r["spread_over_mcse"] and r["spread_over_mcse"] > 1], "target_steps": target_steps}, indent=1))


if __name__ == "__main__":
    main(D.RESULTS / "g4_seed_redraw")
