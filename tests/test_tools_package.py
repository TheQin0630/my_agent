import sys
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1] / "simple_agent_demo"
sys.path.insert(0, str(PROJECT_DIR))

from agents import MultiAgentOrchestrator
from memory import SessionState
from tools import (
    CalculatorTool,
    KnowledgeSearchTool,
    MemoryTool,
    ToolResult,
    evaluate_expression,
)


class ToolsPackageTest(unittest.TestCase):
    def test_calculator_tool_returns_structured_result(self):
        result = CalculatorTool().run("2 * (3 + 4)")

        self.assertIsInstance(result, ToolResult)
        self.assertTrue(result.success)
        self.assertEqual("calculator", result.tool_name)
        self.assertEqual("14", result.output)

    def test_memory_tool_extracts_note(self):
        result = MemoryTool().run("记住我叫小秦")

        self.assertTrue(result.success)
        self.assertEqual("memory", result.tool_name)
        self.assertEqual("我叫小秦", result.metadata["note"])
        self.assertIn("我记住了", result.output)

    def test_knowledge_search_tool_returns_local_answer(self):
        result = KnowledgeSearchTool(agent_key="after_sale").run("退款多久到账？")

        self.assertTrue(result.success)
        self.assertEqual("knowledge_search", result.tool_name)
        self.assertIn("退款规则", result.output)

    def test_legacy_evaluate_expression_import_still_works(self):
        self.assertEqual("14", evaluate_expression("2 * (3 + 4)"))

    def test_tool_call_is_written_to_trace(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="tools-trace")

        result = orchestrator.handle("2 * (3 + 4)", session)

        self.assertEqual("CalculatorAgent", result.route.target_agent)
        self.assertIn("tool_call", [item.step_name for item in result.trace])
        tool_records = [item for item in result.trace if item.step_name == "tool_call"]
        self.assertEqual("calculator", tool_records[0].output_text)

    def test_tool_failure_returns_readable_answer_without_crashing(self):
        orchestrator = MultiAgentOrchestrator()
        session = SessionState(session_id="tools-failure")

        result = orchestrator.handle("2 **", session)

        self.assertEqual("CalculatorAgent", result.route.target_agent)
        self.assertIn("计算失败", result.answer)
        self.assertIn("tool_call", [item.step_name for item in result.trace])


if __name__ == "__main__":
    unittest.main()
