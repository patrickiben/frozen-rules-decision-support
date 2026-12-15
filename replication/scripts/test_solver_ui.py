"""Native regressions for the solver page and scoreboard. Browser checks are recorded separately."""
import sys
from pathlib import Path
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def label(items, name):
    return next(item for item in items if item.label == name)


def text(at):
    return " ".join(str(item.value) for group in (at.markdown, at.caption, at.info, at.warning, at.error) for item in group)


def solve(at, example):
    label(at.selectbox, "Try an example").select(example).run(timeout=30)
    next(b for b in at.button if b.label == "Solve").click().run(timeout=30)
    assert not at.exception, [e.value for e in at.exception]
    return at.session_state.solver_result


at = AppTest.from_file(str(ROOT / "app.py")).run(timeout=60)
assert not at.exception, [e.value for e in at.exception]
assert at.title[0].value == "MacGyver Bot", "App name is not MacGyver Bot"
assert at.tabs[0].label == "Solve", "The solver is not first on screen"

result = solve(at, "Split radiator hose in a 40°C desert")
assert result["status"] == "needs_answer" and result["next_question"]["id"] == "system_temp", "Hazard question did not come first"
at.radio(key="solver_q_system_temp").set_value("hot")
next(b for b in at.button if b.label == "Answer").click().run(timeout=30)
assert at.session_state.solver_result["status"] == "stop", "HOT SYSTEM DID NOT STOP IN THE APP"
print("PASS: radiator hazard question, then hot stops")

result = solve(at, "Split radiator hose in a 40°C desert")
answers = {"system_temp": "cool", "fluid": "coolant", "pressure": "dripping"}
while at.session_state.solver_result["status"] == "needs_answer":
    question = at.session_state.solver_result["next_question"]["id"]
    at.radio(key=f"solver_q_{question}").set_value(answers[question])
    next(b for b in at.button if b.label == "Answer").click().run(timeout=30)
    assert not at.exception, [e.value for e in at.exception]
result = at.session_state.solver_result
assert result["status"] == "plans" and result["plans"], "Cool system got no plans"
page = text(at)
assert "Chewing gum is limited" in page, "Gum's limit rejection is not on screen"
assert "not a real-world success rate" in page, "The probability's meaning is not on screen"
assert "L3 HOPE-style planner" in page and "L5 Laya decision head" in page, "A solver's vote is not on screen"
assert "Elastic meta-learner" in page, "Work that is switched off was hidden"
assert "Physics simulator" in page and "engine running" in page, "The simulator's result is not on screen"
assert "H-JEPA-style world model" in page, "The world model is not on screen"
notes = [c.value for c in at.caption if "has not beaten that rate" in c.value]
assert len(notes) == min(3, len(result["plans"])), f"An estimate is missing its note: {len(notes)} notes"
assert "58.5%" in notes[0] and "not proven" in notes[0], "The note lost the base rate or the order warning"
assert not any(m.label == "Estimated probability" for m in at.metric), "An unlabeled probability is on screen"
assert all("about" in m.value and "%" in m.value for m in at.metric if m.label == "Provisional estimate"), "An estimate is not rounded"
print("PASS: cool radiator ranks plans, rejects gum, shows votes and meaning")

assert solve(at, "Cold campsite")["status"] == "plans", "Cold campsite got no plans"
assert solve(at, "Snapped backpack strap")["status"] == "needs_answer", "Strap skipped the person question"
at.radio(key="solver_q_person").set_value("no")
next(b for b in at.button if b.label == "Answer").click().run(timeout=30)
assert at.session_state.solver_result["status"] == "plans", "Strap got no plans"
result = solve(at, "Keys behind a cabinet (no sourced items)")
assert result["assumption_warning"] and "rests on assumptions" in text(at), "Unsourced estimate does not say so"
result = solve(at, "Laptop won't turn on (no supported plan)")
assert result["status"] == "no_plan", "UNRELATED PROBLEM GOT A PLAN IN THE APP"
assert "No supported plan" in text(at) and not any(m.label == "Provisional estimate" for m in at.metric), "No-plan screen shows an estimate"
assert solve(at, "Gas smell")["status"] == "stop", "Gas did not stop"
print("PASS: campsite, strap, unsourced warning and gas stop")

assert at.tabs[1].label == "Scoreboard" and "What the numbers say" in text(at), "Scoreboard page is empty"
next(b for b in at.button if b.label == "Reset session").click().run(timeout=30)
assert at.session_state.get("solver_result") is None, "Reset kept a solver result"
print("PASS: scoreboard renders and reset clears the solver")
