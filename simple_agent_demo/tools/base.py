from dataclasses import dataclass, field
from typing import Any, Dict, Protocol


@dataclass
class ToolResult:
    tool_name: str
    success: bool
    output: str
    error: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


class Tool(Protocol):
    name: str
    description: str

    def run(self, input_text: str) -> ToolResult:
        ...
