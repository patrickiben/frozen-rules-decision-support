import hashlib
import json
from pathlib import Path


PINNED_ANCHOR_HASH = "5c29a381eb7ee8d4f0e362f5f68b7b3c8e847d22328857f58a7129f203b03d3c"


class AnchorDriftError(ValueError):
    """The checked-in constitution differs from the reviewed release pin."""


def canonical_anchor_hash(raw: dict) -> str:
    return hashlib.sha256(json.dumps(raw, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def load_anchor_raw(path=None) -> dict:
    path = Path(path) if path is not None else Path(__file__).resolve().parent.parent / "config/anchor.json"
    return json.loads(path.read_text(encoding="utf-8"))


def verify_anchor(raw: dict, pinned=PINNED_ANCHOR_HASH) -> str:
    actual = canonical_anchor_hash(raw)
    if actual != pinned:
        raise AnchorDriftError("Anchor drift: constitution does not match the reviewed release pin.")
    return actual


class Anchor:
    """Static query frame and constitutional foundation for MacGyver Bot.
    
    This is the HOPE-inspired anchor that remains stable while adaptive
    memory changes what the system believes. The anchor defines what the
    system evaluates, not how it evaluates.
    """

    def __init__(self, path: str = "config/anchor.json"):
        self.path = Path(path)
        self.data = load_anchor_raw(self.path)
        self.hash = verify_anchor(self.data)
        self._validate()

    def _validate(self):
        required_fields = [
            "anchor_id",
            "schema_version",
            "static_query_frame",
            "decision_families",
            "hard_blocks",
            "minimum_output_contract",
            "probability_policy",
            "learning_policy",
            "rollback_policy",
            "hope_claim_policy"
        ]

        for field in required_fields:
            if field not in self.data:
                raise ValueError(f"Anchor missing required field: {field}")

    @property
    def anchor_id(self) -> str:
        return self.data["anchor_id"]

    @property
    def schema_version(self) -> str:
        return self.data["schema_version"]

    @property
    def static_query_frame(self) -> list:
        return self.data["static_query_frame"]

    @property
    def decision_families(self) -> list:
        return self.data["decision_families"]

    @property
    def hard_blocks(self) -> list:
        return self.data["hard_blocks"]

    @property
    def minimum_output_contract(self) -> list:
        return self.data["minimum_output_contract"]

    @property
    def probability_policy(self) -> str:
        return self.data["probability_policy"]

    @property
    def learning_policy(self) -> str:
        return self.data["learning_policy"]

    @property
    def rollback_policy(self) -> str:
        return self.data["rollback_policy"]

    @property
    def hope_claim_policy(self) -> str:
        return self.data["hope_claim_policy"]

    def is_hard_block(self, problem_class: str) -> bool:
        """Check if a problem class is in the hard blocks list."""
        return problem_class in self.hard_blocks

    def validate_output_contract(self, output: dict) -> bool:
        """Validate that an output meets the minimum contract."""
        for field in self.minimum_output_contract:
            if field not in output:
                return False
        return True