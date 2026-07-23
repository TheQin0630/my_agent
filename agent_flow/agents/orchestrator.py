from dataclasses import dataclass
from time import perf_counter
from typing import Dict, List, Optional
from uuid import uuid4

from agents.base import BusinessAgent
from agents.calculator import CalculatorAgent
from agents.chat import ChatAgent
from agents.memory_agent import MemoryAgent
from agents.order import OrderAgent
from agents.router import RouteResult, RouterAgent
from commerce import CommerceProvider, InMemoryCommerceProvider
from llm_client import OpenAICompatibleClient
from memory import SessionState
from rag import RagService
from observability import TelemetryCollector, trace_id_context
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
        commerce_provider: Optional[CommerceProvider] = None,
        rag_service: Optional[RagService] = None,
        telemetry: Optional[TelemetryCollector] = None,
    ) -> None:
        self.telemetry = telemetry
        self.commerce_provider = commerce_provider or InMemoryCommerceProvider.with_demo_data()
        self.router = RouterAgent(llm_client=llm_client, enable_llm_router=enable_llm_router)
        self.agents: Dict[str, BusinessAgent] = {
            "SalesAgent": BusinessAgent(
                name="SalesAgent",
                agent_key="sales",
                fallback_answer="售前咨询：我可以回答价格、套餐、产品功能和购买相关问题。",
                rag_service=rag_service,
            ),
            "AfterSaleAgent": BusinessAgent(
                name="AfterSaleAgent",
                agent_key="after_sale",
                fallback_answer="售后支持：我可以处理退款、退货、投诉和人工客服转接相关问题。",
                rag_service=rag_service,
            ),
            "TechAgent": BusinessAgent(
                name="TechAgent",
                agent_key="tech",
                fallback_answer="技术支持：我可以处理安装、配置、接口、密钥和报错相关问题。",
                rag_service=rag_service,
            ),
            "CalculatorAgent": CalculatorAgent(),
            "MemoryAgent": MemoryAgent(),
            "OrderAgent": OrderAgent(self.commerce_provider),
            "HumanAgent": BusinessAgent(
                name="HumanAgent",
                agent_key="human",
                fallback_answer="这个问题需要人工客服进一步确认，我已经为你转人工处理。",
            ),
            "ChatAgent": ChatAgent(llm_client=llm_client),
        }

    def handle(self, user_input: str, session: SessionState) -> AgentRunResult:
        trace_id = str(uuid4())
        token = trace_id_context.set(trace_id)
        try:
            return self._handle_turn(user_input, session, trace_id)
        finally:
            trace_id_context.reset(token)

    def _handle_turn(
        self,
        user_input: str,
        session: SessionState,
        trace_id: str,
    ) -> AgentRunResult:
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
        session.add_trace_records(turn_trace)

        return AgentRunResult(route=route, answer=answer, trace=turn_trace)

    def _record_tool_call(
        self,
        trace_id: str,
        agent: BusinessAgent,
        turn_trace: List[TraceRecord],
    ) -> None:
        executions = getattr(agent, "tool_executions", [])
        if not executions:
            return
        for execution in executions:
            result = execution.result
            output_summary = result.output if result.success else result.error
            turn_trace.append(
                TraceRecord(
                    trace_id=trace_id,
                    step_name="tool_call",
                    agent_name=agent.name,
                    input_text=execution.input_text,
                    output_text=result.tool_name,
                    success=result.success,
                    cost_time_ms=execution.duration_ms,
                    details={
                        "tool_name": result.tool_name,
                        "success": result.success,
                        "output_summary": output_summary[:2000],
                        "metadata": result.metadata,
                    },
                )
            )
            if self.telemetry:
                self.telemetry.record_step(
                    "tool_call",
                    agent.name,
                    result.success,
                    execution.duration_ms,
                )

    @staticmethod
    def _update_session(
        session: SessionState,
        current_agent: str,
        user_input: str,
        answer: str,
    ) -> str:
        session.current_agent = current_agent
        session.add_message("user", user_input)
        session.add_message("assistant", answer)
        return current_agent

    def _record_step(
        self,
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
        span_context = (
            self.telemetry.span(
                f"workflow.{step_name}",
                {
                    "agent_flow.step": step_name,
                    "agent_flow.agent": agent_name,
                },
            )
            if self.telemetry
            else _null_span()
        )
        with span_context:
            try:
                output = func()
                return output
            except Exception as exc:
                success = False
                output = exc
                raise
            finally:
                duration_ms = int((perf_counter() - start) * 1000)
                if self.telemetry:
                    self.telemetry.record_step(
                        step_name,
                        agent_name,
                        success,
                        duration_ms,
                    )
                try:
                    formatted_output = formatter(output)
                except Exception:
                    formatted_output = str(output)
                turn_trace.append(
                    TraceRecord(
                        trace_id=trace_id,
                        step_name=step_name,
                        agent_name=agent_name,
                        input_text=input_text,
                        output_text=formatted_output,
                        success=success,
                        cost_time_ms=duration_ms,
                    )
                )


class _null_span:
    def __enter__(self):
        return None

    def __exit__(self, exc_type, exc_value, traceback):
        return False
