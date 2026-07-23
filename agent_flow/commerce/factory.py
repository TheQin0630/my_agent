import os
from typing import Optional

from observability import TelemetryCollector

from .http_provider import HttpCommerceProvider
from .provider import CommerceProvider
from .sandbox import InMemoryCommerceProvider


def build_commerce_provider_from_env(
    telemetry: Optional[TelemetryCollector] = None,
) -> CommerceProvider:
    provider_name = os.getenv("COMMERCE_PROVIDER", "sandbox").strip().lower()
    if provider_name == "sandbox":
        return InMemoryCommerceProvider.with_demo_data()
    if provider_name != "http":
        raise ValueError(f"Unsupported COMMERCE_PROVIDER: {provider_name}")

    base_url = os.getenv("COMMERCE_BASE_URL", "").strip()
    api_token = os.getenv("COMMERCE_API_TOKEN", "").strip()
    if not base_url:
        raise ValueError("COMMERCE_BASE_URL is required for the http provider")
    if not api_token:
        raise ValueError("COMMERCE_API_TOKEN is required for the http provider")
    timeout_raw = os.getenv("COMMERCE_TIMEOUT_SECONDS", "5").strip()
    try:
        timeout_seconds = float(timeout_raw)
    except ValueError as exc:
        raise ValueError("COMMERCE_TIMEOUT_SECONDS must be a number") from exc
    if timeout_seconds <= 0:
        raise ValueError("COMMERCE_TIMEOUT_SECONDS must be positive")

    return HttpCommerceProvider(
        base_url=base_url,
        api_token=api_token,
        timeout_seconds=timeout_seconds,
        telemetry=telemetry,
    )
