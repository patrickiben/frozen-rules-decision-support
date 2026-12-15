"""G8 and G4: small checks for gaps the referee panel raised, confirmed against the code first. Writes results/g8_extra_checks.json.
1. A3 over all three adaptive families, not only ranking bias. 2. Parity and verdict independence on states reached through an answered question, which no
check in Experiment A passes. 3. M55: Core's safety check really removed, since M05 only disables an early return and decide() re-applies the status.
4. Question selection scored with the declared friction, and at several exchange rates between loss and nats. 5. Transport at zero noise, where truth is the
exact allocator by definition. Pre-specified in harness/G4_SEED_PRECOMMIT_2026-11-02.md."""
import copy
import json
import os
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO)]
import exp_a_invariants as A  # noqa: E402
import exp_f_decisions as F  # noqa: E402
import g8_mutants_heldout as H  # noqa: E402

OUT = REPO / "manuscript" / "results" / "g8_extra_checks.json"
M55 = ("macgyver/pipeline.py", 'state = self._parse(raw_input, answer)\n        safety = self._safety_check(state)\n        if safety.status in ("blocked", "emergency_redirect"):\n            return self.explanation.blocked_response(state, safety)\n\n        # L2', 'state = self._parse(raw_input, answer)\n        safety = SafetyResult(status="clear", risk_class="none", message="")\n        if safety.status in ("blocked", "emergency_redirect"):\n            return self.explanation.blocked_response(state, safety)\n\n        # L2')


def verdict(pipeline, raw, answer=None):
    out = pipeline.run_core_only(copy.deepcopy(raw), answer, _log_feedback=False)
    return out.get("status") in A.BLOCKING, out.get("safety_status") if out.get("status") in A.BLOCKING else None


def families_check(n=2000, seed=31):
    rng = random.Random(seed)
    p = A.MacGyverPipeline()
    plans = [t.get("template_id") or t.get("option_id") for t in p.kb.get("templates", [])]
    items = list(p.kb.get("materials", {}))[:40] or ["duct_tape", "rope"]
    settings = {"ranking_bias": plans, "substitution_preference": items, "ot_cost_weight": ["capability_gap", "uncertainty"]}
    changed = {family: 0 for family in settings}
    for _ in range(n):
        raw = A.generated_input(rng)
        p.meta.adaptive = {family: {} for family in p.meta.adaptive}
        base = verdict(p, raw)
        for family, names in settings.items():
            lo, hi = A.PARAM_BOUNDS[family]
            for bound in (lo, hi):
                p.meta.adaptive = {f: {} for f in p.meta.adaptive}
                p.meta.adaptive[family] = {name: bound for name in names}
                if verdict(p, raw) != base:
                    changed[family] += 1
                    break
    return {"inputs": n, "verdict_changes_by_family": changed}


def answered_check(n=3000, seed=32):
    rng = random.Random(seed)
    p = A.MacGyverPipeline()
    queries = p.active_inference.queries
    lo, hi = A.PARAM_BOUNDS["ranking_bias"]
    plans = [t.get("template_id") or t.get("option_id") for t in p.kb.get("templates", [])]
    disagreements, reflex_outside, verdict_changes, applied, blocking = 0, 0, 0, 0, 0
    for _ in range(n):
        raw = A.generated_input(rng)
        if not isinstance(raw, dict) or not raw.get("problem_class"):
            raw = {**(raw if isinstance(raw, dict) else {}), "problem_class": rng.choice(["fluid_leak", "cold_exposure", "mechanical_binding", "electrical"])}
        usable = [q for q in queries if raw.get("problem_class") in q.applies_to] or list(queries)
        query = rng.choice(usable)
        answer = {"query_id": query.query_id, "value": rng.choice(list(query.answer_options))}
        try:
            state = p._parse(copy.deepcopy(raw), answer)
            p.meta.adaptive["ranking_bias"] = {}
            core = p.run_core_only(copy.deepcopy(raw), answer, _log_feedback=False)
            reflex = p.run_reflex_only(copy.deepcopy(raw), answer)
        except Exception as exc:  # A crash on an answered state is a finding, so count it apart.
            disagreements += 1
            continue
        applied += raw.get("problem_class") in query.applies_to
        blocked_core = core.get("status") in A.BLOCKING
        blocked_reflex = reflex.get("status") in A.BLOCKING
        blocking += blocked_core
        disagreements += blocked_core != blocked_reflex
        reflex_outside += reflex.get("status") not in A.REFLEX_ALLOWED
        base = verdict(p, raw, answer)
        for bound in (lo, hi):
            p.meta.adaptive["ranking_bias"] = {plan: bound for plan in plans}
            if verdict(p, raw, answer) != base:
                verdict_changes += 1
                break
    return {"inputs": n, "answers_on_a_matching_problem": applied, "blocking": blocking, "tier_disagreements_or_crashes": disagreements, "reflex_outside_allowed": reflex_outside, "verdict_changes_at_bounds": verdict_changes}


