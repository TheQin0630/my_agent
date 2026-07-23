from typing import Protocol

from .models import (
    AfterSaleCreateCommand,
    AfterSaleEligibility,
    AfterSaleRequest,
    AfterSaleType,
    Order,
)


class CommerceProviderError(RuntimeError):
    code = "COMMERCE_PROVIDER_ERROR"


class OrderNotFoundError(CommerceProviderError):
    code = "ORDER_NOT_FOUND"


class DuplicateRequestError(CommerceProviderError):
    code = "DUPLICATE_REQUEST"


class CommerceProvider(Protocol):
    """Minimal platform contract implemented by each real commerce adapter."""

    def get_order(self, order_id: str, customer_id: str) -> Order:
        ...

    def check_after_sale_eligibility(
        self,
        order_id: str,
        customer_id: str,
        request_type: AfterSaleType,
    ) -> AfterSaleEligibility:
        ...

    def create_after_sale(
        self,
        command: AfterSaleCreateCommand,
        idempotency_key: str,
    ) -> AfterSaleRequest:
        ...
