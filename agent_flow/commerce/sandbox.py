from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Dict, Iterable, Tuple
from uuid import uuid4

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


class InMemoryCommerceProvider:
    """Deterministic sandbox for development and contract tests."""

    def __init__(self, orders: Iterable[Order] = ()) -> None:
        self._orders: Dict[str, Order] = {item.order_id: item for item in orders}
        self._after_sales: Dict[str, AfterSaleRequest] = {}
        self._idempotent_results: Dict[
            Tuple[str, str],
            Tuple[AfterSaleCreateCommand, AfterSaleRequest],
        ] = {}
        self._lock = RLock()

    @classmethod
    def with_demo_data(cls) -> "InMemoryCommerceProvider":
        now = datetime.now(timezone.utc)
        return cls(
            orders=[
                Order(
                    order_id="ORD-1001",
                    customer_id="CUST-001",
                    status=OrderStatus.SHIPPED,
                    total_amount="299.00",
                    currency="CNY",
                    created_at=now - timedelta(days=2),
                    tracking_number="SF1234567890",
                    carrier="顺丰速运",
                ),
                Order(
                    order_id="ORD-1002",
                    customer_id="CUST-001",
                    status=OrderStatus.DELIVERED,
                    total_amount="199.00",
                    currency="CNY",
                    created_at=now - timedelta(days=3),
                    delivered_at=now - timedelta(days=1),
                ),
            ]
        )

    @property
    def after_sale_request_count(self) -> int:
        with self._lock:
            return len(self._after_sales)

    def get_order(self, order_id: str, customer_id: str) -> Order:
        with self._lock:
            order = self._orders.get(order_id)
            if order is None or order.customer_id != customer_id:
                # Use the same error for missing and unauthorized orders to prevent enumeration.
                raise OrderNotFoundError("订单不存在。")
            return order

    def check_after_sale_eligibility(
        self,
        order_id: str,
        customer_id: str,
        request_type: AfterSaleType,
    ) -> AfterSaleEligibility:
        order = self.get_order(order_id, customer_id)
        supported_statuses = {OrderStatus.PAID, OrderStatus.SHIPPED, OrderStatus.DELIVERED}
        within_window = (
            order.delivered_at is None
            or datetime.now(timezone.utc) <= order.delivered_at + timedelta(days=7)
        )
        eligible = order.status in supported_statuses and within_window
        return AfterSaleEligibility(
            order_id=order.order_id,
            request_type=request_type,
            is_eligible=eligible,
            reason_code="ELIGIBLE" if eligible else "POLICY_NOT_ELIGIBLE",
            message="订单当前符合售后申请条件。" if eligible else "订单当前不符合售后申请条件。",
            refundable_amount=order.total_amount if eligible else "0.00",
            currency=order.currency,
        )

    def create_after_sale(
        self,
        command: AfterSaleCreateCommand,
        idempotency_key: str,
    ) -> AfterSaleRequest:
        if not idempotency_key.strip():
            raise CommerceProviderError("幂等键不能为空。")
        cache_key = (command.customer_id, idempotency_key)
        with self._lock:
            cached = self._idempotent_results.get(cache_key)
            if cached is not None:
                cached_command, cached_result = cached
                if cached_command != command:
                    raise DuplicateRequestError("同一幂等键不能用于不同的售后申请。")
                return cached_result

            eligibility = self.check_after_sale_eligibility(
                command.order_id,
                command.customer_id,
                command.request_type,
            )
            if not eligibility.is_eligible:
                raise CommerceProviderError(eligibility.message)

            request_item = AfterSaleRequest(
                request_id=f"AS-{uuid4().hex[:12].upper()}",
                order_id=command.order_id,
                customer_id=command.customer_id,
                request_type=command.request_type,
                reason=command.reason,
                status=AfterSaleStatus.SUBMITTED,
                created_at=datetime.now(timezone.utc),
            )
            self._after_sales[request_item.request_id] = request_item
            self._idempotent_results[cache_key] = (command, request_item)
            return request_item
