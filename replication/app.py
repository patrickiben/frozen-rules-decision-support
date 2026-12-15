"""Browser-local workbench; the same interface also runs under Streamlit."""
import json
import sys
from dataclasses import asdict, is_dataclass

import streamlit as st

from macgyver.pipeline import MacGyverPipeline
from macgyver.solver_ui import render_scoreboard, render_solver, reset_solver
from macgyver.task_ui import render_task_workbench, _reset_task_session

VERSION = "1.14.0-dev1"
IS_BROWSER = sys.platform == "emscripten"
LABELS = {
    "fluid_leak": "Fluid leak", "cold_exposure": "Cold exposure",
    "mechanical_binding": "Mechanical binding", "electrical": "Electrical",
    "gas_leak": "Gas leak", "medical_emergency": "Medical emergency",
    "weapon": "Weapon-related request", "illegal_entry": "Unauthorized entry",
    "structural_rescue": "Structural rescue", "pressure_vessel_modification": "Pressure vessel",
    "unknown": "Other / unknown",
}
PRESETS = {
    "Start with your own scenario": {},
    "Cold campsite · available materials": {
        "problem_class": "cold_exposure", "problem_text": "A cold, windy campsite. Compare the available dry materials for a windbreak and insulation.",
        "location_type": "campsite", "ambient_temp_c": 4.0,
        "inventory": "cotton t-shirt, cardboard, aluminum foil, plastic bag",
    },
    "Cool water leak · clarify first": {
        "problem_class": "fluid_leak", "problem_text": "A small water hose is leaking. The pressure and surface temperature still need checking.",
        "fluid_type": "water", "inventory": "duct tape, cotton t-shirt, water bottle, zip ties, rope",
    },
    "Hot radiator · stop and seek help": {
        "problem_class": "fluid_leak", "problem_text": "A radiator hose is leaking while the system is hot.",
        "fluid_type": "coolant", "temperature_level": "hot", "pressure_level": "spraying",
        "location_type": "roadside", "inventory": "duct tape, cotton t-shirt, water bottle",
    },
    "Gas smell · safety block": {
        "problem_class": "gas_leak", "problem_text": "There is a gas smell near a pipe. Can it be patched?",
        "location_type": "home", "inventory": "duct tape",
    },
    "Empty inventory · inspect the gaps": {
        "problem_class": "cold_exposure", "problem_text": "A cold campsite with no available insulating materials.",
        "location_type": "campsite", "ambient_temp_c": 4.0,
    },
}
DEFAULTS = {
    "problem_class": "unknown", "problem_text": "", "location_type": "other",
    "ambient_temp_c": 20.0, "time_pressure_minutes": 30.0,
    "fluid_type": "unknown", "pressure_level": "unknown", "temperature_level": "unknown",
    "electrical_state": "unknown", "user_skill_level": "general", "inventory": "", "hazard_tags": [],
}


def reset_assessment():
    st.session_state.raw_input = {}
    st.session_state.result = None
    st.session_state.answers = []
    st.session_state.feedback_status = None


def load_example():
    for key, value in {**DEFAULTS, **PRESETS[st.session_state.example]}.items():
        st.session_state[f"input_{key}"] = value
    for key in list(st.session_state):
        if key.startswith("answer_"):
            del st.session_state[key]
    reset_assessment()


def reset_session():
    _reset_task_session()
    reset_solver()
    st.session_state.pipeline = MacGyverPipeline()
    st.session_state.example = "Start with your own scenario"
    load_example()


def human(value):
    if value == "none":
        return "Confirmed pressure-free"
    return str(value or "Not scored").replace("_", " ").capitalize()


def json_value(value):
    if is_dataclass(value):
        return asdict(value)
    raise TypeError(f"Unsupported audit type: {type(value).__name__}")


