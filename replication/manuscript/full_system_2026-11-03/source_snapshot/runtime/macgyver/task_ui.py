"""Streamlit interface for bounded, evidence-scoped resource planning.

All session keys are private to this tab. The renderer makes no network calls;
source links open only when the user follows them. Planner inputs are submitted
snapshots, and clarification answers accumulate in that snapshot.
"""
import copy
import json
import re
from urllib.parse import urlparse

import streamlit as st

PREFIX = "task_workbench_"


def _human(value):
    labels = {
        "at_least_5cm_and_enough_for_both_H_closures": "At least 5 cm wide; enough for both H-pattern closures",
        "ordinary_nonfragile": "Ordinary, nonfragile contents",
        "sturdy_undamaged": "Sturdy and undamaged",
        "disconnected_undamaged": "Disconnected and undamaged",
        "flat_smooth": "Flat and smooth",
        "needs_cleaning_and_drying": "Needs cleaning and drying",
    }
    if isinstance(value, str) and value in labels:
        return labels[value]
    return str(value).replace("_", " ").strip().capitalize()


def _number(value):
    return f"{float(value):g}" if isinstance(value, (int, float)) else str(value)


def _key(kind, task_id="", item_id=""):
    return PREFIX + "_".join(part for part in (kind, task_id, item_id) if part)


def _option_label(item):
    labels = item.get("option_labels", {})
    return lambda value: labels.get(value) or _human(value)


def _plain(text):
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _show_quotes(records, said=""):
    """The source's own words beside what the app says; only verified bindings qualify."""
    for record in records:
        source = record.get("source") or {}
        if record.get("qualified") and record.get("quote") and urlparse(source.get("url", "")).scheme == "https":
            if _plain(record["quote"]) in _plain(said):
                st.caption(f"Source: [{source.get('publisher', 'Source')}]({source['url']}), in its own words.")
            else:
                st.caption(f"[{source.get('publisher', 'Source')}]({source['url']}): “{record['quote']}”")


def _clear_result():
    for suffix, value in (("raw", {}), ("result", None), ("answers", []),
                          ("error", None), ("export_json", None)):
        st.session_state[PREFIX + suffix] = value


def _reset_task_session():
    # Keep unrelated assessment/feedback state completely untouched.
    for key in list(st.session_state):
        if key.startswith(PREFIX):
            del st.session_state[key]


def _change_task():
    _clear_result()
    for key in list(st.session_state):
        if key.startswith(PREFIX + "answer_"):
            del st.session_state[key]


def _execute(raw):
    st.session_state[PREFIX + "error"] = None
    try:
        result = st.session_state[PREFIX + "engine"].run(copy.deepcopy(raw))
        # The export contract excludes NaN, unserializable objects and hidden
        # engine state before presenting a result as downloadable evidence.
        json.dumps(result, allow_nan=False)
        st.session_state[PREFIX + "result"] = result
    except ValueError as error:
        st.session_state[PREFIX + "result"] = None
        st.session_state[PREFIX + "export_json"] = None
        st.session_state[PREFIX + "error"] = str(error)


def _accept_answer(task_id, query_id, fact_id, answer_key):
    raw = copy.deepcopy(st.session_state[PREFIX + "raw"])
    answer = st.session_state[answer_key]
    raw.setdefault("task_facts", {})[fact_id] = answer
    asked = raw.setdefault("asked_queries", [])
    if query_id not in asked:
        asked.append(query_id)
    st.session_state[PREFIX + "raw"] = raw
    st.session_state[PREFIX + "answers"].append({"query_id": query_id, "fact_id": fact_id, "value": answer})
    # A submit callback runs before widgets are rendered again, so updating the
    # corresponding intake widget here is legal and retains the answered fact.
    st.session_state[_key("fact", task_id, fact_id)] = answer
    _execute(raw)


def _open_workflow(task_id):
    st.session_state[PREFIX + "task_id"] = task_id
    _change_task()


def _resources_text(values, labels, have_it=()):
    """Only items the user declared; intermediate bookkeeping stays in the trace."""
    shown = [f"{labels[key]}" if key in have_it else f"{labels[key]}: {_number(value)}"
             for key, value in values.items() if key in labels]
    return "; ".join(shown)


