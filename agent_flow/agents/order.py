from agents.base import BusinessAgent
from commerce import CommerceProvider
from memory import SessionState
from tools import OrderQueryTool


class OrderAgent(BusinessAgent):
    def __init__(self, commerce_provider: CommerceProvider) -> None:
        super().__init__(
            name="OrderAgent",
            agent_key="order",
            fallback_answer="",
        )
        self.commerce_provider = commerce_provider

    def answer(self, query: str, session: SessionState) -> str:
        self._begin_tool_turn()
        tool = OrderQueryTool(
            provider=self.commerce_provider,
            customer_id=session.customer_id,
        )
        self.last_tool_result = self._run_tool(tool, query)
        if self.last_tool_result.success:
            return self.last_tool_result.output
        return f"订单查询失败：{self.last_tool_result.error}"
