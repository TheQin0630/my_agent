import sys
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1] / "simple_agent_demo"
sys.path.insert(0, str(PROJECT_DIR))

from agents import MultiAgentOrchestrator
from memory import SessionState


class FakeRouterLLM:
    def __init__(self, response: str):
        self.response = response
        self.call_count = 0

    def chat(self, messages):
        self.call_count += 1
        return self.response


class LLMRouterTest(unittest.TestCase):
    def test_valid_llm_json_routes_to_target_agent(self):
        fake_llm = FakeRouterLLM(
            '{"rewritten_query":"请查询退款规则","intent":"after_sale",'
            '"target_agent":"AfterSaleAgent","confidence":0.93,'
            '"need_switch":true,"reason":"用户询问退款"}'
        )
        orchestrator = MultiAgentOrchestrator(llm_client=fake_llm, enable_llm_router=True)
        session = SessionState(session_id="llm-valid")

        result = orchestrator.handle("我想退钱", session)

        self.assertEqual("AfterSaleAgent", result.route.target_agent)
        self.assertEqual("after_sale", result.route.intent)
        self.assertEqual("请查询退款规则", result.route.rewritten_query)
        self.assertIn("llm", result.route.reason)
        self.assertEqual(1, fake_llm.call_count)

    def test_invalid_llm_json_falls_back_to_rule_router(self):
        fake_llm = FakeRouterLLM("not json")
        orchestrator = MultiAgentOrchestrator(llm_client=fake_llm, enable_llm_router=True)
        session = SessionState(session_id="llm-invalid")

        result = orchestrator.handle("refund policy?", session)

        self.assertEqual("AfterSaleAgent", result.route.target_agent)
        self.assertEqual("after_sale", result.route.intent)
        self.assertIn("rule_fallback", result.route.reason)
        self.assertEqual(1, fake_llm.call_count)

    def test_low_confidence_llm_route_goes_to_human_agent(self):
        fake_llm = FakeRouterLLM(
            '{"rewritten_query":"这个问题不明确","intent":"chat",'
            '"target_agent":"ChatAgent","confidence":0.42,'
            '"need_switch":false,"reason":"置信度低"}'
        )
        orchestrator = MultiAgentOrchestrator(llm_client=fake_llm, enable_llm_router=True)
        session = SessionState(session_id="llm-low-confidence")

        result = orchestrator.handle("帮我处理一下那个事情", session)

        self.assertEqual("HumanAgent", result.route.target_agent)
        self.assertEqual("human", result.route.intent)
        self.assertIn("人工客服", result.answer)
        self.assertIn("low_confidence", result.route.reason)

    def test_rule_router_is_default_to_protect_local_tool_boundary(self):
        fake_llm = FakeRouterLLM(
            '{"rewritten_query":"2 * (3 + 4)","intent":"chat",'
            '"target_agent":"ChatAgent","confidence":0.99,'
            '"need_switch":true,"reason":"bad route"}'
        )
        orchestrator = MultiAgentOrchestrator(llm_client=fake_llm)
        session = SessionState(session_id="llm-disabled")

        result = orchestrator.handle("2 * (3 + 4)", session)

        self.assertEqual("CalculatorAgent", result.route.target_agent)
        self.assertIn("14", result.answer)
        self.assertEqual(0, fake_llm.call_count)


if __name__ == "__main__":
    unittest.main()
