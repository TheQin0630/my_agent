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
        self.last_tool_result = self.memory_tool.run(query)
        if not self.last_tool_result.success:
            return self.last_tool_result.output
        note = self.last_tool_result.metadata["note"]
        session.recent_messages.append({"role": "memory", "content": note})
        session.recent_messages = session.recent_messages[-10:]
        return self.last_tool_result.output
