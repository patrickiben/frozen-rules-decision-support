"""Exercise task forms, real planner calls and Streamlit reruns in isolation.

Run with the project's pinned Streamlit dependency. The final truncation check
injects an explicit presentation fixture; it does not claim the real solver
truncated during the preceding integration flows.
"""
import copy
import json
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from macgyver.tasks import TASK_DEFINITIONS
from macgyver.task_ui import PREFIX

APP = f"""
import sys
sys.path.insert(0, {str(ROOT)!r})
import streamlit as st
from macgyver.task_ui import render_task_workbench
st.session_state.setdefault('legacy_assessment_sentinel', {{'retained': True}})
render_task_workbench()
"""


def widget(items, key):
    return next(item for item in items if item.key == key)


def button(at, label):
    return next(item for item in at.button if item.label == label)


def check(at):
    assert not at.exception, f"Task UI raised: {[item.value for item in at.exception]}"
    assert not at.session_state[PREFIX + "error"], f"Task input failed: {at.session_state[PREFIX + 'error']}"


def click(at, label):
    button(at, label).click().run(timeout=40)
    check(at)


def task(at, identifier):
    widget(at.selectbox, PREFIX + "task_id").select(identifier).run(timeout=40)
    check(at)
    assert at.session_state[PREFIX + "result"] is None, "Changing task retained a stale result"
    assert at.session_state[PREFIX + "answers"] == [], "Changing task leaked clarification answers"


def fact(at, task_id, identifier, value):
    widget(at.selectbox, PREFIX + f"fact_{task_id}_{identifier}").select(value)


def quantity(at, task_id, identifier, value):
    widget(at.number_input, PREFIX + f"resource_{task_id}_{identifier}").set_value(value)


def result(at):
    return at.session_state[PREFIX + "result"]


def export(at):
    data = json.loads(at.session_state[PREFIX + "export_json"])
    assert json.loads(at.json[-1].value) == data, "Visible task trace differs from downloaded JSON bytes"
    assert len(at.get("download_button")) == 1, "Task result has no unique download action"
    return data


at = AppTest.from_string(APP).run(timeout=40)
check(at)
assert all(widget(at.selectbox, PREFIX + f"fact_package_task_{item['id']}").value == "unknown"
           for item in TASK_DEFINITIONS["package_task"]["facts"]), "Unconfirmed facts did not start unknown"
click(at, "Build task plan")
safe_answers = {"contents_type": "ordinary_nonfragile", "box_condition": "sturdy_undamaged",
                "moisture_sensitive": "yes", "tape_specification": "at_least_5cm_and_enough_for_both_H_closures"}
answered = []
for _ in range(5):
    current = result(at)
    if current["type"] != "clarification":
        break
    query = current["query"]
    identifier = query["fact_id"]
    assert identifier not in answered, f"UI repeated answered task fact {identifier}"
    widget(at.selectbox, PREFIX + f"answer_package_task_{query['query_id']}").select(safe_answers[identifier])
    click(at, "Use task answer and continue")
    answered.append(identifier)
    assert at.session_state[PREFIX + "raw"]["task_facts"][identifier] == safe_answers[identifier], "Answer stored under query ID instead of fact ID"
    assert widget(at.selectbox, PREFIX + f"fact_package_task_{identifier}").value == safe_answers[identifier], "Answer not retained in task intake"
assert result(at)["type"] == "plan" and result(at)["complete"], "Four answered packing facts did not reach a complete plan"
assert set(answered) == set(safe_answers), "The real question flow failed to resolve all required packing facts"
assert len(at.session_state[PREFIX + "answers"]) == 4, "Package flow lost cumulative answers"
packing = export(at)
assert packing["result"]["plan"]["sequence"][-1] == "seal_package", "Export lost the package closure"
assert packing["result"]["plan"]["resources_consumed"]["plastic_bag"] == 1, "Moisture-sensitive path lost its shared bag use"
assert packing["result"]["dependencies"]["sha256"], "Export omitted evidence dependency snapshot"
assert any(row["qualified"] for row in packing["result"]["evidence"]), "UI has no qualified source bindings"
assert len(at.get("link_button")) > 0, "Evidence panel has no source-document links"
print("PASS: real four-answer planning, retained intake facts, source links and complete JSON export")

