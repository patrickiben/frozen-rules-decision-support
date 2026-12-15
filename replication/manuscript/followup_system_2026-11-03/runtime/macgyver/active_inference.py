"""Safe clarification with a bounded, decision-aware selector.

The default selector compares declared answer completions without probabilities. With its flag on, expected free
energy (macgyver/efe.py) chooses among the questions left after the hazard screen, under declared priors and
losses. Fixed order remains an explicit comparator and fallback.
"""
import math
from typing import List, Optional
from macgyver.schemas import IntakeState, Query
from macgyver.question_analysis import (
    MAX_EVALUATIONS, analyze_questions, answer_state, current_value, query_binding,
)


class ActiveInferenceEngine:
    def __init__(self, queries: List[dict], max_questions: int = 3, max_evaluations: int = 512, selector: str = "contrasts"):
        if selector not in ("contrasts", "efe"):
            raise ValueError("Selector must be contrasts or efe")
        self.selector = selector
        if type(max_questions) is not int or max_questions < 0:
            raise ValueError("max_questions must be a nonnegative integer")
        if type(max_evaluations) is not int or not 1 <= max_evaluations <= MAX_EVALUATIONS:
            raise ValueError("max_evaluations must be an integer from 1 through 512")
        self.max_questions = max_questions
        self.max_evaluations = max_evaluations
        self.queries = [Query(
            query_id=q["query_id"], variable_path=q["variable_path"],
            question=q["question"], why_it_matters=q["why_it_matters"],
            answer_options=list(q["answer_options"]), friction_cost=float(q.get("friction_cost", .05)),
            safe=bool(q.get("safe", True)), safety_critical=bool(q.get("safety_critical", False)),
            applies_to=list(q.get("applies_to", [])),
        ) for q in queries]
        ids, paths = set(), set()
        for query in self.queries:
            query_binding(query)
            if not isinstance(query.query_id, str) or not query.query_id or query.query_id in ids or query.variable_path in paths:
                raise ValueError("Query IDs and declared fact paths must be unique")
            if not query.answer_options or any(not isinstance(value, str) or not value.strip() for value in query.answer_options):
                raise ValueError("Query answers must be nonempty declared strings")
            if not math.isfinite(query.friction_cost) or query.friction_cost < 0:
                raise ValueError("Query friction cost must be finite and nonnegative")
            ids.add(query.query_id); paths.add(query.variable_path)

    def _is_relevant(self, query: Query, state: IntakeState) -> bool:
        return state.problem_class in query.applies_to and query.query_id not in state.asked_queries

    def _current_value(self, state: IntakeState, variable_path: str) -> Optional[str]:
        query = next((q for q in self.queries if q.variable_path == variable_path), None)
        return current_value(state, query) if query is not None else None

    def select_next_query(self, state: IntakeState, evaluator=None):
        """Return (query-or-None, JSON report); neither argument is mutated."""
        report = analyze_questions(state, self.queries, evaluator,
                                   max_questions=self.max_questions, max_evaluations=self.max_evaluations)
        if self.selector == "efe" and report.get("status") == "selected" and report.get("grid_complete") and not report.get("mandatory_hazard_queries"):
            # The hazard screen always comes first. Expected free energy chooses only among the questions after it.
            from macgyver.efe import rank_grid
            chosen, parts = rank_grid(report, {q.query_id: q.friction_cost for q in self.queries})
            report["method"] = "expected_free_energy"
            report["expected_free_energy"] = parts
            if chosen is None:
                report.update(status="no_decision_change", selected_query_id=None, selection_reason="Stopping has lower expected free energy than any remaining question, under declared priors.")
            else:
                report.update(selected_query_id=chosen["variable"], selection_reason="Lowest expected free energy under declared priors, answer noise and losses.")
        query = next((q for q in self.queries if q.query_id == report["selected_query_id"]), None)
        return query, report

    def choose_next_query(self, state: IntakeState, evaluator=None) -> Optional[Query]:
        """Compatibility API; omitting the evaluator explicitly uses fixed order."""
        return self.select_next_query(state, evaluator)[0]

    def apply_answer(self, state: IntakeState, query: Query, answer: str) -> IntakeState:
        """Only a configured query may write its declared fact slot."""
        configured = next((q for q in self.queries if q.query_id == query.query_id), None)
        if configured is None or configured != query:
            raise ValueError("Cannot apply an answer through an unconfigured query")
        return answer_state(state, configured, answer)
