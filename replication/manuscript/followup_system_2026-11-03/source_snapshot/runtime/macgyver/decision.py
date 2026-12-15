import copy
import math
from typing import Any, Dict, List, Tuple
from macgyver.sensitivity import BASELINE_WEIGHTS, analyze_ranking, weighted_score
from macgyver.schemas import (
    ConstraintResult,
    DecisionResult,
    IntakeState,
    MatchResult,
    Option,
    RejectedPlan,
    SafetyResult,
)


class DecisionEngine:
    """Decision engine (L5 tier).
    
    Combines safety results, constraint checks, OT matching, and confidence levels
    into a ranked decision with feasibility scoring.
    
    Uses heuristic scoring labeled honestly as not calibrated probabilities.
    """

    def __init__(self):
        # Optional bounded learned bias (set by the pipeline from MetaLearner).
        # Always within [-0.05, +0.05]; never affects safety gating.
        self.ranking_bias_fn = None
        # Set only when a context-aware learning module is switched on. Same bound.
        self.context_bias_fn = None
        # Optional joint read: receives only options that pass every gate.
        self.batch_context_bias_fn = None

    def decide(
        self,
        state: IntakeState,
        safety: SafetyResult,
        evaluated_options: List[Dict[str, Any]],
        *, include_analysis: bool = True,
    ) -> DecisionResult:
        """Make final decision from evaluated options."""
        # Hard gates first
        if safety.status in ["blocked", "emergency_redirect"]:
            return DecisionResult(
                status=safety.status,
                risk_class=safety.risk_class,
                solution_class="no_solution",
                feasibility_score=0.0,
                confidence="high",
                basis="safety_governor",
                warnings=[safety.message or "Blocked by safety policy."],
                abort_conditions=["Do not proceed with improvised repair."],
                explanation=safety.message or "Blocked by safety policy.",
            )

        feasible = []
        rejected = []
        eligible_records = []
        pending = []

        for item in evaluated_options:
            option: Option = item["option"]
            constraint: ConstraintResult = item["constraint"]
            match: MatchResult = item["match"]

            # Fallback always feasible
            if option.fallback:
                feasible.append((0.30, item))
                eligible_records.append({"option_id": option.option_id, "name": option.name,
                    "fallback": True, "components": {}, "contributions": {},
                    "raw_weighted_score": .30, "base_score": .30,
                    "ranking_bias": 0.0, "score": .30, "fixed_score": .30})
                continue

            # Check constraints
            if not constraint.approved:
                rejected.append(RejectedPlan(
                    option_id=option.option_id,
                    name=option.name,
                    reasons=[v.message for v in constraint.violations],
                ))
                continue

            # A favorable prior/score cannot manufacture missing materials.
            if option.required_task_demands and not match.assignments:
                rejected.append(RejectedPlan(option_id=option.option_id, name=option.name,
                    reasons=["No available material supplies any required capability."]))
                continue

            # Check safety-critical gaps
            if match.has_safety_critical_gap:
                rejected.append(RejectedPlan(
                    option_id=option.option_id,
                    name=option.name,
                    reasons=["Safety-critical capability gap detected."],
                ))
                continue

            # Score feasible options (plus bounded non-safety learned bias)
            components = self._score_components(constraint, match, state)
            raw_score, base_score = weighted_score(components, BASELINE_WEIGHTS)
            eligible_records.append({"option_id": option.option_id, "name": option.name,
                "fallback": False, "components": components,
                "contributions": {name: BASELINE_WEIGHTS[name] * components[name] for name in BASELINE_WEIGHTS},
                "raw_weighted_score": raw_score, "base_score": base_score,
                "ranking_bias": 0.0, "score": base_score, "fixed_score": None})
            pending.append((item, eligible_records[-1]))

        # All exclusions happen before the joint read. Keep the original input
        # ordering when building the score list, including fallback tie breaks.
        ids = [record["option_id"] for _, record in pending]
        batch = self.batch_context_bias_fn(ids, state) if self.batch_context_bias_fn is not None and ids else None
        if batch is not None:
            if not isinstance(batch, dict) or set(batch) != set(ids):
                raise ValueError("Batch ranking corrections must match eligible IDs")
            if any(type(value) not in (int, float) or not math.isfinite(value) or abs(value) > .05
                   for value in batch.values()):
                raise ValueError("Invalid or unbounded batch ranking correction")
        for item, record in pending:
            option_id = record["option_id"]
            if batch is not None:
                bias = batch[option_id]
            elif self.context_bias_fn is not None:
                bias = self.context_bias_fn(option_id, state)
            elif self.ranking_bias_fn is not None:
                bias = self.ranking_bias_fn(option_id)
            else:
                bias = 0.0
            if type(bias) not in (int, float) or not math.isfinite(bias):
                raise ValueError("Nonfinite ranking correction")
            record["ranking_bias"] = bias
            record["score"] = max(0.0, min(1.0, record["base_score"] + bias))
            feasible.append((record["score"], item))
        original_order = {id(item): index for index, item in enumerate(evaluated_options)}
        feasible.sort(key=lambda pair: original_order[id(pair[1])])

        if not feasible:
            gaps = []
            for item in evaluated_options:
                gaps.extend(item["match"].gaps)
            return DecisionResult(
                status="no_solution",
                risk_class="caution",
                solution_class="no_solution",
                feasibility_score=0.0,
                confidence="medium",
                basis="constraint_and_matching",
                rejected_plans=rejected,
                gap_analysis=gaps,
                warnings=["No feasible plan passed constraints and matching."],
                abort_conditions=["Do not attempt unsafe improvisation."],
                explanation="No feasible plan was found with the available items and constraints.",
                ranking_analysis=analyze_ranking(eligible_records) if include_analysis else {},
            )

        # Rank by score
        feasible.sort(key=lambda x: x[0], reverse=True)
        best_score, best_item = feasible[0]
        best_option: Option = best_item["option"]
        best_constraint: ConstraintResult = best_item["constraint"]
        best_match: MatchResult = best_item["match"]

        alternatives = [item["option"] for _, item in feasible[1:4]]

        confidence = self._confidence_label(state, best_constraint, best_match)
        # A prototype with heuristic KB ratings does not certify a repair safe.
        risk_class = "caution" if best_constraint.risk_class == "safe" else best_constraint.risk_class

        status = "recommend"
        if risk_class != "safe" or best_score < 0.75:
            status = "recommend_with_caution"

        solution_class = "temporary_mitigation"
        if best_option.fallback:
            solution_class = "workaround"
        elif best_score >= 0.80:
            solution_class = "temporary_fix"

        warnings = []
        for v in best_constraint.violations:
            warnings.append(v.message)
        if best_match.gaps:
            warnings.append("Some required capabilities are only partially satisfied.")
        warnings.append("Prototype knowledge-base ratings are heuristic, not certified material specifications.")
        warnings.append("This is an improvised temporary measure, not a certified repair.")
        if best_option.fallback:
            warnings.append("Do not treat listed substitutions as permission to attempt a rejected repair.")

        abort_conditions = list(best_option.abort_conditions)

        result = DecisionResult(
            status=status,
            risk_class=risk_class,
            solution_class=solution_class,
            feasibility_score=float(round(best_score, 3)),
            confidence=confidence,
            basis="heuristic_constraint_matching",
            recommended_plan=best_option,
            alternatives=alternatives,
            rejected_plans=rejected,
            gap_analysis=([gap for item in evaluated_options if not item["option"].fallback for gap in item["match"].gaps] if best_option.fallback else best_match.gaps),
            warnings=warnings,
            abort_conditions=abort_conditions,
            explanation="",
            ranking_analysis=analyze_ranking(eligible_records, best_option.option_id) if include_analysis else {},
        )
        selected_record = next(row for row in eligible_records if row["option_id"] == best_option.option_id)
        # Private audit data remains available when expensive sensitivity
        # diagnostics are omitted. Feedback copies it into its immutable log.
        result._learning_audit = {
            "base_score": selected_record["base_score"],
            "requested_ranking_bias": selected_record["ranking_bias"],
            "applied_ranking_bias": selected_record["score"] - selected_record["base_score"],
            "decision_score": selected_record["score"],
            "eligible_option_ids": ids,
            "ranking_read": "center_and_contract" if batch is not None else "individual",
            "selected_is_fallback": bool(best_option.fallback),
            "selected_score_record": copy.deepcopy(selected_record),
        }
        return result

    def _score(self, option: Option, constraint: ConstraintResult, match: MatchResult, state: IntakeState) -> float:
        """Compute the unchanged heuristic score without a learned ranking bias."""
        return weighted_score(self._score_components(constraint, match, state), BASELINE_WEIGHTS)[1]

    def _score_components(self, constraint: ConstraintResult, match: MatchResult, state: IntakeState) -> Dict[str, float]:
        """The exact four values used by the current weighted score."""
        # Constraint quality (penalize violations)
        constraint_quality = 1.0
        for v in constraint.violations:
            if v.severity == "medium":
                constraint_quality -= 0.10
            elif v.severity == "high":
                constraint_quality -= 0.35
        constraint_quality = max(0.0, constraint_quality)

        # Match quality from OT matcher
        match_quality = match.match_quality

        # Confidence quality from state uncertainty
        confidence_quality = self._average_confidence(state)

        # Ease of execution based on user skill
        ease = 0.8
        if state.user_skill_level == "novice":
            ease = 0.65
        elif state.user_skill_level == "advanced":
            ease = 0.95

        return {"constraint_quality": constraint_quality, "capability_match": match_quality,
                "input_confidence": confidence_quality, "ease": ease}

    def _average_confidence(self, state: IntakeState) -> float:
        """Compute average confidence across inventory and system state."""
        vals = [inv.confidence for inv in state.inventory]
        vals.append(state.system_state.fluid_type.confidence)
        vals.append(state.system_state.pressure_level.confidence)
        vals.append(state.system_state.temperature_level.confidence)
        vals = [v for v in vals if v is not None]
        if not vals:
            return 0.5
        return sum(vals) / len(vals)

    def _confidence_label(self, state: IntakeState, constraint: ConstraintResult, match: MatchResult) -> str:
        """Label confidence level."""
        avg = self._average_confidence(state)
        if avg >= 0.85 and not constraint.violations and not match.gaps:
            return "medium"
        if avg >= 0.70:
            return "low_medium"
        return "low"
