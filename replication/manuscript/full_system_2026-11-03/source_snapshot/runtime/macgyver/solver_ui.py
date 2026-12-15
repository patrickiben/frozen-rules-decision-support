"""The solver surface: a free-text problem and items, then ranked plans with every architecture's vote."""
import json
from pathlib import Path

import streamlit as st

from macgyver.solvers.engine import Engine

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = {
    "Start with your own problem": ("", ""),
    "Split radiator hose in a 40°C desert": ("A split radiator hose in a 40°C desert.", "duct tape, chewing gum, cotton sock, water bottle"),
    "Cold campsite": ("A cold, windy campsite at 4°C and I need to stay warm tonight.", "cotton t-shirt, cardboard, aluminum foil, plastic bag"),
    "Snapped backpack strap": ("My backpack strap snapped on the trail.", "zip tie, duct tape, shoelace"),
    "Keys behind a cabinet (no sourced items)": ("I dropped my keys behind a heavy cabinet and need to reach them.", "chopstick, balloon, magnet"),
    "Laptop won't turn on (no supported plan)": ("My laptop won't turn on.", "duct tape, paperclip"),
    "Gas smell": ("I smell gas near the stove. Can I patch the pipe?", "duct tape"),
}


def _state():
    st.session_state.setdefault("solver_answers", {})
    st.session_state.setdefault("solver_result", None)
    st.session_state.setdefault("solver_problem", "")
    st.session_state.setdefault("solver_have", "")


def _engine():
    if "solver_engine" not in st.session_state:
        st.session_state.solver_engine = Engine()
    return st.session_state.solver_engine


def _load_example():
    problem, have = EXAMPLES[st.session_state.solver_example]
    st.session_state.solver_problem, st.session_state.solver_have = problem, have
    st.session_state.solver_answers, st.session_state.solver_result = {}, None


def _solve():
    st.session_state.solver_result = _engine().solve(st.session_state.solver_problem, st.session_state.solver_have, st.session_state.solver_answers)


def _submit():
    st.session_state.solver_answers = {}
    _solve()


def _answer(question_id, key):
    st.session_state.solver_answers[question_id] = st.session_state[key]
    _solve()


def reset_solver():
    for key in ("solver_answers", "solver_result", "solver_problem", "solver_have"):
        st.session_state.pop(key, None)
    st.session_state.pop("solver_example", None)


def _rounded(value):
    return "abstains" if value is None else f"about {value}%"


def _stop(result):
    st.error(f"**Stop. {result['reason']}**")
    for card in result.get("cards", []):
        with st.container(border=True):
            st.markdown(f"**{card['title']}**")
            st.write(card["lead"])
            for step in card["steps"]:
                st.markdown(f"- {step['text']}")
    st.caption("Hazard checks run first and no solver can override them.")


def _question(question, heading):
    if not question:
        return
    with st.container(border=True):
        st.markdown(f"**{heading}**")
        st.write(question["question"])
        st.caption(question["why"])
        key = f"solver_q_{question['id']}"
        st.radio("Your answer", list(question["options"]), key=key, horizontal=True, label_visibility="collapsed")
        st.button("Answer", key=f"solver_btn_{question['id']}", on_click=_answer, args=(question["id"], key))
        if question.get("kind") == "value":
            st.caption(f"Expected value of asking {question['value']:.3f}; priors are {question['priors']}. Disagreement between solvers feeds this choice.")


def _evidence(record):
    if not record:
        return
    limit = f"about {record['limit_c']} °C ± {record['uncertainty_c']}"
    if record["status"] == "assumed":
        st.markdown(f"- **{record['display']}**: assumed {limit}. {record['note']}")
        return
    copy = f" {record['copy_note']}" if record.get("copy_note") else ""
    st.markdown(f"- **{record['display']}**: {limit}, inferred from {record['product']}. "
                f"[{record['publisher']}]({record['url']}): “{record['quote']}” ({record['locator']}, read {record['retrieved_on']}).{copy}")


def _physical(result):
    """The simulator's own question, shown apart from the judge-rating estimate."""
    if not result:
        return
    standing = "counted in the order" if result["admitted"] else "shown, not admitted"
    st.markdown(f"**Physics simulator** · {standing}")
    shares = "; ".join(f"{name}, about {value}%" for name, value in result["rounded"].items())
    st.markdown(f"- Share of simulated worlds where it holds: {shares}.")
    if result.get("main_failure"):
        st.markdown(f"- Most common failure: {result['main_failure']}")
    st.markdown(f"- About {5 * round(result['assumed_share'] * 20)}% of this plan's item values are assumed. These are shares of a model's worlds, not real-world rates.")
    hjepa = result["hjepa"]
    value = "abstains" if hjepa["rounded"] is None else f"about {hjepa['rounded']}%"
    st.markdown(f"- **H-JEPA-style world model**: {value} · {'counted' if hjepa['admitted'] else 'shown, not admitted'}. {hjepa['reason']}")


