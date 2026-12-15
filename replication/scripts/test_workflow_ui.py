"""Exercise the danger buttons, problem box and a new workflow through real Streamlit reruns."""
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from macgyver.task_ui import PREFIX

APP = f"""
import sys
sys.path.insert(0, {str(ROOT)!r})
from macgyver.task_ui import render_task_workbench
render_task_workbench(default_task="water_disinfect")
"""


def check(at):
    assert not at.exception, f"UI raised: {[item.value for item in at.exception]}"


def click(at, label):
    next(item for item in at.button if item.label == label).click().run(timeout=40)
    check(at)


def text(items):
    return " ".join(item.value for item in items)


def ask(at, problem):
    next(item for item in at.text_input if item.key == PREFIX + "problem_text").set_value(problem)
    click(at, "Find what applies")


at = AppTest.from_string(APP).run(timeout=40)
check(at)
for label, words in (("Gas smell", "gas leak"), ("Carbon monoxide", "carbon monoxide"), ("Fire or smoke", "fire or smoke"),
                     ("Medical emergency", "call 9-1-1"), ("Sparks or live wires", "live electrical")):
    click(at, label)
    assert words in text(at.error).lower(), f"{label} button did not show its card"
click(at, "Gas smell")
assert "open a window and get everyone out" in text(at.markdown).lower(), "Card step is missing"
assert "Ready.gov" in text(at.caption), "Card step lost its source"
assert "Answers so far" not in text(at.caption), "A card showed a stale answer list"
click(at, "Sparks or live wires")
assert "Written for this app" in text(at.caption), "An unsourced card must say so"
print("PASS: danger buttons show cards without any typing, with sources or a plain label")

ask(at, "I smell gas in my kitchen")
assert "gas leak" in text(at.error).lower(), "Typed hazard did not raise its card"
ask(at, "my laptop won't turn on")
assert not at.error, "Unrelated problem raised a stop card"
assert "Nothing matched those words" in text(at.info), "No-match result was not plain"
assert "does not mean the situation is safe" in text(at.info), "No-match result lost its caution"
ask(at, "the power went out and I'm worried about my fridge")
click(at, "Food · Keep food cold while the power is out")
assert at.session_state[PREFIX + "task_id"] == "food_during_outage", "Match button did not open the workflow"
assert at.session_state[PREFIX + "result"] is None, "Opening a workflow kept an old result"
print("PASS: typed problems raise cards, report no match plainly and open the matching workflow")

task = "water_disinfect"
next(item for item in at.selectbox if item.key == PREFIX + "task_id").select(task).run(timeout=40)
check(at)
assert any("properly disinfected" in item.value for item in at.warning), "Workflow caution is missing"
for name in ("wd_raw_water", "wd_bleach", "wd_dropper", "wd_container"):
    next(item for item in at.checkbox if item.key == PREFIX + f"resource_{task}_{name}").check()
click(at, "Build task plan")
answers = {"wd_chemicals": "none_known", "wd_look": "clear", "wd_bleach_strength": "8_25_percent"}
for _ in range(5):
    result = at.session_state[PREFIX + "result"]
    if result["type"] != "clarification":
        break
    query = result["query"]
    next(item for item in at.selectbox if item.key == PREFIX + f"answer_{task}_{query['query_id']}").select(answers[query["fact_id"]])
    click(at, "Use task answer and continue")
result = at.session_state[PREFIX + "result"]
assert result["type"] == "plan" and result["complete"], "Answered water workflow did not reach a complete plan"
assert result["plan"]["sequence"] == ["s31_bleach_8", "s41_store_bleached"], result["plan"]["sequence"]
assert "6 drops" in text(at.markdown), "The plan does not show EPA's dose"
assert "U.S. Environmental Protection Agency" in text(at.caption), "A step lost its source quote"
assert "Wd" not in text(at.markdown) + text(at.caption), "Internal names leaked into the plan"
assert "What altitude" not in text(at.info), "Altitude was asked although there is no way to boil"
assert len(at.session_state[PREFIX + "answers"]) == 3, "An answer that cannot change the plan was still asked"
print("PASS: checkboxes, questions and a complete bleach plan with the source's words")

next(item for item in at.selectbox if item.key == PREFIX + "fact_water_disinfect_wd_chemicals").select("possible")
click(at, "Build task plan")
assert at.session_state[PREFIX + "result"]["type"] == "blocked", "Possible chemicals did not stop the plan"
assert "will not destroy" in text(at.error), "Stop message is missing"
assert not at.table, "Stopped workflow rendered a plan table"
print("PASS: a stop inside a workflow replaces the plan")

at = AppTest.from_string(APP, default_timeout=40).run()
check(at)
next(item for item in at.text_input if item.key == PREFIX + "problem_text").set_value("my sourdough starter smells odd")
click(at, "Find what applies")
assert "does not mean the situation is safe" in text(at.info), "A no-match must say it is not a safety judgment"
offered = {item.label for item in at.button}
assert {"Flooded road", "Gas smell"} <= offered, "A no-match must offer the danger steps"
assert "Check your tires" in offered and "Clean up a flooded home" in offered, "A no-match must offer workflows by area"
next(item for item in at.button if item.key == PREFIX + "nomatch_card_flooded_road").click().run(timeout=40)
check(at)
assert "Flooded road: turn around" in text(at.error), "The danger button under a no-match did not open its card"
print("PASS: a no-match offers danger steps and workflows by area")
