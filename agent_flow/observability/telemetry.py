from collections import defaultdict, deque
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
import os
from threading import Lock
from typing import Any, Iterator

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest

from .context import request_id_context, trace_id_context


@dataclass(frozen=True)
class TelemetryEvent:
    timestamp: datetime
    kind: str
    name: str
    duration_ms: int
    success: bool
    labels: dict[str, str]


class TelemetryCollector:
    def __init__(self, max_events: int = 10_000, tracer=None) -> None:
        self.registry = CollectorRegistry(auto_describe=True)
        self._events: deque[TelemetryEvent] = deque(maxlen=max_events)
        self._lock = Lock()
        self.tracer = tracer or trace.get_tracer("agent-flow")
        self.http_requests = Counter(
            "agent_flow_http_requests_total",
            "HTTP requests received by the Agent Flow API.",
            ["method", "route", "status_class"],
            registry=self.registry,
        )
        self.http_duration = Histogram(
            "agent_flow_http_request_duration_seconds",
            "HTTP request duration in seconds.",
            ["method", "route"],
            buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
            registry=self.registry,
        )
        self.workflow_steps = Counter(
            "agent_flow_workflow_steps_total",
            "Workflow step executions.",
            ["step", "agent", "status"],
            registry=self.registry,
        )
        self.workflow_duration = Histogram(
            "agent_flow_workflow_step_duration_seconds",
            "Workflow step duration in seconds.",
            ["step", "agent"],
            buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
            registry=self.registry,
        )
        self.dependency_calls = Counter(
            "agent_flow_dependency_calls_total",
            "External dependency calls.",
            ["dependency", "operation", "status"],
            registry=self.registry,
        )
        self.dependency_duration = Histogram(
            "agent_flow_dependency_duration_seconds",
            "External dependency call duration in seconds.",
            ["dependency", "operation"],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60),
            registry=self.registry,
        )

    def record_http(self, method: str, route: str, status_code: int, duration_ms: int) -> None:
        normalized_method = method.upper() if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"} else "OTHER"
        normalized_route = route if route.startswith("/") and len(route) <= 200 else "unmatched"
        status_class = f"{max(1, min(5, status_code // 100))}xx"
        self.http_requests.labels(normalized_method, normalized_route, status_class).inc()
        self.http_duration.labels(normalized_method, normalized_route).observe(duration_ms / 1000)
        self._append(
            TelemetryEvent(
                timestamp=datetime.now(timezone.utc),
                kind="http",
                name=normalized_route,
                duration_ms=max(0, duration_ms),
                success=status_code < 500,
                labels={"method": normalized_method, "status_class": status_class},
            )
        )

    def record_step(self, step: str, agent: str, success: bool, duration_ms: int) -> None:
        safe_step = step[:64] or "unknown"
        safe_agent = agent[:64] or "unknown"
        status = "success" if success else "error"
        self.workflow_steps.labels(safe_step, safe_agent, status).inc()
        self.workflow_duration.labels(safe_step, safe_agent).observe(duration_ms / 1000)
        self._append(
            TelemetryEvent(
                timestamp=datetime.now(timezone.utc),
                kind="workflow",
                name=safe_step,
                duration_ms=max(0, duration_ms),
                success=success,
                labels={"agent": safe_agent},
            )
        )

    def record_dependency(
        self,
        dependency: str,
        operation: str,
        success: bool,
        duration_ms: int,
    ) -> None:
        safe_dependency = dependency[:64] or "unknown"
        safe_operation = operation[:64] or "unknown"
        status = "success" if success else "error"
        self.dependency_calls.labels(safe_dependency, safe_operation, status).inc()
        self.dependency_duration.labels(safe_dependency, safe_operation).observe(duration_ms / 1000)
        self._append(
            TelemetryEvent(
                timestamp=datetime.now(timezone.utc),
                kind="dependency",
                name=safe_dependency,
                duration_ms=max(0, duration_ms),
                success=success,
                labels={"operation": safe_operation},
            )
        )

    @contextmanager
    def span(self, name: str, attributes: dict[str, Any] | None = None) -> Iterator[Any]:
        merged = {
            "agent_flow.request_id": request_id_context.get(),
            "agent_flow.trace_id": trace_id_context.get(),
            **(attributes or {}),
        }
        with self.tracer.start_as_current_span(name, attributes=merged) as span:
            try:
                yield span
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(trace.Status(trace.StatusCode.ERROR))
                raise

    def summary(self, window_minutes: int = 15) -> dict[str, Any]:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=max(1, window_minutes))
        with self._lock:
            events = [event for event in self._events if event.timestamp >= cutoff]
        http_events = [event for event in events if event.kind == "http"]
        workflow_events = [event for event in events if event.kind == "workflow"]
        dependency_events = [event for event in events if event.kind == "dependency"]
        durations = sorted(event.duration_ms for event in http_events)
        errors = sum(not event.success for event in http_events)
        by_agent: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "errors": 0})
        step_durations: dict[str, list[int]] = defaultdict(list)
        step_errors: dict[str, int] = defaultdict(int)
        for event in workflow_events:
            agent = event.labels["agent"]
            by_agent[agent]["total"] += 1
            by_agent[agent]["errors"] += int(not event.success)
            step_durations[event.name].append(event.duration_ms)
            step_errors[event.name] += int(not event.success)
        by_dependency: dict[str, dict[str, int]] = defaultdict(
            lambda: {"total": 0, "errors": 0}
        )
        for event in dependency_events:
            by_dependency[event.name]["total"] += 1
            by_dependency[event.name]["errors"] += int(not event.success)
        return {
            "window_minutes": max(1, window_minutes),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "requests": {
                "total": len(http_events),
                "errors": errors,
                "error_rate": round(errors / len(http_events), 6) if http_events else 0.0,
                "rate_per_minute": round(len(http_events) / max(1, window_minutes), 3),
            },
            "latency_ms": {
                "p50": self._percentile(durations, 0.50),
                "p95": self._percentile(durations, 0.95),
                "p99": self._percentile(durations, 0.99),
            },
            "workflow": {
                "total_steps": len(workflow_events),
                "failed_steps": sum(not event.success for event in workflow_events),
                "by_agent": dict(by_agent),
                "by_step": {
                    step: {
                        "total": len(values),
                        "errors": step_errors[step],
                        "p95_ms": self._percentile(sorted(values), 0.95),
                    }
                    for step, values in step_durations.items()
                },
            },
            "dependencies": {
                "total_calls": len(dependency_events),
                "failed_calls": sum(not event.success for event in dependency_events),
                "by_dependency": dict(by_dependency),
            },
        }

    def render_prometheus(self) -> bytes:
        return generate_latest(self.registry)

    def close(self) -> None:
        provider = getattr(self.tracer, "_tracer_provider", None)
        shutdown = getattr(provider, "shutdown", None)
        if callable(shutdown) and provider.__class__.__name__ == "TracerProvider":
            shutdown()

    def _append(self, event: TelemetryEvent) -> None:
        with self._lock:
            self._events.append(event)

    @staticmethod
    def _percentile(values: list[int], quantile: float) -> int:
        if not values:
            return 0
        rank = max(0, math.ceil(quantile * len(values)) - 1)
        return values[min(rank, len(values) - 1)]


def build_tracer_from_env():
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        return trace.get_tracer("agent-flow")
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    provider = TracerProvider(
        resource=Resource.create(
            {"service.name": os.getenv("OTEL_SERVICE_NAME", "agent-flow-api")}
        )
    )
    trace_endpoint = endpoint.rstrip("/")
    if not trace_endpoint.endswith("/v1/traces"):
        trace_endpoint += "/v1/traces"
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=trace_endpoint))
    )
    return provider.get_tracer("agent-flow")


def build_telemetry_from_env() -> TelemetryCollector:
    return TelemetryCollector(tracer=build_tracer_from_env())
