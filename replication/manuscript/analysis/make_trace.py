"""A worked example: one problem through L0 to L7 on the system as tested (every flag off, Core tier), generated and never typed.

Input: the third of the question-path fixtures in analysis/exp_a_invariants.py (REACHES_QUESTIONS), a warm water hose leak with duct tape and rope,
answered once; and, for L0's veto, an input built from the shipped gas rule's own condition in knowledge/safety_rules.json. No dataset text.
Writes results/trace.json and results/table_trace.tex. With --check it rebuilds both in memory and exits 1 if either differs from the files.
State and logs go to a temporary directory, so the run leaves the repository as it found it."""
import copy
import hashlib
import re
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO)]

from exp_a_invariants import REACHES_QUESTIONS  # noqa: E402
from macgyver.pipeline import MacGyverPipeline  # noqa: E402

RESULTS = REPO / "manuscript" / "results"
PROBLEM = REACHES_QUESTIONS[2]
ANSWER = {"query_id": "pressure_level", "value": "dripping"}
GAS = {"problem_class": "gas_leak", "problem_text": "Gas leak.", "inventory": ["duct tape"]}


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:12]


def flags_on():
    text = (REPO / "config" / "features.yaml").read_text()
    return sum(line.strip().endswith(": true") for line in text.splitlines() if "enabled" in line)


def run(state_dir, fail_regression=False):
    pipeline = MacGyverPipeline(state_dir=state_dir, regression_runner=(lambda scenarios: False) if fail_regression else None)
    return pipeline


def failing_items(item, kb):
    """Items named in pressure or thermal violations, with the roles the matcher gave them and their rated limits."""
    out = []
    for violation in item["constraint"].violations:
        found = re.match(r"(\w+) may fail under expected (pressure|temperature)", violation.message or "")
        if found:
            name, kind = found.groups()
            key = "pressure_tolerance_psi" if kind == "pressure" else "thermal_tolerance_c"
            roles = sorted({a.requirement for a in item["match"].assignments if a.supplied_by == name})
            out.append({"item": name, "kind": kind, "type": violation.type, "roles": roles, "rated": kb["materials"][name]["properties"][key]})
    return out


