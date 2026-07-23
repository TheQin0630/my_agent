import io
import json
import logging
import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


PROJECT_DIR = Path(__file__).resolve().parents[1] / "agent_flow"
sys.path.insert(0, str(PROJECT_DIR))

from agents import MultiAgentOrchestrator
from api import InMemorySessionStore, create_app
from memory import SessionState
from observability import (
    StructuredJsonFormatter,
    TelemetryCollector,
    request_id_context,
)


class TelemetryCollectorTest(unittest.TestCase):
    def test_summary_reports_red_metrics_and_percentiles(self):
        telemetry = TelemetryCollector()
        for duration, status in [(10, 200), (20, 200), (30, 500), (40, 200)]:
            telemetry.record_http("GET", "/api/v1/items/{item_id}", status, duration)

        summary = telemetry.summary()

        self.assertEqual(4, summary["requests"]["total"])
        self.assertEqual(1, summary["requests"]["errors"])
        self.assertEqual(0.25, summary["requests"]["error_rate"])
        self.assertEqual(40, summary["latency_ms"]["p95"])
        self.assertEqual(40, summary["latency_ms"]["p99"])

    def test_workflow_summary_groups_by_bounded_step_and_agent(self):
        telemetry = TelemetryCollector()
        telemetry.record_step("route_intent", "RouterAgent", True, 12)
        telemetry.record_step("agent_answer", "SalesAgent", False, 80)

        summary = telemetry.summary()

        self.assertEqual(2, summary["workflow"]["total_steps"])
        self.assertEqual(1, summary["workflow"]["failed_steps"])
        self.assertEqual(1, summary["workflow"]["by_agent"]["SalesAgent"]["errors"])
        self.assertEqual(12, summary["workflow"]["by_step"]["route_intent"]["p95_ms"])

    def test_prometheus_exposition_contains_http_and_workflow_metrics(self):
        telemetry = TelemetryCollector()
        telemetry.record_http("POST", "/api/v1/chat", 200, 25)
        telemetry.record_step("route_intent", "RouterAgent", True, 5)

        exposition = telemetry.render_prometheus().decode("utf-8")

        self.assertIn("agent_flow_http_requests_total", exposition)
        self.assertIn('route="/api/v1/chat"', exposition)
        self.assertIn("agent_flow_workflow_step_duration_seconds_bucket", exposition)


class StructuredLoggingTest(unittest.TestCase):
    def test_json_log_has_request_id_and_redacts_secrets(self):
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(StructuredJsonFormatter())
        logger = logging.getLogger("agent-flow-test-json")
        logger.handlers = [handler]
        logger.propagate = False
        logger.setLevel(logging.INFO)
        token = request_id_context.set("req-123")
        try:
            logger.info(
                "request completed",
                extra={
                    "event": "http_request_completed",
                    "safe_fields": {
                        "route": "/api/v1/chat",
                        "authorization": "Bearer secret-token",
                    },
                },
            )
        finally:
            request_id_context.reset(token)

        payload = json.loads(stream.getvalue())

        self.assertEqual("http_request_completed", payload["event"])
        self.assertEqual("req-123", payload["request_id"])
        self.assertNotIn("secret-token", stream.getvalue())
        self.assertEqual("[REDACTED]", payload["authorization"])


class ObservabilityAPITest(unittest.TestCase):
    def setUp(self):
        self.telemetry = TelemetryCollector()
        orchestrator = MultiAgentOrchestrator(telemetry=self.telemetry)
        self.client = TestClient(
            create_app(
                orchestrator=orchestrator,
                session_store=InMemorySessionStore(),
                telemetry=self.telemetry,
                admin_api_key="admin-test-key",
            )
        )

    def test_http_middleware_and_orchestrator_emit_end_to_end_metrics(self):
        response = self.client.post(
            "/api/v1/chat",
            headers={"X-Request-ID": "req-observe-1"},
            json={"session_id": "observe", "message": "企业版多少钱？"},
        )

        self.assertEqual(200, response.status_code)
        self.assertEqual("req-observe-1", response.headers["X-Request-ID"])
        self.assertEqual("nosniff", response.headers["X-Content-Type-Options"])
        self.assertEqual("DENY", response.headers["X-Frame-Options"])
        self.assertEqual("no-store", response.headers["Cache-Control"])
        summary = self.telemetry.summary()
        self.assertEqual(1, summary["requests"]["total"])
        self.assertEqual(4, summary["workflow"]["total_steps"])

    def test_metrics_endpoint_and_admin_summary_are_available(self):
        self.client.get("/health")

        metrics = self.client.get("/metrics")
        unauthorized = self.client.get("/api/v1/admin/metrics/summary")
        summary = self.client.get(
            "/api/v1/admin/metrics/summary",
            headers={"X-Admin-Key": "admin-test-key"},
        )

        self.assertEqual(200, metrics.status_code)
        self.assertIn("agent_flow_http_requests_total", metrics.text)
        self.assertEqual(401, unauthorized.status_code)
        self.assertEqual(200, summary.status_code)
        self.assertGreaterEqual(summary.json()["requests"]["total"], 2)

    def test_http_and_workflow_spans_share_one_trace(self):
        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        telemetry = TelemetryCollector(tracer=provider.get_tracer("test"))
        client = TestClient(
            create_app(
                session_store=InMemorySessionStore(),
                telemetry=telemetry,
                admin_api_key="admin-test-key",
            )
        )

        response = client.post(
            "/api/v1/chat",
            json={"session_id": "otel", "message": "企业版价格是多少？"},
        )

        self.assertEqual(200, response.status_code)
        spans = [
            span
            for span in exporter.get_finished_spans()
            if span.name == "http.request" or span.name.startswith("workflow.")
        ]
        self.assertEqual(
            {"http.request", "workflow.route_intent", "workflow.agent_answer", "workflow.session_update"},
            {span.name for span in spans},
        )
        self.assertEqual(1, len({span.context.trace_id for span in spans}))


class OrchestratorTelemetryFailureTest(unittest.TestCase):
    def test_failed_step_is_recorded_before_exception_propagates(self):
        telemetry = TelemetryCollector()
        orchestrator = MultiAgentOrchestrator(telemetry=telemetry)
        orchestrator.agents["SalesAgent"].answer = lambda *_args: (_ for _ in ()).throw(
            RuntimeError("forced")
        )

        with self.assertRaisesRegex(RuntimeError, "forced"):
            orchestrator.handle("企业版价格", SessionState(session_id="failure"))

        summary = telemetry.summary()
        self.assertEqual(1, summary["workflow"]["failed_steps"])

    def test_tool_attempts_include_duration_and_result_details(self):
        telemetry = TelemetryCollector()
        orchestrator = MultiAgentOrchestrator(telemetry=telemetry)

        result = orchestrator.handle(
            "企业版价格是多少？",
            SessionState(session_id="tool-details"),
        )

        tool_trace = next(item for item in result.trace if item.step_name == "tool_call")
        self.assertGreaterEqual(tool_trace.cost_time_ms, 0)
        self.assertEqual("knowledge_search", tool_trace.details["tool_name"])
        self.assertTrue(tool_trace.details["success"])
        self.assertIn("进阶版", tool_trace.details["output_summary"])


if __name__ == "__main__":
    unittest.main()
