import re

from commerce import CommerceProvider, CommerceProviderError, OrderStatus

from .base import ToolResult


ORDER_ID_PATTERN = re.compile(r"\bORD-\d+\b", re.IGNORECASE)

ORDER_STATUS_LABELS = {
    OrderStatus.PENDING_PAYMENT: "待支付",
    OrderStatus.PAID: "已支付",
    OrderStatus.SHIPPED: "已发货",
    OrderStatus.DELIVERED: "已签收",
    OrderStatus.CANCELLED: "已取消",
    OrderStatus.REFUNDING: "退款处理中",
    OrderStatus.REFUNDED: "已退款",
}


class OrderQueryTool:
    name = "order_query"
    description = "Queries an order through the configured commerce provider."

    def __init__(self, provider: CommerceProvider, customer_id: str) -> None:
        self.provider = provider
        self.customer_id = customer_id

    def run(self, input_text: str) -> ToolResult:
        match = ORDER_ID_PATTERN.search(input_text)
        if match is None:
            return ToolResult(
                tool_name=self.name,
                success=False,
                output="",
                error="请提供订单号，例如 ORD-1001。",
            )

        order_id = match.group(0).upper()
        try:
            order = self.provider.get_order(order_id, self.customer_id)
        except CommerceProviderError as exc:
            return ToolResult(
                tool_name=self.name,
                success=False,
                output="",
                error=str(exc),
                metadata={"order_id": order_id, "error_code": exc.code},
            )

        status_label = ORDER_STATUS_LABELS[order.status]
        tracking = ""
        if order.tracking_number:
            tracking = f"，物流：{order.carrier or '承运商待同步'} {order.tracking_number}"
        return ToolResult(
            tool_name=self.name,
            success=True,
            output=f"订单 {order.order_id} 当前状态：{status_label}{tracking}。",
            metadata={
                "order_id": order.order_id,
                "status": order.status.value,
                "tracking_number": order.tracking_number,
                "carrier": order.carrier,
            },
        )
