from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


@dataclass
class UncertainValue:
    value: Optional[str] = None
    confidence: float = 0.0
    source: str = "unknown"


@dataclass
class EnvironmentState:
    ambient_temp_c: Optional[float] = None
    location_type: Optional[str] = None
    time_pressure_minutes: Optional[float] = None
    hazard_tags: List[str] = field(default_factory=list)


@dataclass
class SystemState:
    fluid_type: UncertainValue = field(default_factory=UncertainValue)
    pressure_level: UncertainValue = field(default_factory=UncertainValue)
    temperature_level: UncertainValue = field(default_factory=UncertainValue)
    electrical_state: UncertainValue = field(default_factory=UncertainValue)
    load_requirement: UncertainValue = field(default_factory=UncertainValue)


@dataclass
class InventoryItem:
    item: str
    quantity: int = 1
    confidence: float = 0.9
    material_class: Optional[str] = None


@dataclass
class IntakeState:
    problem_text: str = ""
    problem_class: Optional[str] = None
    goal: Optional[str] = None
    environment: EnvironmentState = field(default_factory=EnvironmentState)
    system_state: SystemState = field(default_factory=SystemState)
    inventory: List[InventoryItem] = field(default_factory=list)
    unknowns: List[str] = field(default_factory=list)
    asked_queries: List[str] = field(default_factory=list)
    user_skill_level: str = "general"
    task_facts: Dict[str, UncertainValue] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SafetyResult:
    status: str = "allow"
    risk_class: str = "safe"
    message: Optional[str] = None
    required_questions: List[str] = field(default_factory=list)
    emergency_routing: List[str] = field(default_factory=list)
    matched_rule_ids: List[str] = field(default_factory=list)


@dataclass
class Query:
    query_id: str
    variable_path: str
    question: str
    why_it_matters: str
    answer_options: List[str]
    friction_cost: float = 0.05
    safe: bool = True
    safety_critical: bool = False
    applies_to: List[str] = field(default_factory=list)


@dataclass
class TaskDemand:
    requirement: str
    weight: float
    safety_critical: bool = False


@dataclass
class Option:
    option_id: str
    name: str
    description: Optional[str] = None
    required_task_demands: List[TaskDemand] = field(default_factory=list)
    steps: List[str] = field(default_factory=list)
    abort_conditions: List[str] = field(default_factory=list)
    risk_tags: List[str] = field(default_factory=list)
    fallback: bool = False
    source_template_id: Optional[str] = None


@dataclass
class Assignment:
    requirement: str
    supplied_by: str
    mass: float
    cost: float
    warning: Optional[str] = None


@dataclass
class Gap:
    requirement: str
    unmet_mass: float
    safety_critical: bool = False
    substitutions: List[str] = field(default_factory=list)


@dataclass
class MatchResult:
    mode: str
    total_cost: float
    match_quality: float
    assignments: List[Assignment] = field(default_factory=list)
    gaps: List[Gap] = field(default_factory=list)
    has_safety_critical_gap: bool = False
    iterations: int = 1


@dataclass
class Violation:
    type: str
    message: str
    severity: str


@dataclass
class ConstraintResult:
    approved: bool
    risk_class: str
    violations: List[Violation] = field(default_factory=list)


@dataclass
class RejectedPlan:
    option_id: str
    name: str
    reasons: List[str] = field(default_factory=list)


@dataclass
class DecisionResult:
    status: str
    risk_class: str
    solution_class: Optional[str] = None
    feasibility_score: Optional[float] = None
    confidence: Optional[str] = None
    basis: Optional[str] = None
    recommended_plan: Optional[Option] = None
    alternatives: List[Option] = field(default_factory=list)
    rejected_plans: List[RejectedPlan] = field(default_factory=list)
    gap_analysis: List[Gap] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    abort_conditions: List[str] = field(default_factory=list)
    explanation: str = ""
    ranking_analysis: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FeedbackEvent:
    event_id: str
    timestamp: str
    app_version: str
    kb_version: str
    scenario_hash: str
    recommended_plan_id: Optional[str]
    feasibility_score: Optional[float]
    confidence: Optional[str]
    user_attempted: Optional[bool] = None
    outcome: Optional[str] = None
    duration_minutes: Optional[float] = None
    failure_mode: Optional[str] = None
    safety_incident: bool = False
    user_notes: Optional[str] = None


@dataclass
class UpdateAction:
    target_level: str
    parameter_path: str
    old_value: Any
    proposed_value: Any
    evidence_count: int
    novelty_score: float
    safety_critical: bool
    requires_human_review: bool
    rationale: str
