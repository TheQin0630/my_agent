import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx


PROJECT_DIR = Path(__file__).resolve().parents[1] / "agent_flow"
sys.path.insert(0, str(PROJECT_DIR))

from agents import MultiAgentOrchestrator
from commerce import (
    AfterSaleCreateCommand,
    AfterSaleType,
    CommerceProviderError,
    DuplicateRequestError,
    HttpCommerceProvider,
    InMemoryCommerceProvider,
    OrderNotFoundError,
    OrderStatus,
    build_commerce_provider_from_env,
)
from memory import SessionState
from observability import TelemetryCollector
from tools import OrderQueryTool


class CommerceProviderTest(unittest.TestCase):
    def setUp(self):
        self.provider = InMemoryCommerceProvider.with_demo_data()

    def test_get_order_returns_only_the_customers_order(self):
        order = self.provider.get_order("ORD-1001", "CUST-001")

        self.assertEqual("ORD-1001", order.order_id)
        self.assertEqual(OrderStatus.SHIPPED, order.status)
        self.assertEqual("SF1234567890", order.tracking_number)

    def test_get_order_hides_orders_owned_by_other_customers(self):
        with self.assertRaises(OrderNotFoundError):
            self.provider.get_order("ORD-1001", "CUST-OTHER")

    def test_check_after_sale_eligibility_returns_policy_result(self):
        result = self.provider.check_after_sale_eligibility(
            "ORD-1002",
            "CUST-001",
            AfterSaleType.REFUND,
        )

        self.assertTrue(result.is_eligible)
        self.assertEqual("199.00", result.refundable_amount)
        self.assertEqual("CNY", result.currency)

    def test_create_after_sale_is_idempotent(self):
        command = AfterSaleCreateCommand(
            order_id="ORD-1002",
            customer_id="CUST-001",
            request_type=AfterSaleType.REFUND,
            reason="商品不符合预期",
        )

        first = self.provider.create_after_sale(command, idempotency_key="same-key")
        second = self.provider.create_after_sale(command, idempotency_key="same-key")

        self.assertEqual(first.request_id, second.request_id)
        self.assertEqual(1, self.provider.after_sale_request_count)

    def test_reusing_idempotency_key_with_different_payload_is_rejected(self):
        first_command = AfterSaleCreateCommand(
            order_id="ORD-1002",
            customer_id="CUST-001",
            request_type=AfterSaleType.REFUND,
            reason="商品不符合预期",
        )
        changed_command = AfterSaleCreateCommand(
            order_id="ORD-1002",
            customer_id="CUST-001",
            request_type=AfterSaleType.EXCHANGE,
            reason="需要换货",
        )
        self.provider.create_after_sale(first_command, idempotency_key="same-key")

        with self.assertRaisesRegex(DuplicateRequestError, "幂等键"):
            self.provider.create_after_sale(changed_command, idempotency_key="same-key")

    def test_order_query_tool_returns_structured_metadata(self):
        result = OrderQueryTool(
            provider=self.provider,
            customer_id="CUST-001",
        ).run("帮我查一下订单 ORD-1001 的物流")

        self.assertTrue(result.success)
        self.assertIn("已发货", result.output)
        self.assertEqual("SHIPPED", result.metadata["status"])


class OrderAgentTest(unittest.TestCase):
    def test_order_question_routes_to_order_agent_without_llm(self):
        provider = InMemoryCommerceProvider.with_demo_data()
        orchestrator = MultiAgentOrchestrator(commerce_provider=provider)
        session = SessionState(session_id="order-agent")

        result = orchestrator.handle("订单 ORD-1001 的物流到哪里了？", session)

        self.assertEqual("OrderAgent", result.route.target_agent)
        self.assertEqual("order", result.route.intent)
        self.assertIn("SF1234567890", result.answer)
        tool_trace = [item for item in result.trace if item.step_name == "tool_call"]
        self.assertEqual("order_query", tool_trace[0].output_text)

    def test_order_agent_requires_an_order_number(self):
        provider = InMemoryCommerceProvider.with_demo_data()
        orchestrator = MultiAgentOrchestrator(commerce_provider=provider)
        session = SessionState(session_id="order-no-id")

        result = orchestrator.handle("帮我查订单物流", session)

        self.assertEqual("OrderAgent", result.route.target_agent)
        self.assertIn("订单号", result.answer)
        tool_trace = [item for item in result.trace if item.step_name == "tool_call"]
        self.assertFalse(tool_trace[0].success)