task(at, "bundle_task")
click(at, "Build task plan")
q = result(at)["query"]
widget(at.selectbox, PREFIX + f"answer_bundle_task_{q['query_id']}").select("connected")
click(at, "Use task answer and continue")
assert result(at)["type"] == "blocked", "Connected cords received an organization plan"
assert not at.table, "Blocked task rendered a plan or resource table"
assert not export(at)["result"].get("steps"), "Blocked export contains an action sequence"
fact(at, "bundle_task", "cord_state", "disconnected_undamaged")
click(at, "Build task plan")
assert at.session_state[PREFIX + "answers"] == [], "Rebuilding a task retained old clarification history"
assert result(at)["plan"]["achieved_goal_ids"] == ["secure_b"], "One tie did not go to the higher-priority bundle"
assert not result(at)["complete"], "One tie was presented as completing two simultaneous bundles"
assert any("partial plan" in item.value.lower() for item in at.warning), "Partial task was not visibly labeled"
assert result(at)["plan"]["resources_consumed"]["one_wrap_tie"] == 1, "Tie accounting is absent"
widget(at.number_input, PREFIX + "priority_bundle_task_secure_a").set_value(3.0)
widget(at.number_input, PREFIX + "priority_bundle_task_secure_b").set_value(1.0)
click(at, "Build task plan")
assert result(at)["plan"]["achieved_goal_ids"] == ["secure_a"], "Changing user priorities did not change the feasible sequence"
quantity(at, "bundle_task", "one_wrap_tie", 2)
click(at, "Build task plan")
assert result(at)["complete"] and len(result(at)["plan"]["achieved_goal_ids"]) == 2, "Two ties did not permit both supported goals"
assert result(at)["plan"]["resources_remaining"]["one_wrap_tie"] == 0, "Simultaneously allocated ties remained available"
print("PASS: blocked cord handling, task isolation, scarce-resource priorities and complete two-tie plan")

task(at, "adhesive_task")
fact(at, "adhesive_task", "surface", "flat_smooth")
fact(at, "adhesive_task", "location", "indoor")
fact(at, "adhesive_task", "surface_condition", "needs_cleaning_and_drying")
widget(at.number_input, PREFIX + "time_adhesive_task").set_value(30.0)
click(at, "Build task plan")
assert result(at)["type"] == "plan" and not result(at)["complete"], "Short deadline pretended to complete the manufacturer's bond period"
assert "develop_bond" not in result(at)["plan"]["sequence"], "UI included the 24-hour wait inside a 30-minute plan"
assert any("time" in reason.lower() for step in result(at)["plan"]["unmet_steps"] for reason in step["reasons"]), "Deadline omission lacked an explanation"
widget(at.number_input, PREFIX + "time_adhesive_task").set_value(1500.0)
click(at, "Build task plan")
assert result(at)["complete"], "Sufficient time and confirmed supported facts did not complete the bond-period goal"
assert result(at)["plan"]["sequence"] == ["clean_and_dry", "apply_fastener", "develop_bond"], "Preparation/application/wait ordering was lost"
assert result(at)["plan"]["resources_remaining"]["cleaning_cloth"] == 1, "Reusable cloth was consumed by the UI flow"
wait = next(step for step in result(at)["steps"] if step["id"] == "develop_bond")
assert wait["duration"] == 1440, "Hours-to-minutes source binding was lost"
assert "velcro_sticky_back_maximum_bond_time" in wait["evidence_claim_ids"], "Wait step has no cited product fact"
assert export(at)["inputs"]["time_budget_minutes"] == 1500, "Download describes an earlier deadline"
print("PASS: deadline changes actual eligibility, ordered preparation and product-specific evidence")

task(at, "package_task")
for identifier, value in safe_answers.items():
    fact(at, "package_task", identifier, value)
quantity(at, "package_task", "packing_tape_set", 0)
quantity(at, "package_task", "duct_tape_set", 1)
click(at, "Build task plan")
assert not result(at)["complete"], "Duct tape incorrectly completed the carrier-specific parcel task"
assert not result(at)["plan"]["achieved_goal_ids"], "Unsupported closure received a completion goal"
assert result(at)["plan"]["resources_remaining"]["duct_tape_set"] == 1, "Duct tape was silently substituted for packing tape"
assert any("No action sequence" in item.value for item in at.warning), "Zero-goal result was presented as an actionable success"
print("PASS: explicit missing resource, task-specific material exclusion and honest empty result")

# Presentation-only fixture: the normal task API has a fixed search cap. This
# checks that a backend truncation report cannot acquire an optimality claim
# merely by being rendered or downloaded.
task(at, "bundle_task")
fact(at, "bundle_task", "cord_state", "disconnected_undamaged")
click(at, "Build task plan")
truncated = copy.deepcopy(result(at))
truncated["plan"].update(status="truncated", optimal=False, value_upper_bound=10,
                          absolute_optimality_gap_bound=6, optimality_gap=6)
at.session_state[PREFIX + "result"] = truncated
at.run(timeout=40)
check(at)
assert any("Search stopped at its limit" in item.value for item in at.warning), "Truncated result was not visibly distinguished"
assert not any("covers your requested goals" in item.value for item in at.success), "Truncated fixture acquired an unqualified success message"
assert export(at)["result"]["plan"]["status"] == "truncated", "Export suppressed truncation"
assert result(at) == truncated, "Rendering mutated the planner result"
print("PASS: truncated-result presentation and export preserve the backend's declared limit")

click(at, "Reset task workspace")
assert at.session_state[PREFIX + "result"] is None, "Task reset retained a result"
assert at.session_state[PREFIX + "raw"] == {} and at.session_state[PREFIX + "answers"] == [], "Task reset retained submitted facts or answers"
assert at.session_state[PREFIX + "export_json"] is None, "Task reset retained a downloadable trace"
assert at.session_state.legacy_assessment_sentinel == {"retained": True}, "Task reset altered the separate assessment workspace"
print("PASS: complete task reset without altering the separate assessment state")
