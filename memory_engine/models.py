"""Typed data models shared across ingestion, retrieval, temporal logic, and output.

Every record keeps ``speaker`` (who uttered the statement) separate from
``subject`` (who the statement is about), and every answer serializes the exact
five-field JSON contract required by the Chronis assignment brief.
"""
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any


@dataclass(frozen=True)
class Record:
    """Immutable raw transcript entry ingested from JSONL.

    Frozen so downstream retrieval, extraction, or answer builders cannot
    silently mutate ``is_deleted``, ``off_record``, ``speaker``, ``subject``,
    or timestamp metadata after validation.
    """
    id: str
    timestamp: str
    speaker: str
    subject: str
    text: str
    is_deleted: bool = False
    off_record: bool = False
    session_id: str = ""

    def as_dict(self) -> Dict[str, Any]:
        """Serialize the record back to the canonical 8-field input schema."""
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "speaker": self.speaker,
            "subject": self.subject,
            "text": self.text,
            "is_deleted": self.is_deleted,
            "off_record": self.off_record,
            "session_id": self.session_id,
        }


@dataclass
class Claim:
    """Bi-temporal factual claim extracted from one or more eligible records.

    Separates:
    - Valid time (``valid_from``, ``valid_to``): when the fact was true in the
      real world. ``valid_to=None`` represents an open-ended (still valid) claim.
    - Recorded time (``recorded_at``): when the system captured the transcript.

    Keeping ``speaker``, ``subject``, ``evidence_ids``, and ``evidence_text``
    preserves a full provenance chain without overwriting prior history.
    """
    claim_id: str
    subject: str
    predicate: str
    value: str
    valid_from: str
    valid_to: Optional[str]
    recorded_at: str
    relationship_type: str
    evidence_ids: List[str]
    speaker: str
    evidence_text: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Answer:
    """Structured five-field response enforced at the CLI and API boundary.

    Valid ``status`` values:
    - ``supported``: grounded by eligible, non-contradictory evidence.
    - ``uncertain``: attributed or non-permanent claim needing qualification.
    - ``contradiction``: conflicting eligible claims exist with no resolution.
    - ``insufficient_evidence``: missing, weak, restricted, or untrusted basis.
    """
    answer: str
    status: str
    evidence_ids: List[str]
    claim_type: str
    confidence: float

    def as_dict(self) -> Dict[str, Any]:
        """Serialize the answer, clamping confidence to [0.0, 1.0] at 3 decimals."""
        return {
            "answer": self.answer,
            "status": self.status,
            "evidence_ids": self.evidence_ids,
            "claim_type": self.claim_type,
            "confidence": round(max(0.0, min(1.0, self.confidence)), 3),
        }
