from dataclasses import dataclass
from time import perf_counter
from typing import Dict, List, Optional
from uuid import uuid4

from agents.base import BusinessAgent
from agents.calculator import CalculatorAgent
from agents.chat import ChatAgent
from agents.memory_agent import MemoryAgent
from agents.router import RouteResult, RouterAgent
from llm_client import OpenAICompatibleClient
from memory import SessionState
from tracing import TraceRecord


@dataclass
class AgentRunResult:
    route: RouteResult
    answer: str
    trace: List[TraceRecord]


class MultiAgentOrchestrator:
    def __init__(
        self,
        llm_client: Optional[OpenAICompatibleClient] = None,
        enable_llm_router: bool = False,
    ) -> None:
        self.router = RouterAgent(llm_client=llm_client, enable_llm_router=enable_llm_router)
        self.agents: Dict[str, BusinessAgent] = {
            "SalesAgent": BusinessAgent(
                name="SalesAgent",
                agent_key="sales",
                fallback_answer="售前咨询：我可以回答价格、套餐、产品功能和购买相关问题。",
            ),
            "AfterSaleAgent": BusinessAgent(
                name="AfterSaleAgent",
                agent_key="after_sale",
                fallback_answer="售后支持：我可以处理退款、退货、投诉和人工客服转接相关问题。",
            ),
            "TechAgent": BusinessAgent(
                name="TechAgent",
                agent_key="tech",
                fallback_answer="技术支持：我可以处理安装、配置、接口、密钥和报错相关问题。",
            ),
            "CalculatorAgent": CalculatorAgent(),
            "MemoryAgent": MemoryAgent(),
            "HumanAgent": BusinessAgent(
                name="HumanAgent",
                agent_key="human",
                fallback_answer="这个问题需要人工客服进一步确认，我已经为你转人工处理。",
            ),
            "ChatAgent": ChatAgent(llm_client=llm_client),
        }

    def handle(self, user_input: str, session: SessionState) -> AgentRunResult:
        trace_id = str(uuid4())
        turn_trace: List[TraceRecord] = []

        route = self._record_step(
            trace_id=trace_id,
            step_name="route_intent",
            agent_name="RouterAgent",
            input_text=user_input,
            func=lambda: self.router.route(user_input, session),
            formatter=lambda item: item.target_agent,
            turn_trace=turn_trace,
        )

        agent = self.agents[route.target_agent]
        answer = self._record_step(
            trace_id=trace_id,
            step_name="agent_answer",
            agent_name=agent.name,
            input_text=route.rewritten_query,
            func=lambda: agent.answer(route.rewritten_query, session),
            formatter=str,
            turn_trace=turn_trace,
        )
        self._record_tool_call(trace_id, agent, turn_trace)

        self._record_step(
            trace_id=trace_id,
            step_name="session_update",
            agent_name="SessionState",
            input_text=session.current_agent,
            func=lambda: self._update_session(session, route.intent, user_input, answer),
            formatter=str,
            turn_trace=turn_trace,
        )
        session.trace_records.extend(turn_trace)

        return AgentRunResult(route=route, answer=answer, trace=turn_trace)

    @staticmethod
    def _record_tool_call(
        trace_id: str,
        agent: BusinessAgent,
        turn_trace: List[TraceRecord],
    ) -> None:
        tool_result = getattr(agent, "last_tool_result", None)
        if tool_result is None:
            return
        turn_trace.append(
            TraceRecord(
                trace_id=trace_id,
                step_name="tool_call",
                agent_name=agent.name,
                input_text=agent.agent_key,
                output_text=tool_result.tool_name,
                success=tool_result.success,
                cost_time_ms=0,
            )
        )

    @staticmethod
    def _update_session(
        session: SessionState,
        current_agent: str,
        user_input: str,
        answer: str,
    ) -> str:
        session.current_agent = current_agent
        session.recent_messages.append({"role": "user", "content": user_input})
        session.recent_messages.append({"role": "assistant", "content": answer})
        session.recent_messages = session.recent_messages[-10:]
        return current_agent

    @staticmethod
    def _record_step(
        trace_id: str,
        step_name: str,
        agent_name: str,
        input_text: str,
        func,
        formatter,
        turn_trace: List[TraceRecord],
    ):
        start = perf_counter()
        success = True
        try:
            output = func()
            return output
        except Exception as exc:
            success = False
            output = exc
            raise
        finally:
            turn_trace.append(
                TraceRecord(
                    trace_id=trace_id,
                    step_name=step_name,
                    agent_name=agent_name,
                    input_text=input_text,
                    output_text=formatter(output),
                    success=success,
                    cost_time_ms=int((perf_counter() - start) * 1000),
                )
            )
