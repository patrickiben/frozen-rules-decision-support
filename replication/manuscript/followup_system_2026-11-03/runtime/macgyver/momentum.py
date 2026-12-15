from dataclasses import dataclass, field
from typing import Dict, Tuple


@dataclass
class M3InspiredUpdater:
    """M3-inspired multi-scale momentum smoothing.
    
    Tracks learning signals at three timescales (short, mid, long) with
    keyed buffers. The shipped ranking bias remains global per plan;
    context-isolated associative ranking is not implemented.
    
    Inspired by the Multi-scale Momentum Muon optimizer from HOPE/Nested Learning,
    where the optimizer itself is treated as a form of associative memory.
    """

    beta_short: float = 0.90
    beta_mid: float = 0.990
    beta_long: float = 0.999

    weight_short: float = 0.20
    weight_mid: float = 0.30
    weight_long: float = 0.50

    learning_rate: float = 0.001
    retention_alpha: float = 0.999

    # State keyed by context for associative memory
    state: Dict[str, Dict[str, float]] = field(default_factory=dict)

    def step(self, key: str, residual: float) -> Tuple[float, float]:
        """Compute update direction using multi-scale momentum.
        
        Returns (retention_alpha, delta) where delta is the effective update.
        """
        s = self.state.setdefault(
            key,
            {"m_short": 0.0, "m_mid": 0.0, "m_long": 0.0}
        )

        # Update momentum buffers at each timescale
        s["m_short"] = (
            self.beta_short * s["m_short"]
            + (1 - self.beta_short) * residual
        )

        s["m_mid"] = (
            self.beta_mid * s["m_mid"]
            + (1 - self.beta_mid) * s["m_short"]
        )

        s["m_long"] = (
            self.beta_long * s["m_long"]
            + (1 - self.beta_long) * s["m_mid"]
        )

        # Compute effective update from weighted combination
        effective = (
            self.weight_short * s["m_short"]
            + self.weight_mid * s["m_mid"]
            + self.weight_long * s["m_long"]
        )

        delta = self.learning_rate * effective
        return self.retention_alpha, delta


def m3_key(param_name: str, event: dict) -> str:
    """Create associative key for M3 momentum state.
    
    Builds a buffer key; absent context fields use explicit unknown buckets.
    Example: substitution_preference.hose_clamp|automotive_coolant|strap_slippage|hot|novice
    """
    return "|".join([
        param_name,
        event.get("domain_cluster", "unknown"),
        event.get("failure_mode", "none"),
        event.get("environment_class", "unknown"),
        event.get("user_skill", "general"),
    ])


def scalar_conflict(delta_fast: float, delta_slow: float) -> bool:
    """Check if fast and slow updates conflict (opposite directions)."""
    return delta_fast * delta_slow < 0


def orthogonalize_fast_against_slow(fast: float, slow: float,
                                     damping_factor: float = 0.25) -> float:
    """Muon-inspired orthogonality check.
    
    If fast update conflicts with slow durable update, dampen the fast update
    to prevent one anecdotal signal from overriding long-term evidence.
    """
    if scalar_conflict(fast, slow):
        return fast * damping_factor
    return fast