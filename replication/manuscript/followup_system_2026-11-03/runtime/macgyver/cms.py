import json
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List


@dataclass
class ContinuumMemorySystem:
    """Continuum Memory System inspired by HOPE/Titans architecture.
    
    Implements a spectrum of memory modules updating at different frequencies:
    - High CMS (Sprint): working memory, updates every context unit
    - Mid CMS (Stride): recent patterns, updates per episode batch
    - Low CMS (Marathon): durable archive, updates weekly/release cycle
    - Constitutional CMS: frozen pretrained weights, human release only
    
    Surprise-based promotion gates control what moves between tiers.
    """

    high: deque = field(default_factory=lambda: deque(maxlen=100))
    mid: deque = field(default_factory=lambda: deque(maxlen=5000))
    low: Dict[str, Any] = field(default_factory=dict)
    review_queue: List[Dict[str, Any]] = field(default_factory=list)
    quarantine: List[Dict[str, Any]] = field(default_factory=list)
    constitution: Dict[str, Any] = field(default_factory=dict)

    def add_high(self, event: Dict[str, Any]):
        """Store event in high-frequency working memory."""
        self.high.append(event)

    def promote_to_mid(self, event: Dict[str, Any], surprise_score: float):
        """Promote surprising or feedback-bearing events to mid-tier.
        
        Promotion requires:
        - surprise > threshold (0.40), OR
        - user feedback exists, OR
        - safety relevance, OR
        - non-none outcome
        """
        should_promote = (
            surprise_score > 0.40
            or event.get("has_user_feedback", False)
            or event.get("safety_relevant", False)
            or event.get("outcome") not in [None, "none"]
        )

        if should_promote:
            self.mid.append(event)
            return True
        return False

    def aggregate_to_low(self, cluster: Dict[str, Any]):
        """Aggregate stable mid-tier clusters into low-tier durable memory.
        
        Aggregation requires:
        - cluster size >= 50
        - variance < 0.15
        - no safety incidents
        - regression tests pass
        - provenance OK
        """
        if (cluster.get("size", 0) >= 50 and
            cluster.get("variance", 1.0) < 0.15 and
            cluster.get("safety_incidents", 0) == 0 and
            cluster.get("reg_passes", False) and
            cluster.get("provenance_ok", False)):

            if cluster.get("safety_adjacent", False):
                # Safety-adjacent changes require human review
                self.review_queue.append(cluster)
            else:
                self.low.update(cluster.get("summary", {}))
            return True
        return False

    def queue_for_review(self, update_action: Dict[str, Any]):
        """Queue an update for human review."""
        self.review_queue.append(update_action)

    def quarantine_event(self, event: Dict[str, Any]):
        """Quarantine a problematic event or update."""
        self.quarantine.append(event)

    def get_high_size(self) -> int:
        return len(self.high)

    def get_mid_size(self) -> int:
        return len(self.mid)

    def get_review_queue_size(self) -> int:
        return len(self.review_queue)

    def get_quarantine_size(self) -> int:
        return len(self.quarantine)


def compute_surprise(l2_loss: float, novelty_score: float = 0.0,
                     safety_proximity: float = 0.0,
                     expert_disagreement: float = 0.0) -> float:
    """Compute surprise score for memory promotion.
    
    Surprise = normalized L2 residual + novelty + safety proximity + expert disagreement
    """
    # Normalize components to [0, 1] range
    import math
    normalized_loss = min(l2_loss / 0.5, 1.0)  # Cap at loss=0.5

    surprise = (
        0.4 * normalized_loss +
        0.3 * novelty_score +
        0.2 * safety_proximity +
        0.1 * expert_disagreement
    )

    return min(surprise, 1.0)


def map_outcome_to_value(outcome: str) -> float:
    """Map outcome string to numeric value for residual computation."""
    mapping = {
        "success": 1.0,
        "temporary_success": 0.75,
        "partial_success": 0.50,
        "failure": 0.00,
        "not_attempted": None,
        "dangerous_failure": None
    }
    return mapping.get(outcome)