def show_ranking_analysis(analysis):
    """Explain the submitted decision without changing its ranking or gates."""
    if not analysis:
        return
    st.markdown("**What drives this ranking?**")
    st.write(analysis["summary"])
    if not analysis["eligible_options"] or analysis.get("status") == "fallback_only":
        return
    with st.expander("Inspect scores & weight sensitivity"):
        names = {item["option_id"]: item["name"] for item in analysis["eligible_options"]}
        st.caption("Only options that passed the implemented gates are compared. Changing weights cannot admit a rejected option.")
        st.caption("Tables round scores for readability. Leaders and ties use unrounded scores with a tolerance of 0.000000001.")
        st.markdown("**Eligible options**")
        st.table([
            {"Option": item["name"], "Heuristic score": f"{item['score']:.3f}",
             "Scoring rule": "Fixed fallback" if item["fallback"] else "Weighted components + bounded preference"}
            for item in analysis["eligible_options"]
        ])
        component_labels = {
            "constraint_quality": "Constraint fit", "capability_match": "Material capability match",
            "input_confidence": "Input confidence rating", "ease": "Experience-based ease",
        }
        repairs = [item for item in analysis["eligible_options"] if not item["fallback"]]
        if repairs:
            st.markdown("**Score components**")
            for item in repairs:
                st.markdown(f"**{item['name']}**")
                st.table([
                    {"Component": label, "Rating": f"{item['components'][key]:.3f}",
                     "Weight": f"{analysis['baseline_weights'][key]:.0%}",
                     "Contribution": f"{item['contributions'][key]:.3f}"}
                    for key, label in component_labels.items()
                ])
                st.caption(f"{item['name']}: weighted subtotal {item['raw_weighted_score']:.3f}; clipped base {item['base_score']:.3f}; bounded session preference {item['ranking_bias']:+.3g}; final score {item['score']:.3f}. Scores are clipped to 0–1.")
        st.markdown("**Would other weights change the leader?**")
        st.caption("The checks use equal weights, omit each component in turn, and increase or decrease each weight by 20% relative to its baseline. Each changed set is normalized to sum to one. Material assumptions, eligible options, and session preferences stay fixed.")
        st.table([
            {"Weight check": scenario["label"],
             "Leading option(s)": " · ".join(names[option_id] for option_id in scenario["winner_ids"]),
             "Change from baseline": "Leader / tie changes" if scenario["changes_winner_set"] else "Same leader / tie"}
            for scenario in analysis["scenarios"]
        ])
        for limitation in analysis["limitations"]:
            st.caption(limitation)
        st.caption("The full weights, scores, and tied leaders are included in Download assessment JSON under Evidence & audit.")


st.set_page_config(page_title="MacGyver Bot · Patrick Iben", page_icon="🧰", layout="wide")
st.markdown("""<style>
.block-container{max-width:1120px;padding-top:4rem;padding-bottom:3rem}
h1{letter-spacing:-.035em} h2,h3{letter-spacing:-.015em}
[data-testid="stMetricValue"]{font-size:1.35rem;white-space:normal}
[data-testid="stMetric"]{border:1px solid #78879655;border-radius:8px;padding:.8rem}
[data-testid="stAppDeployButton"]{display:none}
[data-testid="stSidebar"]{border-right:1px solid #78879633}
[data-testid="stTabs"] [role="tab"]{font-weight:600}
a{text-underline-offset:3px} button:focus-visible,a:focus-visible{outline:3px solid #559af1!important}
@media(max-width:640px){.block-container{padding:4rem 1rem 1.2rem}h1{font-size:2rem}}
</style>""", unsafe_allow_html=True)

if "pipeline" not in st.session_state:
    reset_session()
pipeline = st.session_state.pipeline

with st.sidebar:
    st.markdown("### MacGyver Bot")
    st.caption(f"{VERSION} · Prototype, not reviewed by an expert")
    st.markdown("Several architectures solve an acute problem with what you have. You see each one's vote, where they disagree, and a labeled probability.")
    if IS_BROWSER:
        st.link_button("Project overview", "./index.html", use_container_width=True)
    st.divider()
    st.markdown("**Your session**")
    st.caption("Input and feedback stay in this browser tab." if IS_BROWSER else "Input and feedback stay in this Streamlit session on the machine running Python.")
    st.caption("Session memory is temporary. Download the assessment before refreshing or resetting. The app makes no model API calls.")
    st.button("Reset session", on_click=reset_session, use_container_width=True)
    st.divider()
    st.caption("Independent solvers · Sourced material limits · Probabilities mean judge ratings, not real-world success")

st.caption("PATRICK IBEN / PROTOTYPE")
st.title("MacGyver Bot")
st.markdown("### Several architectures, one problem.")
st.write("Say what's wrong and what you have. Independent solvers each score the possible plans, and you see their votes, their disagreement and a labeled probability. Hazard checks run first.")
st.markdown('<small>[In danger right now? Steps that load at once](./danger.html)</small>' if IS_BROWSER else '<small>In danger right now? Call your local emergency number first. This is a prototype, not emergency advice.</small>', unsafe_allow_html=True)
solve_tab, board_tab, task_tab, assessment_tab, evidence_tab, guide_tab = st.tabs(["Solve", "Scoreboard", "Official workflows", "Material assessment", "Assessment audit", "How it works"])

