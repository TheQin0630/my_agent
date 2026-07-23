from typing import Any, Dict, List, Literal
from datetime import datetime

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=10000)


class RouteResponse(BaseModel):
    rewritten_query: str
    intent: str
    target_agent: str
    confidence: float
    need_switch: bool
    reason: str


class TraceResponse(BaseModel):
    trace_id: str
    step_name: str
    agent_name: str
    input_text: str
    output_text: str
    success: bool
    cost_time_ms: int
    details: Dict[str, Any] = Field(default_factory=dict)


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    route: RouteResponse
    trace: List[TraceResponse]


class SessionResponse(BaseModel):
    session_id: str
    current_agent: str
    recent_messages: List[Dict[str, str]]
    trace_count: int


class SessionTraceResponse(BaseModel):
    session_id: str
    items: List[TraceResponse]
    next_cursor: int | None = None


class KnowledgeSearchRequest(BaseModel):
    agent_key: Literal["sales", "after_sale", "tech"]
    query: str = Field(min_length=1, max_length=10000)


class KnowledgeSearchResponse(BaseModel):
    found: bool
    answer: str
    error: str
    metadata: Dict[str, Any]


class ErrorResponse(BaseModel):
    code: str
    message: str
    request_id: str
    details: Dict[str, Any] = Field(default_factory=dict)


class OrderResponse(BaseModel):
    order_id: str
    status: str
    total_amount: str
    currency: str
    created_at: datetime
    tracking_number: str | None = None
    carrier: str | None = None
    delivered_at: datetime | None = None


class AfterSaleEligibilityRequest(BaseModel):
    order_id: str = Field(pattern=r"^ORD-\d+$")
    request_type: Literal["REFUND", "RETURN_REFUND", "EXCHANGE"]


class AfterSaleEligibilityResponse(BaseModel):
    order_id: str
    request_type: str
    is_eligible: bool
    reason_code: str
    message: str
    refundable_amount: str
    currency: str


class AfterSaleCreateRequest(BaseModel):
    order_id: str = Field(pattern=r"^ORD-\d+$")
    request_type: Literal["REFUND", "RETURN_REFUND", "EXCHANGE"]
    reason: str = Field(min_length=2, max_length=500)


class AfterSaleResponse(BaseModel):
    request_id: str
    order_id: str
    request_type: str
    reason: str
    status: str
    created_at: datetime


class DocumentUploadResponse(BaseModel):
    document_id: str
    filename: str
    status: str
    document_type: str
    chunk_count: int
    used_ocr: bool


class RagSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10000)


class RagSourceResponse(BaseModel):
    chunk_id: str
    document_id: str
    source_name: str
    text: str
    score: float
    page_number: int | None = None


class RagSearchResponse(BaseModel):
    mode: Literal["qa_cache", "rag", "miss"]
    answer: str
    sources: List[RagSourceResponse] = Field(default_factory=list)
    qa_id: int | None = None


class PendingQAResponse(BaseModel):
    id: int
    tenant_id: str
    question: str
    answer: str
    source_document_id: str | None = None
    status: Literal["pending", "approved", "rejected"]
    reviewer_id: str | None = None
    review_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class QAReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=1000)
