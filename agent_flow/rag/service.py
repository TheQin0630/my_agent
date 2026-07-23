from typing import Optional, Protocol

from .models import DocumentSearchHit, RagAnswer
from .repository import PendingQARepository
from .store import QdrantKnowledgeStore


class RagGenerator(Protocol):
    def generate(self, question: str, sources: list[DocumentSearchHit]) -> str:
        ...


class ExtractiveRagGenerator:
    def generate(self, question: str, sources: list[DocumentSearchHit]) -> str:
        del question
        return sources[0].text if sources else "未检索到相关知识。"


class RagService:
    def __init__(
        self,
        store: QdrantKnowledgeStore,
        pending_qa_repository: Optional[PendingQARepository] = None,
        generator: Optional[RagGenerator] = None,
        qa_score_threshold: float = 0.88,
        document_score_threshold: float = 0.20,
    ) -> None:
        self.store = store
        self.pending_qa_repository = pending_qa_repository
        self.generator = generator or ExtractiveRagGenerator()
        self.qa_score_threshold = qa_score_threshold
        self.document_score_threshold = document_score_threshold

    def answer(self, question: str, tenant_id: str = "default") -> RagAnswer:
        qa_hits = self.store.search_qa(tenant_id, question, limit=1)
        if qa_hits and qa_hits[0].score >= self.qa_score_threshold:
            hit = qa_hits[0]
            return RagAnswer(
                mode="qa_cache",
                answer=hit.answer,
                qa_id=hit.qa_id,
            )
        sources = [
            hit
            for hit in self.store.search_documents(tenant_id, question, limit=5)
            if hit.score >= self.document_score_threshold
        ]
        if not sources:
            return RagAnswer(mode="miss", answer="未检索到相关知识。")
        answer = self.generator.generate(question, sources)
        if self.pending_qa_repository:
            self.pending_qa_repository.create(
                tenant_id=tenant_id,
                question=question,
                answer=answer,
                source_document_id=sources[0].document_id,
            )
        return RagAnswer(mode="rag", answer=answer, sources=sources)


class QAReviewService:
    def __init__(
        self,
        repository: PendingQARepository,
        store: QdrantKnowledgeStore,
    ) -> None:
        self.repository = repository
        self.store = store

    def review(
        self,
        qa_id: int,
        decision: str,
        reviewer_id: str,
        note: Optional[str] = None,
    ):
        if decision not in {"approved", "rejected"}:
            raise ValueError("decision must be approved or rejected")
        item = self.repository.get(qa_id)
        if item is None:
            raise KeyError(qa_id)
        if item.status != "pending":
            raise ValueError("QA item has already been reviewed.")
        if decision == "approved":
            self.store.upsert_approved_qa(
                qa_id=item.id,
                tenant_id=item.tenant_id,
                question=item.question,
                answer=item.answer,
                source_document_id=item.source_document_id,
            )
        return self.repository.mark_reviewed(qa_id, decision, reviewer_id, note)