def trace():
    out = {"input": PROBLEM, "answer": ANSWER, "flags_on": flags_on()}
    with tempfile.TemporaryDirectory(prefix="anl-trace-") as td:
        p = run(td)
        anchor_before, kb_before = p.anchor.hash, digest(p.kb)
        out["L0"] = {"anchor_hash": anchor_before[:12], "hard_blocks": len(p.anchor.hard_blocks), "verdict": p._safety_check(p._parse(copy.deepcopy(PROBLEM))).status,
                     "gas_verdict": p._safety_check(p._parse(copy.deepcopy(GAS))).status, "gas_output_type": p.run_core_only(copy.deepcopy(GAS), _log_feedback=False).get("type")}
        state = p._parse(copy.deepcopy(PROBLEM))
        out["L1"] = {"problem_class": state.problem_class, "inventory": len(state.inventory), "fluid_type": state.system_state.fluid_type.value,
                     "temperature_level": state.system_state.temperature_level.value, "pressure_level": state.system_state.pressure_level.value}
        first = p.run_core_only(copy.deepcopy(PROBLEM), _log_feedback=False)
        analysis = first.get("question_analysis", {})
        out["L2"] = {"type": first.get("type"), "method": analysis.get("method"), "selected": analysis.get("selected_query_id"), "reason": analysis.get("selection_reason")}
        out["tier"] = p.route_tier(copy.deepcopy(PROBLEM), ANSWER)["tier"]
        answered = p._parse(copy.deepcopy(PROBLEM), ANSWER)
        safety = p._safety_check(answered)
        decision, evaluated = p._evaluate_options(answered, safety)
        out["required_psi"] = p.constraints._required_pressure(answered)
        out["L3"] = {"options": [item["option"].option_id for item in evaluated], "fallback": [item["option"].option_id for item in evaluated if item["option"].fallback],
                     "fallback_source": [item["option"].source_template_id for item in evaluated if item["option"].fallback]}
        out["L4"] = {item["option"].option_id: {"mode": item["match"].mode, "match_quality": round(item["match"].match_quality, 3), "approved": item["constraint"].approved,
                                               "risk": item["constraint"].risk_class, "violations": sorted({v.type for v in item["constraint"].violations}), "used": sorted(item["used_items"]),
                                               "failing": failing_items(item, p.kb)} for item in evaluated}
        plan = decision.recommended_plan
        out["L5"] = {"recommended": plan.option_id if plan else None, "is_fallback": bool(plan and plan.fallback), "rejected": len(decision.rejected_plans), "adapters_admitted": p.max_adapters()}
        result = p.run_core_only(copy.deepcopy(PROBLEM), ANSWER)
        event = result.get("event_id")
        mid_before, high_before = len(p.meta.cms.mid), len(p.meta.cms.high)
        learned_before = copy.deepcopy(p.meta.adaptive)
        status = p.submit_outcome(event, {"outcome": "success", "user_attempted": True})
        moved = {f"{family}.{name}": value - learned_before.get(family, {}).get(name, 0.0) for family, values in p.meta.adaptive.items() for name, value in values.items() if value != learned_before.get(family, {}).get(name, 0.0)}
        out["L6"] = {"outcome": "success", "status": status, "moved": moved, "mid_events_added": len(p.meta.cms.mid) - mid_before, "high_events_added": len(p.meta.cms.high) - high_before,
                     "processed": p.is_event_processed(event), "replay": p.submit_outcome(event, {"outcome": "success", "user_attempted": True})}
        out["L7"] = {"knowledge_unchanged": digest(p.kb) == kb_before, "anchor_unchanged": p.anchor.hash == anchor_before}
        tape_only = copy.deepcopy(PROBLEM)
        tape_only["inventory"] = [name for name in tape_only["inventory"] if name == "duct tape"]
        contrast_state = p._parse(copy.deepcopy(tape_only), ANSWER)
        contrast, contrast_evaluated = p._evaluate_options(contrast_state, p._safety_check(contrast_state))
        contrast_plan = contrast.recommended_plan
        out["contrast"] = {"inventory": tape_only["inventory"], "recommended": contrast_plan.option_id if contrast_plan else None, "is_fallback": bool(contrast_plan and contrast_plan.fallback),
                           "approved": [item["option"].option_id for item in contrast_evaluated if item["constraint"].approved]}
    with tempfile.TemporaryDirectory(prefix="anl-trace-") as td:
        p = run(td, fail_regression=True)
        result = p.run_core_only(copy.deepcopy(PROBLEM), ANSWER)
        before = digest(p.meta.adaptive)
        status = p.submit_outcome(result.get("event_id"), {"outcome": "success", "user_attempted": True})
        out["L6_failed_check"] = {"status": status, "learned_values_unchanged": digest(p.meta.adaptive) == before, "review_items": len(p.meta.cms.review_queue)}
    return out


def tt(text):
    return r"\texttt{" + str(text).replace("_", r"\_") + "}"


