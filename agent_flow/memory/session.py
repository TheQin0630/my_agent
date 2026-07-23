from dataclasses import dataclass, field
from typing import Dict, List

from tracing import TraceRecord


@dataclass(frozen=True)
class TracePage:
    items: List[TraceRecord]
    next_cursor: int | None


@dataclass
class SessionState:
    session_id: str
    tenant_id: str = "default"
    customer_id: str = "CUST-001"
    current_agent: str = "chat"
    version: int = 0
    recent_messages: List[Dict[str, str]] = field(default_factory=list)
    trace_records: List[TraceRecord] = field(default_factory=list)
    trace_total_count: int = 0
    pending_messages: List[Dict[str, str]] = field(default_factory=list, repr=False)
    pending_trace_records: List[TraceRecord] = field(default_factory=list, repr=False)

    def add_message(self, role: str, content: str) -> None:
        item = {"role": role, "content": content}
        self.recent_messages.append(item)
        self.recent_messages = self.recent_messages[-10:]
        self.pending_messages.append(item)

    def add_trace_records(self, items: List[TraceRecord]) -> None:
        self.trace_records.extend(items)
        self.pending_trace_records.extend(items)
        self.trace_total_count += len(items)

    def mark_persisted(self) -> None:
        self.pending_messages.clear()
        self.pending_trace_records.clear()
