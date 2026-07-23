from datetime import datetime
from time import perf_counter
from typing import Any, Dict, Optional

import httpx
from opentelemetry.propagate import inject
from observability import TelemetryCollector

from .models import (
    AfterSaleCreateCommand,
    AfterSaleEligibility,
    AfterSaleRequest,
    AfterSaleStatus,
    AfterSaleType,
    Order,
    OrderStatus,
)
from .provider import CommerceProviderError, DuplicateRequestError, OrderNotFoundError


class HttpCommerceProvider:
    """Adapter for an upstream system that implements our commerce contract."""

    def __init__(
        self,
        api_token: str,
        client: Optional[httpx.Client] = None,
        base_url: Optional[str] = None,
        timeout_seconds: float = 5.0,
        telemetry: Optional[TelemetryCollector] = None,
    ) -> None:
        if not api_token.strip():
            raise ValueError("commerce api_token cannot be empty")
        if client is None and not base_url:
            raise ValueError("base_url is required when client is not injected")
        self.api_token = api_token
        self.telemetry = telemetry
        self.client = client or httpx.Client(
            base_url=str(base_url).rstrip("/"),
            timeout=httpx.Timeout(timeout_seconds),
        )

    def get_order(self, order_id: str, customer_id: str) -> Order:
        data = self._request(
            "GET",
            f"/v1/orders/{order_id}",
            customer_id=customer_id,
        )
        try:
            return Order(
                order_id=_required_str(data, "order_id"),
                customer_id=customer_id,
                status=OrderStatus(_required_str(data, "status")),
                total_amount=_required_str(data, "total_amount"),
                currency=_required_str(data, "currency"),
                created_at=_parse_datetime(data, "created_at"),
                tracking_number=_optional_str(data, "tracking_number"),
                carrier=_optional_str(data, "carrier"),
                delivered_at=_parse_optional_datetime(data, "delivered_at"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise CommerceProviderError("上游订单响应格式不符合契约。") from exc

    def check_after_sale_eligibility(
        self,
        order_id: str,
        customer_id: str,
        request_type: AfterSaleType,
    ) -> AfterSaleEligibility:
        data = self._request(
            "POST",
            "/v1/after-sales/eligibility",
            customer_id=customer_id,
            json={"order_id": order_id, "request_type": request_type.value},
        )
        try:
            return AfterSaleEligibility(
                order_id=_required_str(data, "order_id"),
                request_type=AfterSaleType(_required_str(data, "request_type")),
                is_eligible=_required_bool(data, "is_eligible"),
                reason_code=_required_str(data, "reason_code"),
                message=_required_str(data, "message"),
                refundable_amount=_required_str(data, "refundable_amount"),
                currency=_required_str(data, "currency"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise CommerceProviderError("上游售后资格响应格式不符合契约。") from exc

    def create_after_sale(
        self,
        command: AfterSaleCreateCommand,
        idempotency_key: str,
    ) -> AfterSaleRequest:
        data = self._request(
            "POST",
            "/v1/after-sales",
            customer_id=command.customer_id,
            idempotency_key=idempotency_key,
            json={
                "order_id": command.order_id,
                "request_type": command.request_type.value,
                "reason": command.reason,
            },
        )
        try:
            return AfterSaleRequest(
                request_id=_required_str(data, "request_id"),
                order_id=_required_str(data, "order_id"),
                customer_id=command.customer_id,
                request_type=AfterSaleType(_required_str(data, "request_type")),
                reason=_required_str(data, "reason"),
                status=AfterSaleStatus(_required_str(data, "status")),
                created_at=_parse_datetime(data, "created_at"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise CommerceProviderError("上游售后申请响应格式不符合契约。") from exc

    def _request(
        self,
        method: str,
        path: str,
        customer_id: str,
        idempotency_key: Optional[str] = None,
        json: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "X-Customer-ID": customer_id,
            "Accept": "application/json",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        if self.telemetry:
            inject(headers)
        started = perf_counter()
        success = True
        span = (
            self.telemetry.span(
                "dependency.commerce",
                {
                    "http.request.method": method,
                    "server.address": "commerce",
                },
            )
            if self.telemetry
            else _NullContext()
        )
        try:
            with span:
                try:
                    response = self.client.request(method, path, headers=headers, json=json)
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    raise CommerceProviderError("上游订单系统暂时不可用。") from exc

                if response.status_code == 404:
                    raise OrderNotFoundError("订单不存在。")
                if response.status_code == 409:
                    raise DuplicateRequestError("上游拒绝了重复或冲突的请求。")
                if response.status_code >= 400:
                    raise CommerceProviderError(
                        f"上游订单系统请求失败，状态码 {response.status_code}。"
                    )
                try:
                    data = response.json()
                except ValueError as exc:
                    raise CommerceProviderError("上游响应不是有效 JSON。") from exc
                if not isinstance(data, dict):
                    raise CommerceProviderError("上游响应格式不符合契约。")
                return data
        except Exception:
            success = False
            raise
        finally:
            if self.telemetry:
                self.telemetry.record_dependency(
                    "commerce",
                    f"{method.upper()} {self._operation_name(path)}",
                    success,
                    int((perf_counter() - started) * 1000),
                )

    @staticmethod
    def _operation_name(path: str) -> str:
        if path.startswith("/v1/orders/"):
            return "/v1/orders/{order_id}"
        return path[:128]


class _NullContext:
    def __enter__(self):
        return None

    def __exit__(self, exc_type, exc_value, traceback):
        return False


def _required_str(data: Dict[str, Any], key: str) -> str:
    value = data[key]
    if not isinstance(value, str) or not value:
        raise TypeError(key)
    return value


def _optional_str(data: Dict[str, Any], key: str) -> Optional[str]:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(key)
    return value


def _required_bool(data: Dict[str, Any], key: str) -> bool:
    value = data[key]
    if not isinstance(value, bool):
        raise TypeError(key)
    return value


def _parse_datetime(data: Dict[str, Any], key: str) -> datetime:
    return datetime.fromisoformat(_required_str(data, key).replace("Z", "+00:00"))


def _parse_optional_datetime(data: Dict[str, Any], key: str) -> Optional[datetime]:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(key)
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