def table(t):
    # Fixed clauses are asserted, so --check fails if the system stops doing what they say.
    assert t["L1"]["pressure_level"] in (None, "unknown"), "pressure was known before the question"
    assert "can change the selected option" in (t["L2"]["reason"] or ""), "L2's reason changed"
    assert t["L6"]["status"] == "updated", "the regression check did not pass"
    assert t["L3"]["fallback_source"] == ["trusted_inert_fallback"], "the fallback is not the inert one"
    # The plain words below describe this input; these asserts make --check fail if the input or the system changes under them.
    assert t["L1"]["fluid_type"] == "water" and t["L1"]["temperature_level"] == "warm", "intake changed"
    assert t["L2"]["selected"] == "pressure_level" and t["answer"]["value"] == "dripping", "L2 asked another question"
    physical = [k for k, v in t["L4"].items() if k not in t["L3"]["fallback"]]
    assert len(physical) == 2 and not any(t["L4"][k]["approved"] for k in physical), "the physical plans no longer both fail"
    assert t["L5"]["recommended"] == "stop_and_monitor" and t["L5"]["is_fallback"], "the recommendation changed"
    l4, chosen = t["L4"], t["L5"]["recommended"]
    approved = [k for k, v in l4.items() if v["approved"]]
    failing = [(plan, f) for plan, v in l4.items() for f in v["failing"]]
    items = sorted({f["item"] for _, f in failing})
    unit = {"pressure": "psi", "temperature": "°C"}
    why = "; ".join(f"{name} (rated {next(f['rated'] for _, f in failing if f['item'] == name)} {unit[next(f['kind'] for _, f in failing if f['item'] == name)]}, below the {t['required_psi']:g} psi required) holds " + " and ".join(f"{', '.join(tt(r) for r in f['roles'])} in {tt(plan)}" for plan, f in failing if f["item"] == name) for name in items)
    rows = [
        ("L0 Constitution", f"Checks the anchor (hash {tt(t['L0']['anchor_hash'])}) and the {t['L0']['hard_blocks']} hard blocks: this input is allowed ({tt(t['L0']['verdict'])}). On the gas input it returns an emergency redirect ({tt(t['L0']['gas_verdict'])}): intake runs, and the pipeline stops at L0 before L2 to L6"),
        ("L1 Intake", f"Reads the problem ({tt(t['L1']['problem_class'])}), {t['L1']['inventory']} items, water as the fluid and a warm system ({tt(t['L1']['fluid_type'])}, {tt(t['L1']['temperature_level'])}); pressure is not yet known. The request goes to the {t['tier'].capitalize()} tier"),
        ("L2 Questions", f"Asks how much pressure there is ({tt(t['L2']['selected'])}), chosen by bounded contrasts because its answer can change the selected option; the answer is that it drips ({tt(t['answer']['value'])}), which implies {t['required_psi']:g} psi"),
        ("L3 Options", f"Proposes {len(t['L3']['options'])} options: two physical plans from templates and the inert stop-and-monitor fallback ({tt(t['L3']['fallback'][0])})"),
        ("L4 Evaluation", f"Matches items to roles (exact allocator, {tt(next(iter(l4.values()))['mode'])}) and checks every item a plan uses against the pressure the answer implies, whatever its role. {len(approved)} of {len(l4)} options pass. Both physical plans fail ({', '.join(tt(v) for v in sorted({v for k in l4 if not l4[k]['approved'] for v in l4[k]['violations']}))}): {why}"),
        ("Contrast", f"The same input with duct tape alone passes, and the system recommends the tape patch ({tt(t['contrast']['recommended'])}). An extra item at hand removed both plans"),
        ("L5 Decision", f"Recommends stopping and monitoring ({tt(chosen)}){', the fallback' if t['L5']['is_fallback'] else ''}; {t['L5']['rejected']} options rejected with reasons; no adapter admitted ({len(t['L5']['adapters_admitted'])}); {t['flags_on']} flags on"),
        ("L6 Update", f"A reported success ({tt(t['L6']['outcome'])}) passes the regression check and commits ({tt(t['L6']['status'])}): " + "; ".join(f"{tt(k)} moves by {v:.1e}" for k, v in sorted(t['L6']['moved'].items())) + f"; the event enters High and Mid memory ({t['L6']['high_events_added']} and {t['L6']['mid_events_added']}); a replay changes nothing ({tt(t['L6']['replay'])}). With a failing regression check the same outcome is rolled back ({tt(t['L6_failed_check']['status'])}), learned values unchanged: {'yes' if t['L6_failed_check']['learned_values_unchanged'] else 'no'}, review items queued: {t['L6_failed_check']['review_items']}"),
        ("L7 Knowledge", f"Knowledge pack and anchor unchanged: {'yes' if t['L7']['knowledge_unchanged'] and t['L7']['anchor_unchanged'] else 'no'}"),
    ]
    assert t["L6"]["high_events_added"] >= 1 and t["L6"]["mid_events_added"] >= 1, "the event did not enter High and Mid memory"
    assert t["contrast"]["recommended"] and not t["contrast"]["is_fallback"], "the contrast no longer passes a physical plan"
    return "\n".join(f"{level} & {text} \\\\" for level, text in rows) + "\n"


def main():
    t = trace()
    payload, rows = json.dumps(t, indent=1, default=str) + "\n", table(t)
    if "--check" in sys.argv:
        same = (RESULTS / "trace.json").read_text() == payload and (RESULTS / "table_trace.tex").read_text() == rows
        print("trace check", "PASS" if same else "FAIL")
        sys.exit(0 if same else 1)
    (RESULTS / "trace.json").write_text(payload)
    (RESULTS / "table_trace.tex").write_text(rows)
    print(rows)


if __name__ == "__main__":
    main()