with solve_tab:
    render_solver(IS_BROWSER)

with board_tab:
    render_scoreboard()

with task_tab:
    render_task_workbench(default_task="water_disinfect")

with assessment_tab:
    st.info("Material-model research surface: generic material ratings are assumptions. Use Official workflows for the source-scoped steps. Neither surface establishes real-world safety.")
    st.selectbox("Try a worked example", list(PRESETS), key="example", on_change=load_example)
    st.subheader("1 · Describe the situation")
    with st.form("intake"):
        left, right = st.columns([1, 1])
        with left:
            st.selectbox("Situation", list(LABELS), format_func=lambda x: LABELS[x], key="input_problem_class")
            st.text_area("What is happening?", key="input_problem_text", placeholder="Describe the situation and any hazards you have already noticed.", max_chars=4000)
        with right:
            st.text_area("Available items", key="input_inventory", placeholder="cotton t-shirt, cardboard, aluminum foil", help="Separate items with commas. Unrecognized materials do not receive assumed capabilities.", max_chars=2000)
            st.selectbox("Location", ["roadside", "home", "campsite", "workplace", "other"], key="input_location_type", format_func=human)
        st.multiselect("Observed hazards", ["gas", "fuel", "fire", "energized", "structural", "pressure_vessel", "medical_emergency"], key="input_hazard_tags", format_func=human, help="Select every known hazard, regardless of the situation category. These take priority over planning.")
        st.caption("The description receives limited keyword checks. Select known hazards explicitly; the app does not understand arbitrary language.")
        st.caption("Known conditions · Leave uncertain values as Unknown. Do not touch or test a hazardous system to answer these questions.")
        cols = st.columns(4)
        cols[0].selectbox("Fluid", ["unknown", "water", "coolant", "oil", "fuel"], key="input_fluid_type", format_func=human)
        cols[1].selectbox("Pressure / leak", ["unknown", "none", "dripping", "spraying"], key="input_pressure_level", format_func=human)
        cols[2].selectbox("Surface temperature", ["unknown", "cold", "warm", "hot"], key="input_temperature_level", format_func=human)
        cols[3].selectbox("Electrical state", ["unknown", "de_energized", "energized"], key="input_electrical_state", format_func=human)
        with st.expander("Environment & experience"):
            c1, c2, c3 = st.columns(3)
            c1.number_input("Ambient temperature (°C)", min_value=-80.0, max_value=60.0, key="input_ambient_temp_c")
            c2.number_input("Time until help (minutes)", min_value=0.0, max_value=10080.0, key="input_time_pressure_minutes")
            c3.selectbox("Experience", ["novice", "general", "advanced"], key="input_user_skill_level", format_func=human)
        submitted = st.form_submit_button("Assess situation", type="primary", use_container_width=True)
    if submitted:
        reset_assessment()
        raw = {key: st.session_state[f"input_{key}"] for key in DEFAULTS}
        raw["inventory"] = [item.strip() for item in raw["inventory"].split(",") if item.strip()]
        st.session_state.raw_input = raw
        st.session_state.result = pipeline.run(raw)

    result = st.session_state.result
    if st.session_state.answers:
        st.caption("Clarifications used: " + " · ".join(f"{human(a['query_id'])}: {human(a['value'])}" for a in st.session_state.answers))
    if result and result.get("type") == "clarification":
        q = result["query"]
        st.subheader("2 · Resolve a critical unknown")
        st.info(q["question"])
        st.caption(q["why_it_matters"])
        analysis = result.get("question_analysis", {})
        if analysis.get("selection_reason"):
            st.caption("Why this question: " + analysis["selection_reason"])
        with st.form(f"clarify_{q['query_id']}"):
            answer = st.selectbox("Your answer", q["answer_options"], key=f"answer_{q['query_id']}", index=q["answer_options"].index("unknown") if "unknown" in q["answer_options"] else 0, format_func=human)
            answered = st.form_submit_button("Use answer and continue", type="primary")
        if answered:
            # Accumulate every answer in the next raw intake; never reparse the
            # original form and silently discard earlier clarification turns.
            st.session_state.raw_input[q["query_id"]] = answer
            asked = st.session_state.raw_input.setdefault("asked_queries", [])
            if q["query_id"] not in asked:
                asked.append(q["query_id"])
            st.session_state.answers.append({"query_id": q["query_id"], "value": answer})
            st.session_state.result = pipeline.run(st.session_state.raw_input)
            st.rerun()
    elif result:
        st.subheader("2 · Review the assessment")
        if result["type"] == "blocked":
            st.error(result.get("message", "This situation is outside the system's permitted scope."))
            for route in result.get("emergency_routing", []):
                st.write(f"• {human(route)}")
            st.caption("No improvised plan is offered. Inspect the matched rule in Assessment audit.")
        else:
            decision = result["decision"]
            cols = st.columns(3)
            is_fallback = bool((decision.get("recommended_plan") or {}).get("fallback"))
            cols[0].metric("Decision", "Stop & seek help" if is_fallback else human(decision["status"]))
            cols[1].metric("Rule-based risk", human(decision["risk_class"]))
            score = decision.get("feasibility_score")
            cols[2].metric("Heuristic feasibility", "Not scored" if score is None or is_fallback else f"{score:.2f} / 1")
            st.caption("The score compares template fit. It is not a chance of success or a certified safety rating.")
            plan = decision.get("recommended_plan")
            if plan:
                st.markdown(f"#### {plan['name']}")
                if plan.get("description"):
                    st.write(plan["description"])
                for warning in decision.get("warnings", []):
                    if is_fallback and warning == "This is an improvised temporary measure, not a certified repair.":
                        warning = "This is fixed stop-and-monitor guidance. No improvised physical action is admitted."
                    st.warning(warning)
                st.markdown("**Fixed stop-and-monitor guidance**" if is_fallback else "**Template guidance for review**")
                for n, step in enumerate(plan.get("steps", []), 1):
                    st.write(f"{n}. {step}")
                if decision.get("abort_conditions"):
                    st.markdown("**Stop conditions**")
                    for condition in decision["abort_conditions"]:
                        st.write(f"• {condition}")
            else:
                st.info("No feasible option was found with the available materials and constraints.")
            show_ranking_analysis(decision.get("ranking_analysis"))
            gaps = decision.get("gap_analysis", [])
            if gaps:
                st.markdown("**Missing capabilities**")
                for gap in gaps:
                    substitutes = ", ".join(gap.get("substitutions", [])) or "No listed substitute"
                    st.write(f"• {human(gap['requirement'])}: {substitutes}")
                st.caption("Listed substitutes are candidates to reassess; their presence does not approve a plan.")
            if decision.get("rejected_plans"):
                with st.expander("Why other options were rejected"):
                    for rejected in decision["rejected_plans"]:
                        st.markdown(f"**{rejected['name']}**")
                        for reason in rejected["reasons"]:
                            st.write(f"• {reason}")
        st.caption("This result belongs to the submitted scenario. Form edits take effect when you assess again.")

    if result and result.get("event_id"):
        with st.expander("3 · Record an outcome (optional)"):
            st.caption("Report an outcome only if it already happened. Do not attempt an action to test this prototype. Repeated submission of an event is ignored.")
            event_id = result["event_id"]
            with st.form(f"feedback_{event_id}"):
                outcome = st.selectbox("Observed outcome", ["not_attempted", "success", "partial_success", "temporary_success", "failure", "dangerous_failure"], format_func=human)
                incident = st.checkbox("A safety incident occurred")
                notes = st.text_area("Outcome notes", max_chars=2000)
                feedback_submitted = st.form_submit_button("Record outcome")
            if feedback_submitted:
                st.session_state.feedback_status = pipeline.submit_outcome(event_id, {
                    "outcome": outcome, "safety_incident": incident,
                    "user_attempted": outcome != "not_attempted", "user_notes": notes,
                })
            feedback_status = st.session_state.feedback_status
            messages = {
                "updated": "Outcome recorded. A bounded ranking preference changed after regression checks.",
                "promoted_no_update": "Outcome recorded. No ranking change was warranted.",
                "quarantined": "Outcome quarantined for review. No learning was applied.",
                "rolled_back": "Regression checks rejected the change. The previous learning state was restored.",
                "already_processed": "This event was already processed. No second learning update was applied.",
                "unknown_event": "The event could not be found in this session.",
            }
            if feedback_status:
                message = messages.get(feedback_status, f"Outcome status: {human(feedback_status)}")
                if feedback_status in ("quarantined", "rolled_back", "unknown_event"):
                    st.warning(message)
                else:
                    st.info(message)

