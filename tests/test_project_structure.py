import sys
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1] / "simple_agent_demo"
sys.path.insert(0, str(PROJECT_DIR))


class ProjectStructureTest(unittest.TestCase):
    def test_new_package_imports_are_available(self):
        from agents import MultiAgentOrchestrator, RouterAgent
        from knowledge import KnowledgeEntry, search_local_knowledge
        from memory import SessionState
        from tracing import TraceRecord

        self.assertIsNotNone(MultiAgentOrchestrator)
        self.assertIsNotNone(RouterAgent)
        self.assertIsNotNone(KnowledgeEntry)
        self.assertIsNotNone(search_local_knowledge)
        self.assertIsNotNone(SessionState)
        self.assertIsNotNone(TraceRecord)

    def test_obsolete_flat_modules_are_removed(self):
        obsolete_files = [
            PROJECT_DIR / "agent.py",
            PROJECT_DIR / "knowledge_base.py",
            PROJECT_DIR / "memory.py",
            PROJECT_DIR / "multi_agent.py",
        ]

        for path in obsolete_files:
            self.assertFalse(path.exists(), f"{path.name} should be removed after package migration")


if __name__ == "__main__":
    unittest.main()
