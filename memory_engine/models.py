from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any


@dataclass(frozen=True)
class Record:
    id: str
    timestamp: str
    speaker: str
    subject: str
    text: str
    is_deleted: bool = False
    off_record: bool = False
    session_id: str = ""

    def as_dict(self) -> Dict[str, Any]:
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
    answer: str
    status: str
    evidence_ids: List[str]
    claim_type: str
    confidence: float

    def as_dict(self) -> Dict[str, Any]:
        return {
            "answer": self.answer,
            "status": self.status,
            "evidence_ids": self.evidence_ids,
            "claim_type": self.claim_type,
            "confidence": round(max(0.0, min(1.0, self.confidence)), 3),
        }
