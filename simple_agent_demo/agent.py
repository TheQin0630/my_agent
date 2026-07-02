from dataclasses import dataclass
from typing import Optional

from memory import ConversationMemory
from llm_client import OpenAICompatibleClient, LLMClientError
from tools import build_memory_reply, evaluate_expression, extract_memory_note, search_faq


@dataclass
class AgentDecision:
    intent: str
    tool_name: Optional[str]
    reason: str


class MiniAgent:
    def __init__(self, memory: ConversationMemory, llm_client: Optional[OpenAICompatibleClient] = None) -> None:
        self.memory = memory
        self.llm_client = llm_client or OpenAICompatibleClient.from_env()

    def _chat_with_llm(self, user_text: str) -> str:
        if not self.llm_client:
            return "我已经收到你的问题，但当前还没有配置大模型 API。你可以先设置 OPENAI_API_KEY 或 LLM_API_KEY。"

        recent_history = self.memory.history[-6:]
        recent_text = "\n".join(
            f"{item['role']}: {item['content']}" for item in recent_history
        ) or "暂无"

        notes_text = "; ".join(self.memory.notes) if self.memory.notes else "暂无"

        messages = [
            {
                "role": "system",
                "content": (
                    "你是一个中文智能助手，要像认真做过上下文分析的人回答问题。"
                    "请优先结合最近对话、记忆摘要和当前主题，不要机械重复，也不要只给一句敷衍回答。"
                    "如果用户的问题不完整，可以主动补全并给出具体可执行的建议。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"当前主题：{self.memory.current_topic}\n"
                    f"记忆摘要：{self.memory.summary()}\n"
                    f"最近对话：\n{recent_text}\n\n"
                    f"记住的内容：{notes_text}\n\n"
                    f"用户问题：{user_text}"
                ),
            },
        ]

        try:
            return self.llm_client.chat(messages)
        except LLMClientError as exc:
            return f"大模型调用失败：{exc}"

    def decide(self, user_text: str) -> AgentDecision:
        lowered = user_text.lower().strip()

        if lowered in {"你好", "hi", "hello"} or "你是谁" in lowered:
            return AgentDecision(
                intent="introduce",
                tool_name=None,
                reason="用户在问身份或打招呼，不需要工具。",
            )

        if extract_memory_note(user_text):
            return AgentDecision(
                intent="memory_update",
                tool_name="memory",
                reason="用户明确要求记住信息。",
            )

        math_chars = set("+-*/()^.")
        has_digit = any(ch.isdigit() for ch in user_text)
        looks_like_math = has_digit and any(ch in math_chars for ch in user_text)
        if looks_like_math:
            return AgentDecision(
                intent="calculator",
                tool_name="calculator",
                reason="检测到数学表达式，调用计算工具。",
            )

        if search_faq(user_text):
            return AgentDecision(
                intent="faq_lookup",
                tool_name="faq_search",
                reason="检测到和知识库相关的业务关键词。",
            )

        return AgentDecision(
            intent="chat",
            tool_name=None,
            reason="没有明显工具需求，使用普通回复。",
        )

    def act(self, user_text: str, decision: AgentDecision) -> str:
        if decision.intent == "introduce":
            return self._chat_with_llm(
                "请用一句话介绍你自己，并说明你能做什么。"
            )

        if decision.intent == "memory_update":
            note = extract_memory_note(user_text)
            if note:
                self.memory.add_note(note)
                self.memory.current_topic = "memory"
                return build_memory_reply(note)
            return "我没读懂要记住什么。你可以说：记住我叫小明。"

        if decision.intent == "calculator":
            expression = user_text
            result = evaluate_expression(expression)
            self.memory.current_topic = "calculator"
            return f"计算结果：{result}"

        if decision.intent == "faq_lookup":
            answer = search_faq(user_text)
            self.memory.current_topic = "knowledge"
            return answer or "知识库里暂时没有找到相关答案。"

        self.memory.current_topic = "chat"
        return self._chat_with_llm(user_text)

    def run(self, user_text: str, show_trace: bool = True) -> str:
        self.memory.add_user_message(user_text)
        decision = self.decide(user_text)
        answer = self.act(user_text, decision)
        self.memory.add_assistant_message(answer)

        if show_trace:
            trace = [
                "[observe] 收到用户输入",
                f"[plan] intent={decision.intent}, tool={decision.tool_name or 'none'}",
                f"[plan] reason={decision.reason}",
                f"[memory] current_topic={self.memory.current_topic}",
                f"[answer] {answer}",
            ]
            return "\n".join(trace)

        return answer
