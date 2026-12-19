"""Order service: creates and ships orders."""

from __future__ import annotations

from ..models import Order, OrderStatus, Product, User
from ..repositories.memory_repo import MemoryOrderRepository
from .billing import BillingService


class OrderService:
    """Coordinates order creation, payment and shipping."""

    def __init__(self, repository: MemoryOrderRepository, billing: BillingService) -> None:
        self.repository = repository
        self.billing = billing

    def create_order(self, user: User, items: list[tuple[Product, int]]) -> Order:
        """Create an order for a user and persist it."""
        if not user.is_active:
            raise ValueError("user is not active")
        order = Order(id=f"ord-{user.id}-{len(self.repository.all()) + 1}", user_id=user.id)
        for product, quantity in items:
            order.add_item(product, quantity)
            product.stock -= quantity
        self.repository.save(order)
        return order

    def checkout(self, order: Order) -> bool:
        """Charge an order and mark it as paid."""
        charged = self.billing.charge(order)
        if charged:
            self.repository.save(order)
        return charged

    def ship(self, order: Order) -> None:
        """Ship a paid order."""
        if order.status != OrderStatus.PAID:
            raise ValueError("order must be paid before shipping")
        order.status = OrderStatus.SHIPPED
        self.repository.save(order)
