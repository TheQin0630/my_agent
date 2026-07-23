import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient


PROJECT_DIR = Path(__file__).resolve().parents[1] / "agent_flow"
sys.path.insert(0, str(PROJECT_DIR))

from agents import MultiAgentOrchestrator
from api import InMemorySessionStore, create_app
from commerce import InMemoryCommerceProvider
from persistence import SessionConflictError


class ConflictingSessionStore(InMemorySessionStore):
    @staticmethod
    def save(session):
        raise SessionConflictError("stale")


class FastAPITest(unittest.TestCase):
    def setUp(self):
        self.commerce_provider = InMemoryCommerceProvider.with_demo_data()
        self.orchestrator = MultiAgentOrchestrator(
            commerce_provider=self.commerce_provider,
        )
        self.session_store = InMemorySessionStore()
        self.client = TestClient(
            create_app(
                orchestrator=self.orchestrator,
                session_store=self.session_store,
                commerce_provider=self.commerce_provider,
            )
        )

    def test_health_endpoint(self):
        response = self.client.get("/health")

        self.assertEqual(200, response.status_code)
        self.assertEqual({"status": "ok", "service": "multi-agent-api"}, response.json())

    def test_chat_creates_session_and_returns_structured_route_and_trace(self):
        response = self.client.post(
            "/api/v1/chat",
            json={"session_id": "api-chat", "message": "退款多久到账？"},
        )

        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertEqual("api-chat", data["session_id"])
        self.assertEqual("AfterSaleAgent", data["route"]["target_agent"])
        self.assertIn("退款", data["answer"])
        self.assertEqual(
            ["route_intent", "agent_answer", "tool_call", "session_update"],
            [item["step_name"] for item in data["trace"]],
        )

    def test_chat_reuses_session_across_requests(self):
        self.client.post(
            "/api/v1/chat",
            json={"session_id": "api-history", "message": "这个产品怎么收费？"},
        )
        self.client.post(
            "/api/v1/chat",
            json={"session_id": "api-history", "message": "我想退款"},
        )

        response = self.client.get("/api/v1/sessions/api-history")

        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertEqual("after_sale", data["current_agent"])
        self.assertEqual(4, len(data["recent_messages"]))
        self.assertEqual(8, data["trace_count"])

    def test_session_list_returns_recent_session_summaries(self):
        self.client.post(
            "/api/v1/chat",
            json={"session_id": "session-list-1", "message": "企业版价格"},
        )
        self.client.post(
            "/api/v1/chat",
            json={"session_id": "session-list-2", "message": "怎么安装"},
        )

        response = self.client.get("/api/v1/sessions")

        self.assertEqual(200, response.status_code)
        ids = [item["session_id"] for item in response.json()]
        self.assertIn("session-list-1", ids)
        self.assertIn("session-list-2", ids)

    def test_trace_endpoint_returns_session_trace(self):
        self.client.post(
            "/api/v1/chat",
            json={"session_id": "api-trace", "message": "2 * (3 + 4)"},
        )

        response = self.client.get("/api/v1/sessions/api-trace/traces")

        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertEqual("api-trace", data["session_id"])
        self.assertEqual(4, len(data["items"]))
        self.assertEqual("calculator", data["items"][2]["output_text"])

    def test_missing_session_returns_unified_error(self):
        response = self.client.get("/api/v1/sessions/missing")

        self.assertEqual(404, response.status_code)
        self.assertEqual("SESSION_NOT_FOUND", response.json()["code"])
        self.assertIn("request_id", response.json())

    def test_knowledge_search_reuses_local_knowledge_tool(self):
        response = self.client.post(
            "/api/v1/knowledge/search",
            json={"agent_key": "tech", "query": "怎么安装？"},
        )

        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertTrue(data["found"])
        self.assertIn("安装", data["answer"])
        self.assertEqual("install", data["metadata"]["category"])

    def test_app_uses_injected_orchestrator(self):
        self.assertIs(self.orchestrator, self.client.app.state.orchestrator)

    def test_concurrent_session_update_returns_conflict_error(self):
        client = TestClient(
            create_app(
                orchestrator=self.orchestrator,
                session_store=ConflictingSessionStore(),
                commerce_provider=self.commerce_provider,
            )
        )

        response = client.post(
            "/api/v1/chat",
            json={"session_id": "conflict", "message": "你好"},
        )

        self.assertEqual(409, response.status_code)
        self.assertEqual("SESSION_CONFLICT", response.json()["code"])

    def test_get_order_requires_customer_scope_and_returns_order(self):
        response = self.client.get(
            "/api/v1/orders/ORD-1001",
            headers={"X-Customer-ID": "CUST-001"},
        )

        self.assertEqual(200, response.status_code)
        self.assertEqual("SHIPPED", response.json()["status"])
        self.assertEqual("SF1234567890", response.json()["tracking_number"])

    def test_get_order_does_not_disclose_another_customers_order(self):
        response = self.client.get(
            "/api/v1/orders/ORD-1001",
            headers={"X-Customer-ID": "CUST-OTHER"},
        )

        self.assertEqual(404, response.status_code)
        self.assertEqual("ORDER_NOT_FOUND", response.json()["code"])

    def test_create_after_sale_requires_idempotency_key(self):
        response = self.client.post(
            "/api/v1/after-sales",
            headers={"X-Customer-ID": "CUST-001"},
            json={
                "order_id": "ORD-1002",
                "request_type": "REFUND",
                "reason": "商品不符合预期",
            },
        )

        self.assertEqual(422, response.status_code)

    def test_create_after_sale_is_idempotent_through_api(self):
        payload = {
            "order_id": "ORD-1002",
            "request_type": "REFUND",
            "reason": "商品不符合预期",
        }
        headers = {
            "X-Customer-ID": "CUST-001",
            "Idempotency-Key": "api-same-key",
        }

        first = self.client.post("/api/v1/after-sales", headers=headers, json=payload)
        second = self.client.post("/api/v1/after-sales", headers=headers, json=payload)

        self.assertEqual(201, first.status_code)
        self.assertEqual(first.json()["request_id"], second.json()["request_id"])


if __name__ == "__main__":
    unittest.main()
