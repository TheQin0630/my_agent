import re
import hashlib
from typing import Optional

from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from persistence.models import PendingQARow

from .models import PendingQA


def normalize_question(question: str) -> str:
    return re.sub(r"\s+", "", question).strip().lower()


def question_fingerprint(question: str) -> str:
    return hashlib.sha256(normalize_question(question).encode("utf-8")).hexdigest()


class PendingQARepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def create(
        self,
        tenant_id: str,
        question: str,
        answer: str,
        source_document_id: Optional[str] = None,
    ) -> PendingQA:
        fingerprint = question_fingerprint(question)
        with Session(self.engine) as db:
            existing = db.scalar(
                select(PendingQARow).where(
                    PendingQARow.tenant_id == tenant_id,
                    PendingQARow.question_fingerprint == fingerprint,
                    PendingQARow.status == "pending",
                )
            )
            if existing is not None:
                return self._to_model(existing)
            row = PendingQARow(
                tenant_id=tenant_id,
                question=question.strip(),
                question_fingerprint=fingerprint,
                answer=answer.strip(),
                source_document_id=source_document_id,
                status="pending",
            )
            db.add(row)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                existing = db.scalar(
                    select(PendingQARow).where(
                        PendingQARow.tenant_id == tenant_id,
                        PendingQARow.question_fingerprint == fingerprint,
                        PendingQARow.status == "pending",
                    )
                )
                if existing is not None:
                    return self._to_model(existing)
                raise
            db.refresh(row)
            return self._to_model(row)

    def get(self, qa_id: int) -> Optional[PendingQA]:
        with Session(self.engine) as db:
            row = db.get(PendingQARow, qa_id)
            return self._to_model(row) if row else None

    def list(self, status: Optional[str] = None, limit: int = 100) -> list[PendingQA]:
        statement = select(PendingQARow)
        if status:
            statement = statement.where(PendingQARow.status == status)
        statement = statement.order_by(PendingQARow.id.desc()).limit(limit)
        with Session(self.engine) as db:
            return [self._to_model(row) for row in db.scalars(statement)]

    def mark_reviewed(
        self,
        qa_id: int,
        status: str,
        reviewer_id: str,
        note: Optional[str],
    ) -> PendingQA:
        with Session(self.engine) as db:
            row = db.get(PendingQARow, qa_id)
            if row is None:
                raise KeyError(qa_id)
            if row.status != "pending":
                raise ValueError("QA item has already been reviewed.")
            row.status = status
            row.reviewer_id = reviewer_id
            row.review_note = note
            from sqlalchemy import func

            row.reviewed_at = func.now()
            db.commit()
            db.refresh(row)
            return self._to_model(row)

    @staticmethod
    def _to_model(row: PendingQARow) -> PendingQA:
        return PendingQA(
            id=row.id,
            tenant_id=row.tenant_id,
            question=row.question,
            answer=row.answer,
            source_document_id=row.source_document_id,
            status=row.status,
            reviewer_id=row.reviewer_id,
            review_note=row.review_note,
            created_at=row.created_at,
            reviewed_at=row.reviewed_at,
        )
