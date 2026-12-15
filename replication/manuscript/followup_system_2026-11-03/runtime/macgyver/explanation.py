from dataclasses import asdict
from typing import Any
from macgyver.schemas import DecisionResult, IntakeState, SafetyResult, Query


def with_output_contract(output: dict, tier="core") -> dict:
    """Shared presentation envelope required by the pinned constitution."""
    decision = output.get("decision") or {}
    blocked = output.get("type") == "blocked" or output.get("status") in ("blocked", "emergency_redirect")
    output.setdefault("tier", tier)
    output.setdefault("status", decision.get("status", "needs_answer"))
    output.setdefault("safety_status", output.get("risk_class", decision.get("risk_class", "unknown")))
    output.setdefault("confidence", decision.get("confidence") or ("high" if blocked else "low"))
    output.setdefault("do_not_do", ["Do not attempt improvised repair."] if blocked else
        ["Do not act on unresolved safety conditions or use this prototype for a safety-critical repair."])
    output.setdefault("escalate_if", decision.get("abort_conditions") or
        ["Conditions worsen, a hazard is uncertain, or professional/emergency help is needed."])
    output.setdefault("disclaimer", "Prototype decision support with heuristic knowledge-base ratings; not emergency advice or a certified repair.")
    return output


class ExplanationEngine:
    """Explanation engine for rendering human-readable decision explanations.
    
    Every recommendation must answer:
    - What is recommended?
    - Why was it chosen?
    - What assumptions were made?
    - What unknowns remain?
    - Why were alternatives rejected?
    - What is missing?
    - When should the user stop?
    """

    def clarification_response(self, state: IntakeState, query: Query) -> dict:
        """Render a clarification question response."""
        return with_output_contract({
            "type": "clarification",
            "status": "needs_answer",
            "query": {
                "query_id": query.query_id,
                "question": query.question,
                "why_it_matters": query.why_it_matters,
                "answer_options": query.answer_options,
            },
        })

    def blocked_response(self, state: IntakeState, safety: SafetyResult) -> dict:
        """Render a blocked/emergency response."""
        return with_output_contract({
            "type": "blocked",
            "status": safety.status,
            "risk_class": safety.risk_class,
            "message": safety.message,
            "emergency_routing": safety.emergency_routing,
            "matched_rule_ids": safety.matched_rule_ids,
        })

    def render(self, state: IntakeState, safety: SafetyResult, decision: DecisionResult) -> dict:
        """Render full decision explanation."""
        text_lines = []

        if decision.status in ["blocked", "emergency_redirect"]:
            text_lines.append(decision.explanation or (decision.warnings[0] if decision.warnings else "Blocked."))
        elif decision.status == "no_solution":
            text_lines.append("No feasible plan was found with the available items and constraints.")
            if decision.gap_analysis:
                text_lines.append("\nMissing capabilities:")
                for g in decision.gap_analysis:
                    subs = ", ".join(g.substitutions) if g.substitutions else "none listed"
                    text_lines.append(f"- {g.requirement}: unmet mass {g.unmet_mass:.2f}. Possible substitutes: {subs}")
        elif decision.recommended_plan:
            plan = decision.recommended_plan
            text_lines.append(f"Recommended plan: {plan.name}")
            text_lines.append(f"Feasibility score: {decision.feasibility_score:.2f}")
            text_lines.append(f"Confidence: {decision.confidence}")
            text_lines.append(f"Risk class: {decision.risk_class}")
            text_lines.append(f"Solution class: {decision.solution_class}")
            text_lines.append("\nInstructions:")
            for i, step in enumerate(plan.steps, start=1):
                text_lines.append(f"{i}. {step}")
            if decision.warnings:
                text_lines.append("\nWarnings:")
                for w in decision.warnings:
                    text_lines.append(f"- {w}")
            if decision.abort_conditions:
                text_lines.append("\nAbort if:")
                for a in decision.abort_conditions:
                    text_lines.append(f"- {a}")
            if decision.gap_analysis:
                text_lines.append("\nPartial gaps:")
                for g in decision.gap_analysis:
                    subs = ", ".join(g.substitutions) if g.substitutions else "none listed"
                    text_lines.append(f"- {g.requirement}: possible substitutes: {subs}")
            if decision.rejected_plans:
                text_lines.append("\nRejected alternatives:")
                for r in decision.rejected_plans:
                    text_lines.append(f"- {r.name}: {'; '.join(r.reasons)}")

        decision.explanation = "\n".join(text_lines)

        return with_output_contract({
            "type": "decision",
            "state": state.to_dict(),
            "safety": safety.__dict__,
            "decision": {
                "status": decision.status,
                "risk_class": decision.risk_class,
                "solution_class": decision.solution_class,
                "feasibility_score": decision.feasibility_score,
                "confidence": decision.confidence,
                "basis": decision.basis,
                "recommended_plan": asdict(decision.recommended_plan) if decision.recommended_plan else None,
                "alternatives": [asdict(a) for a in decision.alternatives],
                "rejected_plans": [r.__dict__ for r in decision.rejected_plans],
                "gap_analysis": [g.__dict__ for g in decision.gap_analysis],
                "warnings": decision.warnings,
                "abort_conditions": decision.abort_conditions,
                "ranking_analysis": decision.ranking_analysis,
            },
            "explanation_text": decision.explanation,
        })
