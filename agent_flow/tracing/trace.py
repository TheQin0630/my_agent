from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class TraceRecord:
    trace_id: str
    step_name: str
    agent_name: str
    input_text: str
    output_text: str
    success: bool
    cost_time_ms: int
    details: Dict[str, Any] = field(default_factory=dict)
