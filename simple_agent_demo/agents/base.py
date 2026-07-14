from memory import SessionState
from tools import KnowledgeSearchTool, ToolResult


class BusinessAgent:
    def __init__(self, name: str, agent_key: str, fallback_answer: str) -> None:
        self.name = name
        self.agent_key = agent_key
        self.fallback_answer = fallback_answer
        self.last_tool_result: ToolResult | None = None
        self.knowledge_tool = KnowledgeSearchTool(agent_key=agent_key)

    def answer(self, query: str, session: SessionState) -> str:
        self.last_tool_result = self.knowledge_tool.run(query)
        if self.last_tool_result.success:
            return self.last_tool_result.output
        return self.fallback_answer
