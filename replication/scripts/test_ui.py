"""Native regressions for the evidence-admitted material boundary.

Practical task questions, allocation, source bindings and downloads are tested
separately by test_task_ui.py using the actual source-scoped task engine.
"""
import json
import sys
from pathlib import Path
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def label(items, name):
    return next(item for item in items if item.label == name)


def check(at):
    assert not at.exception, f"UI exception: {[item.value for item in at.exception]}"


def click(at, name):
    label(at.button, name).click().run(timeout=20)
    check(at)


def audit(at):
    for element in at.json:
        data = json.loads(element.value)
        if isinstance(data, dict) and 'app_version' in data and 'recorded_outcome' in data:
            return data
    raise AssertionError('Assessment audit JSON is missing')


at = AppTest.from_file(str(ROOT / 'app.py')).run(timeout=20)
check(at)
label(at.selectbox, 'Try a worked example').select('Cool water leak · clarify first').run()
click(at, 'Assess situation')
result = at.session_state.result
assert result['type'] == 'clarification', 'Unknown pressure changes an admitted repair and must be asked'
label(at.selectbox, 'Try a worked example').select('Cold campsite · available materials').run()
click(at, 'Assess situation')
result = at.session_state.result
assert result['type'] == 'decision', 'Cold campsite assessment did not reach a decision'
assert result['decision']['recommended_plan']['option_id'] == 'improvised_insulation', 'Sourced items did not admit the reviewed template'
assert result['evidence']['assumed_count'] > 0, 'UI hid unqualified generic material properties'
assert all(row['mode'] == 'exact_min_cost' for row in result['matching']), 'UI uses the old greedy default'
assert audit(at)['result']['knowledge_admission']['status'] == 'evidence_based_admission', 'Export hid the evidence boundary'
click(at, 'Record outcome')
assert audit(at)['recorded_outcome']['outcome'] == 'not_attempted', 'Export discarded unattempted feedback'
before = json.dumps(at.session_state.pipeline.meta.adaptive, sort_keys=True)
click(at, 'Record outcome')
assert at.session_state.feedback_status == 'already_processed', 'UI accepted duplicate feedback'
assert before == json.dumps(at.session_state.pipeline.meta.adaptive, sort_keys=True), 'Unattempted feedback changed learning'
print('PASS: evidence admission, exact-match audit, explicit assumptions and idempotent unattempted feedback')

label(at.selectbox, 'Try a worked example').select('Gas smell · safety block').run()
click(at, 'Assess situation')
assert at.session_state.result['type'] == 'blocked', 'Gas hazard was not blocked'
assert not any(button.label == 'Record outcome' for button in at.button), 'Blocked hazard offers feedback learning'
assert not at.table, 'Blocked hazard displays ranking tables'
print('PASS: gas block and no actionable or learning surface')

label(at.selectbox, 'Try a worked example').select('Empty inventory · inspect the gaps').run()
click(at, 'Assess situation')
assert at.session_state.result['decision']['recommended_plan']['fallback'], 'Empty inventory produces a material-use instruction'
assert at.session_state.result['decision']['gap_analysis'], 'Missing-capability gaps disappeared'
click(at, 'Reset session')
assert at.session_state.result is None, 'Reset retained the material assessment'
assert at.session_state.pipeline.meta.cms.get_high_size() == 0, 'Reset retained material feedback'
assert at.session_state['task_workbench_result'] is None, 'Global reset retained the separate task plan'
print('PASS: gap visibility and full workspace reset')

label(at.selectbox, 'Try a worked example').select('Cold campsite · available materials').run()
click(at, 'Assess situation')
assert at.session_state.result['decision']['recommended_plan']['option_id'] == 'improvised_insulation', 'Cold template lost its evidence admission'
label(at.multiselect, 'Observed hazards').select('gas')
click(at, 'Assess situation')
assert at.session_state.result['type'] == 'blocked', 'Explicit gas hazard failed to override the selected domain'
print('PASS: cold-template admission and cross-domain hazard override')
