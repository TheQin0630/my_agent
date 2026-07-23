from dataclasses import dataclass
from time import perf_counter

from memory import SessionState
from rag import RagService
from tools import KnowledgeSearchTool, RagSearchTool, Tool, ToolResult


@dataclass(frozen=True)
class ToolExecution:
    input_text: str
    result: ToolResult
    duration_ms: int


class BusinessAgent:
    def __init__(
        self,
        name: str,
        agent_key: str,
        fallback_answer: str,
        rag_service: RagService | None = None,
    ) -> None:
        self.name = name
        self.agent_key = agent_key
        self.fallback_answer = fallback_answer
        self.last_tool_result: ToolResult | None = None
        self.tool_executions: list[ToolExecution] = []
        self.knowledge_tool = KnowledgeSearchTool(agent_key=agent_key)
        self.rag_tool = RagSearchTool(rag_service) if rag_service else None

    def answer(self, query: str, session: SessionState) -> str:
        self._begin_tool_turn()
        self.last_tool_result = self._run_tool(self.knowledge_tool, query)
        if self.last_tool_result.success:
            return self.last_tool_result.output
        if self.rag_tool:
            self.last_tool_result = self._run_tool(self.rag_tool, query)
            if self.last_tool_result.success:
                return self.last_tool_result.output
        return self.fallback_answer

    def _begin_tool_turn(self) -> None:
        self.last_tool_result = None
        self.tool_executions = []

    def _run_tool(self, tool: Tool, input_text: str) -> ToolResult:
        started = perf_counter()
        result = tool.run(input_text)
        self.tool_executions.append(
            ToolExecution(
                input_text=input_text,
                result=result,
                duration_ms=int((perf_counter() - started) * 1000),
            )
        )
        return result
