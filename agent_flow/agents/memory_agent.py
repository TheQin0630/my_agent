from agents.base import BusinessAgent
from memory import SessionState
from tools import MemoryTool


class MemoryAgent(BusinessAgent):
    def __init__(self) -> None:
        super().__init__(
            name="MemoryAgent",
            agent_key="memory",
            fallback_answer="",
        )
        self.memory_tool = MemoryTool()

    def answer(self, query: str, session: SessionState) -> str:
        self._begin_tool_turn()
        self.last_tool_result = self._run_tool(self.memory_tool, query)
        if not self.last_tool_result.success:
            return self.last_tool_result.output
        note = self.last_tool_result.metadata["note"]
        session.add_message("memory", note)
        return self.last_tool_result.output
