from datetime import datetime, timezone
import json
import logging
from typing import Any

from persistence.redaction import redact_sensitive_text

from .context import request_id_context, trace_id_context


SENSITIVE_FIELD_NAMES = {
    "authorization",
    "api_key",
    "apikey",
    "password",
    "secret",
    "token",
}


class StructuredJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname.lower(),
            "event": getattr(record, "event", "application_log"),
            "message": redact_sensitive_text(record.getMessage()),
            "request_id": request_id_context.get() or None,
            "trace_id": trace_id_context.get() or None,
        }
        safe_fields = getattr(record, "safe_fields", {})
        for key, value in safe_fields.items():
            lowered = key.lower()
            if lowered in SENSITIVE_FIELD_NAMES or any(
                marker in lowered for marker in ("password", "secret", "token", "api_key")
            ):
                payload[key] = "[REDACTED]"
            elif isinstance(value, str):
                payload[key] = redact_sensitive_text(value)
            elif isinstance(value, (str, int, float, bool)) or value is None:
                payload[key] = value
        if record.exc_info:
            payload["exception_type"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def build_json_logger(name: str = "agent_flow") -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not any(getattr(handler, "_agent_flow_json", False) for handler in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(StructuredJsonFormatter())
        handler._agent_flow_json = True  # type: ignore[attr-defined]
        logger.addHandler(handler)
    return logger
