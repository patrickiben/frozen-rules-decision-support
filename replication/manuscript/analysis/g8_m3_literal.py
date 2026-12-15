"""G8: "Literal M3 did not train" rested on three trials of 300 to 400 iterations, against 3,000 for the arms the paper compares. This runs Algorithm 1 as
coded (optimizer "m3") for the full 3,000 iterations at the same original seed, then validates on the same 16 generator seeds. Pre-specified in
harness/G4_SEED_PRECOMMIT_2026-11-02.md. Usage: g8_m3_literal.py <lr>."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import g4_seed_redraw as G  # noqa: E402


def main():
    import proving_ground.hope_train as ht
    lr = float(sys.argv[1])
    tag = f"g8_m3_literal_lr{lr}"
    G.OUT.mkdir(parents=True, exist_ok=True)
    ht.RESULTS = G.OUT
    summary = ht.train("hope", 3000, "m3", lr=lr, seed=G.ORIGINAL_SEED, log_every=250, tag=tag)
    row = G.validation(tag, "hope")
    base = json.loads((G.D.RESULTS / "exp_e_validation.json").read_text())["rows"]["hope_adam"]
    report = {"lr": lr, "skipped_gradients": summary["skipped_gradients"], "loss_minus_baseline": G.D.paired(row["loss"], row["baseline"]), "m3_literal_minus_adam": G.D.paired(row["loss"], base["loss"])}
    (G.OUT / f"{tag}_validation.json").write_text(json.dumps(report, indent=1))
    print(report, flush=True)


if __name__ == "__main__":
    main()
