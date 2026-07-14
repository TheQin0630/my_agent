import json
from dataclasses import dataclass
from typing import List, Optional

from llm_client import LLMClientError, OpenAICompatibleClient
from memory import SessionState


@dataclass
class RouteResult:
    rewritten_query: str
    intent: str
    target_agent: str
    confidence: float
    need_switch: bool
    reason: str


class RouterAgent:
    VALID_TARGETS = {
        "SalesAgent": "sales",
        "AfterSaleAgent": "after_sale",
        "TechAgent": "tech",
        "OrderAgent": "order",
        "HumanAgent": "human",
        "ChatAgent": "chat",
        "CalculatorAgent": "calculator",
        "MemoryAgent": "memory",
    }

    def __init__(
        self,
        llm_client: Optional[OpenAICompatibleClient] = None,
        enable_llm_router: bool = False,
        low_confidence_threshold: float = 0.6,
    ) -> None:
        self.llm_client = llm_client
        self.enable_llm_router = enable_llm_router
        self.low_confidence_threshold = low_confidence_threshold

    def route(self, user_input: str, session: SessionState) -> RouteResult:
        if self.enable_llm_router and self.llm_client:
            llm_route = self._route_with_llm(user_input, session)
            if llm_route:
                return llm_route
            fallback = self._route_with_rules(user_input, session)
            fallback.reason = f"rule_fallback after invalid llm route; {fallback.reason}"
            return fallback

        return self._route_with_rules(user_input, session)

    def _route_with_rules(self, user_input: str, session: SessionState) -> RouteResult:
        lowered = user_input.lower()

        if self._looks_like_math(user_input):
            return self._build_result(user_input, "calculator", "CalculatorAgent", 0.95, session)

        if self._looks_like_memory_update(user_input):
            return self._build_result(user_input, "memory", "MemoryAgent", 0.9, session)

        if self._contains_any(lowered, ["退款", "退货", "售后", "投诉", "refund"]):
            return self._build_result(user_input, "after_sale", "AfterSaleAgent", 0.92, session)

        if self._contains_any(lowered, ["价格", "收费", "定价", "套餐", "购买", "pricing", "price"]):
            return self._build_result(user_input, "sales", "SalesAgent", 0.9, session)

        if self._contains_any(lowered, ["安装", "配置", "运行", "启动", "报错", "api", "key", "deepseek", "install"]):
            return self._build_result(user_input, "tech", "TechAgent", 0.88, session)

        return self._build_result(user_input, "chat", "ChatAgent", 0.75, session)

    def _route_with_llm(self, user_input: str, session: SessionState) -> Optional[RouteResult]:
        messages = [
            {
                "role": "system",
                "content": (
                    "你是多 Agent 系统的 RouterAgent。"
                    "只输出 JSON，不要输出解释文字。"
                    "JSON 字段必须包含 rewritten_query, intent, target_agent, confidence, need_switch, reason。"
                    "target_agent 只能是 SalesAgent, AfterSaleAgent, TechAgent, OrderAgent, HumanAgent, ChatAgent, CalculatorAgent, MemoryAgent。"
                    "如果不确定，降低 confidence。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"当前 Agent: {session.current_agent}\n"
                    f"用户输入: {user_input}"
                ),
            },
        ]
        try:
            raw = self.llm_client.chat(messages)
            data = json.loads(raw)
            return self._route_result_from_llm_data(data, user_input, session)
        except (LLMClientError, json.JSONDecodeError, TypeError, ValueError, KeyError):
            return None

    def _route_result_from_llm_data(
        self,
        data: dict,
        user_input: str,
        session: SessionState,
    ) -> RouteResult:
        target_agent = str(data["target_agent"])
        if target_agent not in self.VALID_TARGETS:
            raise ValueError(f"Unsupported target_agent: {target_agent}")

        confidence = float(data["confidence"])
        if confidence < self.low_confidence_threshold:
            return RouteResult(
                rewritten_query=str(data.get("rewritten_query") or user_input).strip(),
                intent="human",
                target_agent="HumanAgent",
                confidence=confidence,
                need_switch=session.current_agent != "human",
                reason=f"llm low_confidence; {data.get('reason', '')}",
            )

        intent = str(data.get("intent") or self.VALID_TARGETS[target_agent])
        expected_intent = self.VALID_TARGETS[target_agent]
        if target_agent in {"CalculatorAgent", "MemoryAgent"}:
            intent = expected_intent

        return RouteResult(
            rewritten_query=str(data.get("rewritten_query") or user_input).strip(),
            intent=intent,
            target_agent=target_agent,
            confidence=confidence,
            need_switch=session.current_agent != intent,
            reason=f"llm; {data.get('reason', '')}",
        )

    @staticmethod
    def _contains_any(text: str, keywords: List[str]) -> bool:
        return any(keyword.lower() in text for keyword in keywords)

    @staticmethod
    def _looks_like_math(text: str) -> bool:
        math_chars = set("+-*/()^.")
        has_digit = any(ch.isdigit() for ch in text)
        has_operator = any(ch in math_chars for ch in text)
        return has_digit and has_operator

    @staticmethod
    def _looks_like_memory_update(text: str) -> bool:
        return any(trigger in text for trigger in ["记住", "我的名字是", "你要记住", "以后叫我"])

    @staticmethod
    def _build_result(
        user_input: str,
        intent: str,
        target_agent: str,
        confidence: float,
        session: SessionState,
    ) -> RouteResult:
        return RouteResult(
            rewritten_query=user_input.strip(),
            intent=intent,
            target_agent=target_agent,
            confidence=confidence,
            need_switch=session.current_agent != intent,
            reason=f"matched {intent} intent",
        )
