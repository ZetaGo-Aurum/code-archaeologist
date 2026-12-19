"""In-memory order repository used by tests and the demo API."""

from __future__ import annotations

from ..models import Order


class MemoryOrderRepository:
    """Stores orders in a dictionary keyed by order id."""

    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}

    def save(self, order: Order) -> None:
        """Insert or update an order."""
        self._orders[order.id] = order

    def get(self, order_id: str) -> Order | None:
        """Return an order by id, or None."""
        return self._orders.get(order_id)

    def all(self) -> list[Order]:
        """Return all stored orders."""
        return list(self._orders.values())

    def delete(self, order_id: str) -> bool:
        """Remove an order. Unused by the application (kept for the dead-code demo)."""
        return self._orders.pop(order_id, None) is not None