def _plan(plan, rank, evidence):
    with st.container(border=True):
        heading = f"**{rank}. {plan['name']}**"
        st.markdown(heading)
        left, right, third = st.columns(3)
        left.metric("Provisional estimate", f"about {plan['estimate_low']} to {plan['estimate_rounded']}%" if plan.get("estimate_low") is not None else _rounded(plan["estimate_rounded"]))
        right.metric("Solvers counted", f"{plan['lines']}")
        third.metric("Disagreement", "n/a" if plan["disagreement"] is None else f"{plan['disagreement']:.2f}")
        if plan.get("note"):
            st.caption(plan["note"])
        st.caption(f"Serves {len(plan['subgoals_served'])} of {len(plan['subgoals'])} subgoals. Using: " + ", ".join(f"{d.replace('_', ' ')}: {i}" for d, i in plan["roles"].items()) + ".")
        st.caption(f"{plan['source']} · sourced items: {', '.join(plan['sourced_items']) or 'none'} · assumed: {', '.join(plan['assumed_items']) or 'none'}")
        if plan["rests_on_assumptions"]:
            st.warning("This plan's estimate rests on assumptions: none of its items has a sourced limit.")
        for number, step in enumerate(plan["steps"], 1):
            st.markdown(f"{number}. {step}")
        st.markdown("**Each architecture's vote**")
        for key, vote in plan["votes"].items():
            standing = "counted" if vote["admitted"] else "shown, not admitted"
            st.markdown(f"- **{vote['label']}**: {_rounded(vote['rounded'])} · {standing}. {vote['reason']}")
        _physical(plan.get("physical"))
        st.markdown("**Stop if**")
        for condition in plan["abort_conditions"]:
            st.markdown(f"- {condition}")
        with st.expander("Sourced limits for this plan"):
            for item in plan["items"]:
                if item in evidence:
                    _evidence(evidence[item])
                else:
                    st.markdown(f"- **{item}**: no limit record; treated as assumed.")


def _honesty():
    path = ROOT / "knowledge" / "scoreboard.json"
    if not path.exists():
        return "This estimate has not been scored on held-out data yet."
    head = json.loads(path.read_text(encoding="utf-8"))["headline"]
    gain = head["brier_gain"]
    return (f"On held-out benchmark problems this estimate scored Brier {head['consilience_brier']:.3f}; always stating the base rate scored {head['majority_brier']:.3f}. "
            f"The paired difference is {gain['diff']:+.4f} (95% CI {gain['low']:+.4f} to {gain['high']:+.4f}), so treat it as a rough signal. Your plan's wording differs from the benchmark's too.")


def _plans(result):
    if result.get("assumption_warning"):
        st.warning(result["assumption_warning"])
    if result["plans"]:
        st.info(result["meaning"])
        st.caption(_honesty())
    if result["plans"] and result["plans"][0]["provisional"]:
        st.caption("No solver has earned admission yet, so this combination is provisional and uses all available lines.")
    if result["plans"]:
        st.caption(result["order_note"])
    for rank, plan in enumerate(result["plans"][:3], 1):
        _plan(plan, rank, result["evidence"])
    if not result["plans"]:
        st.warning(result.get("no_plan_reason") or "No supported plan with these items.")
    if result.get("similar_cases"):
        st.markdown("**Similar solved cases (not plans, and no estimate)**")
        st.caption("From the benchmark, on other problems. Judges rated these workable there. Local Max tier only.")
        for case in result["similar_cases"]:
            with st.container(border=True):
                st.markdown(f"**Their problem:** {case['problem']}")
                st.markdown(f"**What was proposed:** {case['solution'].replace('<br>', ' ')}")
    if result.get("rejected_items"):
        st.markdown("**Rejected on material limits**")
        for row in result["rejected_items"]:
            st.markdown(f"- {row['reason']}")
            _evidence(row.get("evidence"))
    if result.get("rejected"):
        with st.expander(f"Rejected plans ({len(result['rejected'])})"):
            for row in result["rejected"]:
                st.markdown(f"- {row['name']}: {' '.join(row['reasons'])}")
    if result.get("warnings"):
        for warning in result["warnings"]:
            st.warning(warning)
    if result.get("gaps"):
        st.caption("Nothing here supplies: " + ", ".join(g.replace("_", " ") for g in result["gaps"]) + ".")
    _question(result.get("next_question"), "Next question")
    st.caption("Built but switched off, tested only on simulated outcomes, so not voting: " + ", ".join(result["not_voting"]) + ".")


def render_solver(is_browser=False):
    _state()
    st.selectbox("Try an example", list(EXAMPLES), key="solver_example", on_change=_load_example)
    with st.form("solver_form"):
        st.text_area("What's the problem?", key="solver_problem", max_chars=2000, placeholder="A split radiator hose in a 40°C desert.")
        st.text_area("What do you have?", key="solver_have", max_chars=1000, placeholder="duct tape, chewing gum, cotton sock, water bottle", help="Separate items with commas.")
        st.form_submit_button("Solve", type="primary", on_click=_submit)
    status = _engine().local_status()
    if is_browser or not status["laya"]:
        st.caption("The Laya head, Needle3 retrieval and the H-JEPA-style model need the local Max tier (PyTorch cannot run in the browser), so here they abstain and the other solvers answer. Run it locally with Streamlit to include them.")
    result = st.session_state.solver_result
    if not result:
        return
    st.download_button("Download this result", json.dumps(result, indent=2, default=str), "macgyver_bot_result.json", "application/json")
    if result["status"] == "stop":
        _stop(result)
    elif result["status"] == "needs_answer":
        _question(result["next_question"], "A hazard question first")
    else:
        _plans(result)


def render_scoreboard():
    path = ROOT / "knowledge" / "scoreboard.json"
    if not path.exists():
        st.warning("The scoreboard has not been generated yet.")
        return
    board = json.loads(path.read_text(encoding="utf-8"))
    st.markdown(board["summary"])
    st.caption(board["scope"])
    st.markdown("### Architectures")
    for row in board["architectures"]:
        with st.container(border=True):
            st.markdown(f"**{row['name']}** · {row['standing']}")
            st.write(row["evidence"])
    for section in board["tables"]:
        st.markdown(f"### {section['title']}")
        st.caption(section.get("note", ""))
        st.dataframe(section["rows"], use_container_width=True, hide_index=True)
