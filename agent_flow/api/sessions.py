import os
from threading import RLock
from typing import Dict, List, Optional

from memory import SessionState, TracePage


class InMemorySessionStore:
    """Thread-safe development session store.

    This store keeps the API usable before the PostgreSQL repository is added.
    Its interface is intentionally small so the persistence phase can replace it.
    """

    def __init__(self) -> None:
        self._sessions: Dict[str, SessionState] = {}
        self._lock = RLock()

    def get(self, session_id: str) -> Optional[SessionState]:
        with self._lock:
            return self._sessions.get(session_id)

    def get_or_create(self, session_id: str) -> SessionState:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                session = SessionState(session_id=session_id)
                self._sessions[session_id] = session
            return session

    @staticmethod
    def save(session: SessionState) -> None:
        session.version += 1
        session.mark_persisted()

    def list_sessions(self, limit: int = 50) -> List[SessionState]:
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100")
        with self._lock:
            return list(reversed(self._sessions.values()))[:limit]

    def list_traces(
        self,
        session_id: str,
        limit: int = 100,
        before_id: int | None = None,
    ) -> TracePage:
        session = self.get(session_id)
        if session is None:
            return TracePage(items=[], next_cursor=None)
        indexed = list(enumerate(session.trace_records, start=1))
        if before_id is not None:
            indexed = [item for item in indexed if item[0] < before_id]
        rows = list(reversed(indexed))[: limit + 1]
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = page_rows[-1][0] if has_more and page_rows else None
        return TracePage(
            items=[item[1] for item in reversed(page_rows)],
            next_cursor=next_cursor,
        )


def build_session_store_from_env():
    store_name = os.getenv("SESSION_STORE", "memory").strip().lower()
    if store_name == "memory":
        return InMemorySessionStore()
    if store_name != "database":
        raise ValueError(f"Unsupported SESSION_STORE: {store_name}")

    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ValueError("DATABASE_URL is required for the database session store")
    from persistence import SQLAlchemySessionStore

    return SQLAlchemySessionStore.from_url(database_url)
