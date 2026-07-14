from agents.base import BusinessAgent
from memory import SessionState
from tools import CalculatorTool


class CalculatorAgent(BusinessAgent):
    def __init__(self) -> None:
        super().__init__(
            name="CalculatorAgent",
            agent_key="calculator",
            fallback_answer="",
        )
        self.calculator_tool = CalculatorTool()

    def answer(self, query: str, session: SessionState) -> str:
        self.last_tool_result = self.calculator_tool.run(query)
        if self.last_tool_result.success:
            return f"计算结果：{self.last_tool_result.output}"
        return f"计算失败：{self.last_tool_result.error}"