def _readable_reason(reason, labels, steps):
    """Plain wording for a solver reason; intermediate bookkeeping names stay out of it."""
    prefix = "Insufficient remaining resources: "
    if reason.startswith(prefix):
        missing = [labels[key] for key in reason[len(prefix):].split(", ") if key in labels]
        return "You don't have: " + "; ".join(missing) if missing else "An earlier step has to happen first."
    named = {**labels, **steps}
    readable = re.sub(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", lambda match: named.get(match.group(), _human(match.group())), reason)
    return readable.replace("Unselected prerequisites:", "Requires prior steps:").replace("Not selected by the value/time/tie objective", "A different sequence better met the stated priorities and time budget.")


def _show_evidence(records):
    with st.expander("Sources, applicability & evidence"):
        st.caption("A verified source binding means the recorded identity, value, units and conditions match the cited fact. It does not prove the source true or confirm that your situation meets its conditions.")
        if not records:
            st.info("No source records are attached to this result.")
        for record in records:
            st.markdown(f"**{_human(record.get('subject', record.get('claim_id', 'Evidence')))} · {_human(record.get('property', 'claim'))}**")
            qualification = "Source binding verified" if record.get("qualified") else "Source binding not qualified"
            st.caption(f"{qualification} · {_human(record.get('status', 'unknown'))}")
            if "value" in record:
                value = record["value"]
                st.write(f"Recorded value: {_human(value) if isinstance(value, str) else value} · {record.get('unit') or 'unit not stated'}")
            if record.get("conditions"):
                st.write("Applies when: " + "; ".join(f"{_human(key)} = {_human(value)}" for key, value in record["conditions"].items()))
            for reason in record.get("reasons", []):
                st.warning(reason)
            source = record.get("source") or {}
            url = source.get("url", "")
            parsed = urlparse(url)
            if parsed.scheme == "https" and parsed.netloc:
                st.link_button(source.get("title", "Read source document"), url)
            if source.get("scope"):
                st.caption(source["scope"])
            if source.get("publisher") or source.get("retrieved_on"):
                st.caption(f"{source.get('publisher', 'Publisher not stated')} · retrieved {source.get('retrieved_on', 'date not stated')}")
            st.divider()


def _show_plan(result, definition, raw):
    solver = result.get("solver") or result.get("plan") or {}
    steps = result.get("steps", [])
    goals = result.get("goal_results", [])
    active_goals = [goal for goal in goals if goal.get("priority", 1) > 0]
    achieved = sum(bool(goal.get("achieved")) for goal in active_goals)
    truncated = solver.get("status") == "truncated" or solver.get("optimal") is False

    st.subheader("Your plan")
    if truncated:
        st.warning("Search stopped at its limit. This is the best feasible sequence found so far; a better sequence may exist.")
    elif not steps:
        st.warning("No action sequence was selected with the submitted facts, resources, time and priorities.")
    elif active_goals and achieved == len(active_goals):
        st.success("This sequence covers your requested goals with what you said you have.")
    else:
        st.warning("This is a partial plan. Some requested goals remain unmet; inspect the reasons below.")
    if not steps and definition.get("legacy") and result.get("decision_reason"):
        st.info(result["decision_reason"])
    elif not steps:
        st.info("With what you have and know so far, no step can be included. The list below says what is missing.")

    cols = st.columns(3)
    cols[0].metric("Goals covered", f"{achieved} / {len(active_goals)}")
    cols[1].metric("Planned time", f"{_number(solver.get('total_duration', 0))} min")
    cols[2].metric("Time available", f"{_number(raw.get('time_budget_minutes', 0))} min")
    st.caption("Durations, resource requirements and goal priorities are declared planning inputs. A complete search proves the best value only within this finite model; it does not prove physical success.")
    if truncated:
        lower = solver.get("total_value", solver.get("goal_value"))
        upper = solver.get("value_upper_bound")
        gap = solver.get("optimality_gap", solver.get("absolute_optimality_gap_bound"))
        st.write(f"Best goal value found: {_number(lower)}. Upper bound: {_number(upper)}. Remaining value gap bound: {_number(gap)}.")

    if goals:
        st.table([{"Goal": goal.get("name", _human(goal.get("id", "goal"))),
                   "Priority": _number(goal.get("priority", 0)),
                   "In sequence": "Yes" if goal.get("achieved") else "No"}
                  for goal in goals])

    labels = {item["id"]: item["label"] for item in definition.get("resources", [])}
    units = {item["id"]: item["unit"] for item in definition.get("resources", [])}
    have_it = {item["id"] for item in definition.get("resources", []) if item.get("input") == "have"}
    step_names = {item["id"]: item["name"] for item in definition.get("operators", [])}
    evidence_by_id = {item.get("claim_id"): item for item in result.get("evidence", [])}
    for index, step in enumerate(steps, 1):
        st.markdown(f"### {index} · {step.get('name', _human(step.get('id', 'step')))}")
        instruction = step.get("instruction", "")
        if isinstance(instruction, list):
            for line in instruction:
                st.write(line)
        else:
            st.write(instruction)
        basis = "time stated by the source" if step.get("duration_basis") == "source" else "planning estimate"
        st.caption(f"About {_number(step.get('duration', 0))} min ({basis})")
        uses = _resources_text({**step.get("consumes", {}), **step.get("tools", {})}, labels, have_it)
        if uses:
            st.write("Uses: " + uses)
        cited = [evidence_by_id[claim_id] for claim_id in step.get("evidence_claim_ids", []) if claim_id in evidence_by_id]
        if len(cited) > 2:
            with st.expander(f"The sources' own words ({len(cited)})"):
                _show_quotes(cited, instruction)
        else:
            _show_quotes(cited, instruction)

    remaining = solver.get("resources_remaining", {})
    consumed = dict(solver.get("resources_consumed") or {})
    if not consumed:
        for step in steps:
            for key, quantity in step.get("consumes", {}).items():
                consumed[key] = consumed.get(key, 0) + quantity
    counted = sorted(key for key in set(remaining) | set(consumed) if key in labels and key not in have_it)
    if counted:
        st.markdown("**Resource balance**")
        st.table([{"Resource": f"{labels[key]} ({units[key]})",
                   "Used": _number(consumed.get(key, 0)), "Remaining": _number(remaining.get(key, 0))}
                  for key in counted])

    unmet = result.get("unmet_steps", solver.get("unmet_steps", []))
    if unmet:
        with st.expander("Why other steps or goals were not selected", expanded=not steps or achieved < len(active_goals)):
            for item in unmet:
                st.markdown(f"**{item.get('name', _human(item.get('id', 'Unselected step')))}**")
                for reason in item.get("reasons", []):
                    if "needs_context" in reason:
                        st.write("Confirm the source's required application conditions before this step can be included.")
                    elif reason.startswith("Evidence "):
                        st.write("The evidence supporting this step needs review. Source details are available below and in the full trace.")
                    else:
                        st.write(_readable_reason(reason, labels, step_names))
            st.caption("These explanations apply at the returned plan state. An unselected alternative may require a different sequence, resource choice or time budget.")
    for assumption in result.get("assumptions", []):
        st.caption(f"Assumption: {assumption}")
    _show_evidence(result.get("evidence", []))


def _finder():
    from macgyver.problem_finder import ProblemFinder
    if PREFIX + "finder" not in st.session_state:
        st.session_state[PREFIX + "finder"] = ProblemFinder(st.session_state[PREFIX + "engine"])
    return st.session_state[PREFIX + "finder"]


def _show_card(card_id):
    st.session_state[PREFIX + "finder_result"] = {"status": "stop", "problem": "", "stops": [_finder().card(card_id)], "matches": []}


def _render_finder():
    """Danger buttons never depend on matching; stop cards come first; no match is reported plainly."""
    finder = _finder()
    st.subheader("In danger right now?")
    st.caption("Choose one to see what to do. You don't have to describe anything.")
    urgent = [(key, card["short"]) for key, card in finder.cards.items() if card.get("short")]
    columns = st.columns(2)
    for index, (key, label) in enumerate(urgent):
        columns[index % 2].button(label, key=PREFIX + "card_" + key, on_click=_show_card, args=(key,), use_container_width=True)
    # Filled after the form below, but drawn here so a card appears right under the buttons.
    cards = st.container()
    st.subheader("What's the problem?")
    st.write("Describe it in your own words. The app checks for danger words first, then looks for a workflow that fits.")
    with st.form(PREFIX + "finder_form"):
        problem = st.text_input("Your problem", key=PREFIX + "problem_text", max_chars=500,
                                placeholder="The power went out and I'm worried about the food in my fridge")
        looked_up = st.form_submit_button("Find what applies", use_container_width=True)
    if looked_up:
        st.session_state[PREFIX + "finder_result"] = finder.find(problem)
    found = st.session_state.get(PREFIX + "finder_result")
    if not found or found["status"] == "empty":
        return
    with cards:
        for card in found["stops"]:
            st.error(f"**{card['title']}.** {card['lead']}")
            for number, step in enumerate(card["steps"], 1):
                st.write(f"{number}. {step['text']}")
                if step["sources"]:
                    _show_quotes(step["sources"], step["text"])
                else:
                    st.caption("Written for this app, not quoted from an official source.")
        if found["stops"] and found["problem"]:
            st.caption("These cards come from keyword matching, so one may not fit your situation. If there is any chance it does, act on it first.")
    if found["matches"]:
        st.markdown("**If you are safe, these workflows may fit:**" if found["stops"] else "**These workflows may fit:**")
        for match in found["matches"]:
            st.button(f"{match['area']} · {match['name']}", key=PREFIX + "open_" + match["task_id"],
                      on_click=_open_workflow, args=(match["task_id"],), use_container_width=True)
            st.caption(match["description"])
    elif not found["stops"]:
        st.info("Nothing matched those words. Matching uses keywords and misses a lot of wording, so this does not mean the situation is safe. If anyone is in danger, call 911.")
        st.markdown("**Is one of these happening?**")
        columns = st.columns(2)
        for index, (key, label) in enumerate(urgent):
            columns[index % 2].button(label, key=PREFIX + "nomatch_card_" + key, on_click=_show_card, args=(key,), use_container_width=True)
        st.markdown("**Or choose a workflow by area:**")
        by_area = {}
        for task_id, definition in finder.workbench.definitions.items():
            by_area.setdefault(definition["area"], []).append((task_id, definition["name"]))
        for area, rows in by_area.items():
            with st.expander(area):
                for task_id, name in rows:
                    st.button(name, key=PREFIX + "nomatch_open_" + task_id, on_click=_open_workflow, args=(task_id,), use_container_width=True)


def render_task_workbench(default_task="package_task"):
    """Render inside a host Streamlit tab without taking over page settings."""
    from macgyver.tasks import TASK_DEFINITIONS, TaskWorkbench

    if PREFIX + "engine" not in st.session_state:
        st.session_state[PREFIX + "engine"] = TaskWorkbench()
    if PREFIX + "result" not in st.session_state:
        _clear_result()

    _render_finder()
    st.divider()
    st.subheader("Choose a workflow")
    st.write("Say what you actually have, answer the questions that change the plan, and get steps with the source's own words beside them.")
    st.caption("Runs in this tab · No model API calls · U.S. government and manufacturer sources")
    st.button("Reset task workspace", key=PREFIX + "reset", on_click=_reset_task_session)
    task_ids = list(TASK_DEFINITIONS)
    task_id = st.selectbox("Workflow", task_ids, index=task_ids.index(default_task),
                           format_func=lambda value: f"{TASK_DEFINITIONS[value]['area']} · {TASK_DEFINITIONS[value]['name']}",
                           key=PREFIX + "task_id", on_change=_change_task)
    definition = TASK_DEFINITIONS[task_id]
    st.write(definition["description"])
    st.info(definition["scope"])
    for caution in definition.get("cautions", []):
        st.warning(caution["text"])

    with st.form(_key("intake", task_id)):
        st.markdown("**What do you have?**")
        st.caption("Say only what you actually have right now. A reusable tool still has to be available when a step needs it.")
        resources = {}
        columns = st.columns(2)
        for index, item in enumerate(definition.get("resources", [])):
            column = columns[index % 2]
            if item.get("input") == "have":
                resources[item["id"]] = int(st.checkbox(item["label"], value=bool(item["default"]), key=_key("resource", task_id, item["id"])))
                continue
            discrete = type(item["default"]) is int and type(item["max"]) is int
            resources[item["id"]] = column.number_input(
                f"{item['label']} ({item['unit']})", min_value=0 if discrete else 0.0,
                max_value=int(item["max"]) if discrete else float(item["max"]),
                value=int(item["default"]) if discrete else float(item["default"]),
                step=1 if discrete else 1.0, key=_key("resource", task_id, item["id"]))
        time_budget = st.number_input("Time available (minutes)", min_value=0.0, max_value=10080.0,
                                      value=float(definition["default_time"]), step=1.0, format="%g", key=_key("time", task_id))
        st.markdown("**What do you know so far?**")
        st.caption("Leave anything you aren't sure of as it is. Do not perform a hazardous test to answer a question.")
        facts = {}
        for item in definition.get("facts", []):
            options = item["options"]
            default = "unknown" if "unknown" in options else item["default"]
            facts[item["id"]] = st.selectbox(item["label"], options, index=options.index(default),
                                             format_func=_option_label(item), key=_key("fact", task_id, item["id"]))
        priorities = {}
        goals = definition.get("goal_priorities", [])
        if len(goals) == 1 and not definition.get("legacy"):
            priorities[goals[0]["id"]] = float(goals[0]["default"])
        elif goals:
            def priority_inputs():
                st.caption("Relative priorities from 1 to 10 guide choices when resources or time are limited. A priority never relaxes a safety or applicability condition.")
                for item in goals:
                    priorities[item["id"]] = st.number_input(item["label"], min_value=1.0, max_value=10.0,
                                                             value=float(item["default"]), step=1.0, format="%g",
                                                             key=_key("priority", task_id, item["id"]))
            if len(goals) > 2:
                with st.expander("Change priorities (optional)"):
                    priority_inputs()
            else:
                st.markdown("**What matters most?**")
                priority_inputs()
        submitted = st.form_submit_button("Build task plan", type="primary", use_container_width=True)
    if submitted:
        _clear_result()
        raw = {"task_id": task_id, "resources": resources, "task_facts": facts,
               "time_budget_minutes": time_budget, "priorities": priorities, "asked_queries": []}
        st.session_state[PREFIX + "raw"] = copy.deepcopy(raw)
        _execute(raw)

    if st.session_state[PREFIX + "error"]:
        st.error("The task could not be planned: " + st.session_state[PREFIX + "error"])
    result = st.session_state[PREFIX + "result"]
    if result is None:
        return
    st.divider()
    st.caption("This result uses the last submitted inputs and recorded answers. After editing quantities, conditions or priorities, choose Build task plan to reassess.")
    answers = st.session_state[PREFIX + "answers"]
    if answers:
        facts_by_id = {item["id"]: item for item in definition.get("facts", [])}
        def answered(item):
            asked = facts_by_id.get(item.get("fact_id"), {})
            return f"{asked.get('label', _human(item.get('fact_id', item['query_id'])))}: {_option_label(asked)(item['value'])}"
        st.caption("Answers so far: " + " · ".join(answered(item) for item in answers))
    if result["type"] == "clarification":
        query = result["query"]
        st.subheader("A fact that changes the plan")
        st.info(query["question"])
        st.caption(query.get("why_it_matters", ""))
        analysis = result.get("question_analysis") or {}
        query_id = query["query_id"]
        fact_id = query["fact_id"]
        options = query["answer_options"]
        answer_key = _key("answer", task_id, query_id)
        asked_fact = next((item for item in definition.get("facts", []) if item["id"] == fact_id), {})
        with st.form(_key("clarification", task_id, query_id)):
            st.selectbox("Answer this task question", options, index=options.index("unknown") if "unknown" in options else 0,
                         format_func=_option_label(asked_fact), key=answer_key)
            st.form_submit_button("Use task answer and continue", type="primary", on_click=_accept_answer,
                                  args=(task_id, query_id, fact_id, answer_key))
        if analysis:
            with st.expander("Why this question was selected"):
                st.json(analysis)
    elif result["type"] == "blocked":
        st.error(result.get("message", result.get("reason", "This task is outside the permitted conditions.")))
        for reason in result.get("reasons", []):
            st.write(reason)
        _show_quotes(result.get("evidence", []))
    elif result["type"] == "plan":
        _show_plan(result, definition, st.session_state[PREFIX + "raw"])
    else:
        st.error("The planner returned an unsupported result type. No action sequence is presented.")

    export = {"schema_version": 1, "assessment_type": "constrained_task_plan",
              "inputs": st.session_state[PREFIX + "raw"], "clarifications": answers, "result": result}
    serialized = json.dumps(export, indent=2, ensure_ascii=False, allow_nan=False)
    st.session_state[PREFIX + "export_json"] = serialized
    st.download_button("Download task plan JSON", serialized, file_name=f"macgyver-{task_id}-plan.json",
                       mime="application/json", key=PREFIX + "download")
    with st.expander("Full task trace"):
        st.json(export)
        st.caption("The trace includes submitted resources, answers, the sequence, evidence references and dependency snapshot. Review it before sharing.")
