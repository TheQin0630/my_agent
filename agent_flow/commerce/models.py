from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class OrderStatus(str, Enum):
    PENDING_PAYMENT = "PENDING_PAYMENT"
    PAID = "PAID"
    SHIPPED = "SHIPPED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
    REFUNDING = "REFUNDING"
    REFUNDED = "REFUNDED"


class AfterSaleType(str, Enum):
    REFUND = "REFUND"
    RETURN_REFUND = "RETURN_REFUND"
    EXCHANGE = "EXCHANGE"


class AfterSaleStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    REVIEWING = "REVIEWING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    COMPLETED = "COMPLETED"


@dataclass(frozen=True)
class Order:
    order_id: str
    customer_id: str
    status: OrderStatus
    total_amount: str
    currency: str
    created_at: datetime
    tracking_number: Optional[str] = None
    carrier: Optional[str] = None
    delivered_at: Optional[datetime] = None


@dataclass(frozen=True)
class AfterSaleEligibility:
    order_id: str
    request_type: AfterSaleType
    is_eligible: bool
    reason_code: str
    message: str
    refundable_amount: str
    currency: str


@dataclass(frozen=True)
class AfterSaleCreateCommand:
    order_id: str
    customer_id: str
    request_type: AfterSaleType
    reason: str


@dataclass(frozen=True)
class AfterSaleRequest:
    request_id: str
    order_id: str
    customer_id: str
    request_type: AfterSaleType
    reason: str
    status: AfterSaleStatus
    created_at: datetime
