from dataclasses import dataclass
from typing import Dict, List, Optional

from sqlalchemy import Engine, create_engine, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DatabaseSession

from memory import SessionState, TracePage
from tracing import TraceRecord

from .models import Base, MessageRow, SessionRow, ToolCallLogRow, TraceRecordRow
from .redaction import redact_sensitive_data, redact_sensitive_text


class SessionConflictError(RuntimeError):
    pass


@dataclass(frozen=True)
class MessagePage:
    items: List[Dict[str, str]]
    next_cursor: Optional[int]


class SQLAlchemySessionStore:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @classmethod
    def from_url(
        cls,
        database_url: str,
        create_schema: bool = False,
    ) -> "SQLAlchemySessionStore":
        kwargs = {"pool_pre_ping": True}
        if database_url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        engine = create_engine(database_url, **kwargs)
        if create_schema:
            Base.metadata.create_all(engine)
        return cls(engine)

    def dispose(self) -> None:
        self.engine.dispose()

    def get(self, session_id: str) -> Optional[SessionState]:
        with DatabaseSession(self.engine) as db:
            row = db.get(SessionRow, session_id)
            if row is None:
                return None
            message_rows = list(
                db.scalars(
                    select(MessageRow)
                    .where(MessageRow.session_id == session_id)
                    .order_by(MessageRow.sequence.desc())
                    .limit(10)
                )
            )
            trace_total_count = db.scalar(
                select(func.count())
                .select_from(TraceRecordRow)
                .where(TraceRecordRow.session_id == session_id)
            ) or 0
            trace_rows = list(
                db.scalars(
                    select(TraceRecordRow)
                    .where(TraceRecordRow.session_id == session_id)
                    .order_by(TraceRecordRow.id.desc())
                    .limit(100)
                )
            )
            return SessionState(
                session_id=row.session_id,
                tenant_id=row.tenant_id,
                customer_id=row.customer_id,
                current_agent=row.current_agent,
                version=row.version,
                recent_messages=[
                    {"role": item.role, "content": item.content}
                    for item in reversed(message_rows)
                ],
                trace_records=[
                    self._to_trace_record(item) for item in reversed(trace_rows)
                ],
                trace_total_count=trace_total_count,
            )

    def get_or_create(self, session_id: str) -> SessionState:
        existing = self.get(session_id)
        if existing is not None:
            return existing
        with DatabaseSession(self.engine) as db:
            row = SessionRow(
                session_id=session_id,
                tenant_id="default",
                customer_id="CUST-001",
                current_agent="chat",
                version=0,
            )
            db.add(row)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                existing = self.get(session_id)
                if existing is not None:
                    return existing
                raise
        return SessionState(session_id=session_id)

    def list_sessions(self, limit: int = 50) -> List[SessionState]:
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100")
        statement = select(SessionRow.session_id).order_by(
            SessionRow.updated_at.desc(),
            SessionRow.session_id.desc(),
        ).limit(limit)
        with DatabaseSession(self.engine) as db:
            session_ids = list(db.scalars(statement))
        return [session for session_id in session_ids if (session := self.get(session_id))]

    def save(self, session: SessionState) -> None:
        with DatabaseSession(self.engine) as db:
            statement = (
                update(SessionRow)
                .where(
                    SessionRow.session_id == session.session_id,
                    SessionRow.version == session.version,
                )
                .values(
                    tenant_id=session.tenant_id,
                    customer_id=session.customer_id,
                    current_agent=session.current_agent,
                    version=session.version + 1,
                    updated_at=func.now(),
                )
            )
            result = db.execute(statement)
            if result.rowcount != 1:
                db.rollback()
                raise SessionConflictError(
                    f"Session {session.session_id} was updated by another request."
                )

            last_sequence = db.scalar(
                select(func.max(MessageRow.sequence)).where(
                    MessageRow.session_id == session.session_id
                )
            ) or 0
            for offset, item in enumerate(session.pending_messages, start=1):
                db.add(
                    MessageRow(
                        session_id=session.session_id,
                        sequence=last_sequence + offset,
                        role=item["role"],
                        content=item["content"],
                    )
                )
            for item in session.pending_trace_records:
                db.add(
                    TraceRecordRow(
                        session_id=session.session_id,
                        trace_id=item.trace_id,
                        step_name=item.step_name,
                        agent_name=item.agent_name,
                        input_text=redact_sensitive_text(item.input_text),
                        output_text=redact_sensitive_text(item.output_text),
                        success=item.success,
                        cost_time_ms=item.cost_time_ms,
                        details=redact_sensitive_data(item.details),
                    )
                )
                if item.step_name == "tool_call":
                    db.add(
                        ToolCallLogRow(
                            session_id=session.session_id,
                            trace_id=item.trace_id,
                            tool_name=str(item.details.get("tool_name") or item.output_text),
                            input_summary=redact_sensitive_text(item.input_text),
                            output_summary=redact_sensitive_text(
                                str(item.details.get("output_summary") or "")
                            ),
                            success=item.success,
                            cost_time_ms=item.cost_time_ms,
                        )
                    )
            db.commit()
        session.version += 1
        session.mark_persisted()

    def list_messages(
        self,
        session_id: str,
        limit: int = 50,
        before_sequence: Optional[int] = None,
    ) -> MessagePage:
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100")
        statement = select(MessageRow).where(MessageRow.session_id == session_id)
        if before_sequence is not None:
            statement = statement.where(MessageRow.sequence < before_sequence)
        statement = statement.order_by(MessageRow.sequence.desc()).limit(limit + 1)
        with DatabaseSession(self.engine) as db:
            rows = list(db.scalars(statement))
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = page_rows[-1].sequence if has_more and page_rows else None
        return MessagePage(
            items=[
                {"role": item.role, "content": item.content}
                for item in reversed(page_rows)
            ],
            next_cursor=next_cursor,
        )

    def list_traces(
        self,
        session_id: str,
        limit: int = 100,
        before_id: Optional[int] = None,
    ) -> TracePage:
        if limit < 1 or limit > 500:
            raise ValueError("limit must be between 1 and 500")
        statement = select(TraceRecordRow).where(
            TraceRecordRow.session_id == session_id
        )
        if before_id is not None:
            statement = statement.where(TraceRecordRow.id < before_id)
        statement = statement.order_by(TraceRecordRow.id.desc()).limit(limit + 1)
        with DatabaseSession(self.engine) as db:
            rows = list(db.scalars(statement))
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = page_rows[-1].id if has_more and page_rows else None
        return TracePage(
            items=[self._to_trace_record(item) for item in reversed(page_rows)],
            next_cursor=next_cursor,
        )

    @staticmethod
    def _to_trace_record(row: TraceRecordRow) -> TraceRecord:
        return TraceRecord(
            trace_id=row.trace_id,
            step_name=row.step_name,
            agent_name=row.agent_name,
            input_text=row.input_text,
            output_text=row.output_text,
            success=row.success,
            cost_time_ms=row.cost_time_ms,
            details=row.details or {},
        )