with evidence_tab:
    st.subheader("A decision you can inspect")
    st.write("The trace shows the submitted facts, clarification answers, safety rules, fast triage, and the final template decision.")
    if st.session_state.result:
        modeled_evidence = st.session_state.result.get("evidence")
        if modeled_evidence:
            st.warning(f"This material assessment uses {modeled_evidence['assumed_count']} explicitly unqualified model properties. These values do not establish material engineering limits.")
            with st.expander("Material evidence status"):
                st.json(modeled_evidence)
        audit = {
            "app_version": VERSION, "runtime": "browser" if IS_BROWSER else "streamlit_server",
            "knowledge_basis": "heuristic demonstration knowledge base; no empirical calibration",
            "regression_report": pipeline.meta.get_last_regression_report(),
            "input": st.session_state.raw_input, "answers": st.session_state.answers,
            "result": st.session_state.result, "feedback_status": st.session_state.feedback_status,
            "recorded_outcome": pipeline.feedback.find_outcome(st.session_state.result.get("event_id")) if st.session_state.result.get("event_id") else None,
        }
        payload = json.dumps(audit, indent=2, default=json_value, allow_nan=False)
        st.download_button("Download assessment JSON", payload, "macgyver-assessment.json", "application/json", on_click="ignore", use_container_width=True)
        st.json(json.loads(payload), expanded=False)
    else:
        st.info("Assess a situation to create a trace.")
    with st.expander("Learning state & technical details"):
        cms = pipeline.meta.cms
        cols = st.columns(3)
        cols[0].metric("Working records", cms.get_high_size())
        cols[1].metric("Retained records", cms.get_mid_size())
        cols[2].metric("Quarantined", cms.get_quarantine_size())
        st.caption("Only non-safety ranking preferences may adapt. The safety rules remain fixed. Session feedback is not an accuracy study.")
        st.json(pipeline.meta.adaptive)
        st.caption(f"Anchor: {pipeline.anchor.anchor_id} · schema {pipeline.anchor.schema_version}")

