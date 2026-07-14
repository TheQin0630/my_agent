from typing import Optional

from knowledge import search_local_knowledge

from .base import ToolResult


FAQ = {
    "refund": "退款规则：付款后 7 天内可申请退款，已发货商品需要先退回。",
    "install": "安装建议：先确认 Python 3.10+，然后运行 python main.py。",
    "pricing": "定价示例：基础版免费，进阶版支持更多工具和更长记忆。",
}


class KnowledgeSearchTool:
    name = "knowledge_search"
    description = "Searches the local knowledge base for an agent."

    def __init__(self, agent_key: str) -> None:
        self.agent_key = agent_key

    def run(self, input_text: str) -> ToolResult:
        entry = search_local_knowledge(self.agent_key, input_text)
        if not entry:
            return ToolResult(
                tool_name=self.name,
                success=False,
                output="",
                error="No local knowledge entry matched.",
                metadata={"agent_key": self.agent_key},
            )
        return ToolResult(
            tool_name=self.name,
            success=True,
            output=entry.answer,
            metadata={"agent_key": self.agent_key, "category": entry.category},
        )


def search_faq(query: str) -> Optional[str]:
    lowered = query.lower()
    if any(keyword in lowered for keyword in ["退款", "退货", "退款规则", "refund"]):
        return FAQ["refund"]
    if any(keyword in lowered for keyword in ["安装", "运行", "启动", "install"]):
        return FAQ["install"]
    if any(keyword in lowered for keyword in ["价格", "收费", "定价", "pricing"]):
        return FAQ["pricing"]
    return None
