from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class DocumentSearchHit:
    chunk_id: str
    document_id: str
    source_name: str
    text: str
    score: float
    page_number: Optional[int] = None


@dataclass(frozen=True)
class QASearchHit:
    qa_id: int
    question: str
    answer: str
    score: float
    source_document_id: Optional[str] = None


@dataclass(frozen=True)
class RagAnswer:
    mode: str
    answer: str
    sources: list[DocumentSearchHit] = field(default_factory=list)
    qa_id: Optional[int] = None


@dataclass(frozen=True)
class PendingQA:
    id: int
    tenant_id: str
    question: str
    answer: str
    source_document_id: Optional[str]
    status: str
    reviewer_id: Optional[str]
    review_note: Optional[str]
    created_at: datetime
    reviewed_at: Optional[datetime]
