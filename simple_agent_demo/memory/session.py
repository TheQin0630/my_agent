from dataclasses import dataclass, field
from typing import Dict, List

from tracing import TraceRecord


@dataclass
class SessionState:
    session_id: str
    current_agent: str = "chat"
    recent_messages: List[Dict[str, str]] = field(default_factory=list)
    trace_records: List[TraceRecord] = field(default_factory=list)
