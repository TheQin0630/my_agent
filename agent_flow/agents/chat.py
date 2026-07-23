from typing import Optional

from agents.base import BusinessAgent
from llm_client import LLMClientError, OpenAICompatibleClient
from memory import SessionState


class ChatAgent(BusinessAgent):
    def __init__(self, llm_client: Optional[OpenAICompatibleClient] = None) -> None:
        super().__init__(
            name="ChatAgent",
            agent_key="chat",
            fallback_answer="你好，我是 ChatAgent。你可以问售前、售后、技术配置问题，我会交给对应的子 Agent。",
        )
        self.llm_client = llm_client

    def answer(self, query: str, session: SessionState) -> str:
        if not self.llm_client:
            return self._fallback_chat_answer(query)

        recent_text = "\n".join(
            f"{item['role']}: {item['content']}" for item in session.recent_messages[-6:]
        ) or "暂无"
        messages = [
            {
                "role": "system",
                "content": (
                    "你是多 Agent 智能问答系统里的 ChatAgent。"
                    "你的职责是处理闲聊、解释系统能力、回答未命中业务 Agent 的普通问题。"
                    "回答要简洁、自然，不要每次重复自我介绍。"
                ),
            },
            {
                "role": "user",
                "content": f"最近对话：\n{recent_text}\n\n用户当前问题：{query}",
            },
        ]
        try:
            return self.llm_client.chat(messages)
        except LLMClientError as exc:
            return f"ChatAgent 调用大模型失败：{exc}"

    @staticmethod
    def _fallback_chat_answer(query: str) -> str:
        lowered = query.lower().strip()
        if "模型" in query or "model" in lowered:
            return "当前 ChatAgent 没有接入可用大模型，只在使用本地兜底回复；配置 .env 后可以走 DeepSeek 等 OpenAI 兼容模型。"
        if lowered in {"hello", "hi"} or query in {"你好", "您好"}:
            return "你好，我是 ChatAgent。你可以问售前、售后、技术配置问题，我会交给对应的子 Agent。"
        return f"我收到你的问题了：{query}。当前没有命中具体业务 Agent，因此由 ChatAgent 处理。"
