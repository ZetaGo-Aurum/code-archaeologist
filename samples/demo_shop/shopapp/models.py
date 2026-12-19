"""Domain entities for the demo shop."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class OrderStatus(str, Enum):
    """Lifecycle of an order."""

    NEW = "new"
    PAID = "paid"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"


@dataclass
class Product:
    """A product that can be ordered."""

    sku: str
    name: str
    price_cents: int
    stock: int = 0


@dataclass
class User:
    """A customer."""

    id: str
    email: str
    is_active: bool = True


@dataclass
class Order:
    """An order with line items."""

    id: str
    user_id: str
    items: list[tuple[Product, int]] = field(default_factory=list)
    status: OrderStatus = OrderStatus.NEW
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def total_cents(self) -> int:
        """Return the order total in cents."""
        return sum(product.price_cents * quantity for product, quantity in self.items)

    def add_item(self, product: Product, quantity: int) -> None:
        """Add a quantity of a product to the order."""
        if quantity < 1:
            raise ValueError("quantity must be positive")
        if product.stock < quantity:
            raise ValueError("not enough stock")
        self.items.append((product, quantity))

    def cancel(self) -> None:
        """Cancel the order if it has not been shipped."""
        if self.status == OrderStatus.SHIPPED:
            raise ValueError("shipped orders cannot be cancelled")
        self.status = OrderStatus.CANCELLED