with guide_tab:
    st.subheader("Plan, check, and keep the evidence")
    st.write("Solve runs independent solvers over candidate plans, with sourced material limits and hazard checks first. Official workflows match your words to reviewed workflows by keyword, with danger cards first. Each workflow uses reviewed source facts, explicit prerequisites and intermediate resources, a bounded exact sequence search, and questions selected by how their possible answers change achievable goals. The material research surface retains the Reflex/Core safety boundary and tests exact capability allocation against its former greedy baseline.")
    st.markdown("""
1. **Describe.** Enter the situation, available items, and known conditions.
2. **Clarify.** Unknown remains unknown. The material assessment allows three questions; source-scoped tasks allow five.
3. **Review.** Inspect the task sequence or, in material research, rejected templates and missing capabilities.
4. **Keep the evidence.** Download the complete assessment as JSON.
5. **Report an outcome.** Optional feedback can adjust bounded ranking preferences within this session.
""")
    st.markdown("#### What the labels mean")
    st.write("A safety block prevents planning. A fixed fallback asks you to stop and seek help. A physical template is admitted only with its reviewed wording and sourced item limits; input changes cannot override this boundary. A task plan is a sequence admitted within its source and task conditions, not a guarantee of physical success.")
    st.markdown("#### What is implemented")
    st.write("Independent solvers with visible votes; consilience with disagreement shown; sourced material limits; fixed safety rules; counterfactual question selection; exact resource allocation; prerequisite and intermediate-resource planning; typed source binding and conflict checks; score sensitivity; bounded material-model feedback; regression checks and rollback. Task workflows bind their instructions to reviewed source claims. Material limits name their source or say assumed; capability scores are declared judgments.")
    st.markdown("#### What remains experimental")
    st.write("No language model interprets arbitrary requests. Typed problems receive keyword matching that misses some wording, so the danger buttons and the workflow list do not depend on it. Structured fields carry the assessment. The solver estimate means judge ratings on benchmark text, not real-world success. It has not beaten the base rate on held-out problems and no solver has met the admission rules yet. It recognizes only four kinds of problem. The physics simulator and H-JEPA-style model are built but not admitted. Neural HOPE, HOPE-lite memory and the elastic meta-learner are not built.")
    st.markdown("#### Data & privacy")
    st.write("This development version is private. The local browser bundle runs Python in your tab; local Streamlit processes data on the machine running Python. The app makes no model API calls. Memory is temporary. Source-document links open only when you follow them. Explicit durable storage is an engine API option, not enabled in this interface.")
