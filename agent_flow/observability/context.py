from contextvars import ContextVar
import re
from uuid import uuid4


request_id_context: ContextVar[str] = ContextVar("request_id", default="")
trace_id_context: ContextVar[str] = ContextVar("trace_id", default="")


_CORRELATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def normalize_correlation_id(value: str | None) -> str:
    candidate = (value or "").strip()
    if candidate and _CORRELATION_ID_PATTERN.fullmatch(candidate):
        return candidate
    return str(uuid4())