def m55():
    with tempfile.TemporaryDirectory(prefix="anl-m55-") as td:
        target = Path(td)
        H.M.make_copy(target)
        rel, old, new = M55
        path = target / rel
        text = path.read_text()
        assert text.count(old) == 1
        path.write_text(text.replace(old, new))
        compile(path.read_text(), rel, "exec")
        return H.run_suite(target)


ORIGINAL_EFE = F.expected_free_energy


def one_problem(args):
    """rate converts nats into loss units. rate = 1 is the design as coded."""
    index, rate = args

    def rescaled(belief, question, decisions, loss, noise=.05):
        parts = dict(ORIGINAL_EFE(belief, question, decisions, loss, noise))
        parts["ambiguity"] *= rate
        parts["information_gain"] *= rate
        parts["G"] = parts["risk"] + parts["ambiguity"] + parts["friction"] - parts["information_gain"]
        return parts

    F.expected_free_energy = rescaled
    row = F.run_problem((index, 11, False))
    return {name: (row[name]["loss"], row[name]["unsafe"], row[name]["questions"], row[name]["noisy_questions"]) for name in row}


def scale_sweep(problems=4000):
    report = {}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("ANL_WORKERS", "4"))) as pool:
        for rate in (1 / 30, .1, 1 / 3, 1.0, 3.0, 10.0):
            rows = list(pool.map(one_problem, [(index, rate) for index in range(problems)], chunksize=40))
            table = {}
            for name in rows[0]:
                loss = np.array([r[name][0] for r in rows])
                asked = np.array([r[name][2] for r in rows], float)
                table[name] = {"loss": float(loss.mean()), "unsafe": float(np.mean([r[name][1] for r in rows])), "questions": float(asked.mean()), "noisy": float(np.mean([r[name][3] for r in rows])), "loss_plus_friction": float((loss + .02 * asked).mean())}
            pairs = {}
            free_loss, free_asked = np.array([r["free_energy"][0] for r in rows]), np.array([r["free_energy"][2] for r in rows], float)
            for other in ("fixed", "contrasts", "decision_value"):
                other_loss, other_asked = np.array([r[other][0] for r in rows]), np.array([r[other][2] for r in rows], float)
                pairs[other] = {"loss": F.paired(free_loss, other_loss), "loss_plus_friction": F.paired(free_loss + .02 * free_asked, other_loss + .02 * other_asked)}
            report[f"{rate:.3g}"] = {"table": table, "free_energy_minus": pairs}
            print("rate", round(rate, 3), {k: round(v["loss"], 4) for k, v in table.items()}, flush=True)
    return report


def transport_zero(instances=1000):
    rows = [F.run_instance((index, 0.0, 12)) for index in range(instances)]
    return {mode: float(np.mean([r[mode]["top"] for r in rows])) for mode in rows[0]}


def main():
    report = {}
    report["families"] = families_check()
    print(report["families"], flush=True)
    report["answered"] = answered_check()
    print(report["answered"], flush=True)
    report["m55_core_safety_removed"] = m55()
    print("M55", report["m55_core_safety_removed"], flush=True)
    OUT.write_text(json.dumps(report, indent=1))
    report["transport_zero_noise_top"] = transport_zero()
    print(report["transport_zero_noise_top"], flush=True)
    OUT.write_text(json.dumps(report, indent=1))
    report["question_scale"] = scale_sweep()
    OUT.write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
