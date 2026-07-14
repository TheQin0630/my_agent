from dataclasses import dataclass


@dataclass
class TraceRecord:
    trace_id: str
    step_name: str
    agent_name: str
    input_text: str
    output_text: str
    success: bool
    cost_time_ms: int