class HttpCommerceProviderTest(unittest.TestCase):
    def test_http_provider_emits_dependency_metrics(self):
        telemetry = TelemetryCollector()
        client = httpx.Client(
            base_url="https://commerce.example.test",
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200,
                    json={
                        "order_id": "ORD-9001",
                        "status": "PAID",
                        "total_amount": "88.00",
                        "currency": "CNY",
                        "created_at": "2026-07-20T08:00:00Z",
                    },
                )
            ),
        )
        provider = HttpCommerceProvider(
            client=client,
            api_token="test-token",
            telemetry=telemetry,
        )

        provider.get_order("ORD-9001", "CUST-001")

        summary = telemetry.summary()
        self.assertEqual(1, summary["dependencies"]["total_calls"])
        self.assertIn("commerce", summary["dependencies"]["by_dependency"])

    def test_get_order_sends_auth_and_validates_response(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual("Bearer test-token", request.headers["Authorization"])
            self.assertEqual("CUST-001", request.headers["X-Customer-ID"])
            return httpx.Response(
                200,
                json={
                    "order_id": "ORD-9001",
                    "status": "SHIPPED",
                    "total_amount": "88.00",
                    "currency": "CNY",
                    "created_at": "2026-07-20T08:00:00Z",
                    "tracking_number": "YT123",
                    "carrier": "圆通速递",
                },
            )

        client = httpx.Client(
            base_url="https://commerce.example.test",
            transport=httpx.MockTransport(handler),
        )
        provider = HttpCommerceProvider(client=client, api_token="test-token")

        order = provider.get_order("ORD-9001", "CUST-001")

        self.assertEqual(OrderStatus.SHIPPED, order.status)
        self.assertEqual("YT123", order.tracking_number)

    def test_malformed_upstream_response_is_rejected(self):
        client = httpx.Client(
            base_url="https://commerce.example.test",
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={"order_id": "ORD-9001"})
            ),
        )
        provider = HttpCommerceProvider(client=client, api_token="test-token")

        with self.assertRaisesRegex(CommerceProviderError, "响应格式"):
            provider.get_order("ORD-9001", "CUST-001")

    def test_create_after_sale_forwards_idempotency_key(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual("provider-key", request.headers["Idempotency-Key"])
            return httpx.Response(
                201,
                json={
                    "request_id": "AS-UPSTREAM-1",
                    "order_id": "ORD-9001",
                    "request_type": "REFUND",
                    "reason": "测试退款",
                    "status": "SUBMITTED",
                    "created_at": "2026-07-22T08:00:00Z",
                },
            )

        client = httpx.Client(
            base_url="https://commerce.example.test",
            transport=httpx.MockTransport(handler),
        )
        provider = HttpCommerceProvider(client=client, api_token="test-token")

        result = provider.create_after_sale(
            AfterSaleCreateCommand(
                order_id="ORD-9001",
                customer_id="CUST-001",
                request_type=AfterSaleType.REFUND,
                reason="测试退款",
            ),
            idempotency_key="provider-key",
        )

        self.assertEqual("AS-UPSTREAM-1", result.request_id)

    def test_factory_rejects_http_provider_without_required_configuration(self):
        with patch.dict("os.environ", {"COMMERCE_PROVIDER": "http"}, clear=True):
            with self.assertRaisesRegex(ValueError, "COMMERCE_BASE_URL"):
                build_commerce_provider_from_env()


if __name__ == "__main__":
    unittest.main()
