import sys
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1] / "agent_flow"
sys.path.insert(0, str(PROJECT_DIR))

from agents import MultiAgentOrchestrator
from main import format_history, format_trace
from memory import SessionState


class FakeLLMClient:
    def __init__(self):
        self.call_count = 0

    def chat(self, messages):
        self.call_count += 1
        return "fake llm answer"


class MultiAgentOrchestratorTest(unittest.TestCase):
    def test_routes_refund_question_to_after_sale_agent(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="s1")

        result = orchestrator.handle("我想退款，规则是什么？", session)

        self.assertEqual("AfterSaleAgent", result.route.target_agent)
        self.assertEqual("after_sale", session.current_agent)
        self.assertIn("退款", result.answer)
        self.assertGreaterEqual(result.route.confidence, 0.8)

    def test_routes_pricing_question_to_sales_agent(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="s2")

        result = orchestrator.handle("这个产品怎么收费？", session)

        self.assertEqual("SalesAgent", result.route.target_agent)
        self.assertEqual("sales", session.current_agent)
        self.assertIn("价格", result.answer)

    def test_routes_install_question_to_tech_agent(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="s3")

        result = orchestrator.handle("怎么安装和配置？", session)

        self.assertEqual("TechAgent", result.route.target_agent)
        self.assertEqual("tech", session.current_agent)
        self.assertIn("安装", result.answer)

    def test_routes_general_message_to_chat_agent(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="s4")

        result = orchestrator.handle("你好", session)

        self.assertEqual("ChatAgent", result.route.target_agent)
        self.assertEqual("chat", session.current_agent)
        self.assertIn("你好", result.answer)

    def test_trace_records_route_and_agent_steps(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="s5")

        result = orchestrator.handle("退款多久到账？", session)

        step_names = [item.step_name for item in result.trace]
        self.assertEqual(["route_intent", "agent_answer", "tool_call", "session_update"], step_names)
        self.assertEqual(4, len(session.trace_records))
        self.assertEqual(2, len(session.recent_messages))

    def test_cli_formatters_include_history_and_trace(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="s6")

        orchestrator.handle("怎么安装？", session)

        self.assertIn("[history]", format_history(session))
        self.assertIn("assistant", format_history(session))
        self.assertIn("[trace]", format_trace(session))
        self.assertIn("route_intent", format_trace(session))

    def test_chat_agent_uses_injected_llm_client(self):
        fake_llm = FakeLLMClient()
        orchestrator = MultiAgentOrchestrator(llm_client=fake_llm)
        session = SessionState(session_id="s7")

        result = orchestrator.handle("你是什么模型", session)

        self.assertEqual("ChatAgent", result.route.target_agent)
        self.assertEqual("fake llm answer", result.answer)
        self.assertEqual(1, fake_llm.call_count)

    def test_calculator_agent_does_not_use_llm(self):
        fake_llm = FakeLLMClient()
        orchestrator = MultiAgentOrchestrator(llm_client=fake_llm)
        session = SessionState(session_id="s8")

        result = orchestrator.handle("2 * (3 + 4)", session)

        self.assertEqual("CalculatorAgent", result.route.target_agent)
        self.assertIn("14", result.answer)
        self.assertEqual(0, fake_llm.call_count)

    def test_rule_agent_does_not_use_llm(self):
        fake_llm = FakeLLMClient()
        orchestrator = MultiAgentOrchestrator(llm_client=fake_llm)
        session = SessionState(session_id="s9")

        result = orchestrator.handle("我想退款，规则是什么？", session)

        self.assertEqual("AfterSaleAgent", result.route.target_agent)
        self.assertIn("退款规则", result.answer)
        self.assertEqual(0, fake_llm.call_count)

    def test_memory_agent_does_not_use_llm(self):
        fake_llm = FakeLLMClient()
        orchestrator = MultiAgentOrchestrator(llm_client=fake_llm)
        session = SessionState(session_id="s10")

        result = orchestrator.handle("记住我叫小秦", session)

        self.assertEqual("MemoryAgent", result.route.target_agent)
        self.assertIn("我叫小秦", result.answer)
        self.assertEqual(0, fake_llm.call_count)

    def test_contextual_follow_up_stays_with_current_business_agent(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="s11")
        orchestrator.handle("我想退款，需要满足什么条件？", session)

        result = orchestrator.handle("一般多久到账？", session)

        self.assertEqual("AfterSaleAgent", result.route.target_agent)
        self.assertEqual("after_sale", result.route.intent)
        self.assertFalse(result.route.need_switch)
        self.assertIn("session_stay", result.route.reason)

    def test_explicit_new_intent_switches_from_current_business_agent(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="s12")
        orchestrator.handle("我想退款", session)

        result = orchestrator.handle("怎么安装和配置？", session)

        self.assertEqual("TechAgent", result.route.target_agent)
        self.assertEqual("tech", session.current_agent)
        self.assertTrue(result.route.need_switch)

    def test_unrelated_message_bounces_from_business_agent_to_chat(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="s13")
        orchestrator.handle("这个产品怎么收费？", session)

        result = orchestrator.handle("讲一个笑话", session)

        self.assertEqual("ChatAgent", result.route.target_agent)
        self.assertEqual("chat", session.current_agent)
        self.assertIn("session_bounce", result.route.reason)


if __name__ == "__main__":
    unittest.main()
