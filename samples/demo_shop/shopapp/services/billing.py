"""Billing service.

NOTE: this module imports ``order_service`` while ``order_service`` imports
this module. That circular import is intentional so the demo project has a
known circular dependency for Code Archaeologist to report.
"""

from __future__ import annotations

from ..models import Order, OrderStatus
from ..repositories.memory_repo import MemoryOrderRepository
from .order_service import OrderService


class BillingService:
    """Charges orders and records the payment."""

    def __init__(self, repository: MemoryOrderRepository) -> None:
        self.repository = repository

    def charge(self, order: Order) -> bool:
        """Mark an order as paid when it has items and a valid total."""
        if not order.items:
            return False
        total = order.total_cents()
        if total <= 0:
            return False
        order.status = OrderStatus.PAID
        self.repository.save(order)
        return True

    def refund(self, order: Order) -> None:
        """Cancel a paid order."""
        if order.status != OrderStatus.PAID:
            raise ValueError("only paid orders can be refunded")
        order.status = OrderStatus.CANCELLED
        self.repository.save(order)

    def retry_failed_charges(self, orders: list[Order], max_attempts: int = 3) -> dict[str, int]:
        """Try to charge several orders with retries.

        This method is intentionally branchy: it is used to demonstrate
        cyclomatic complexity scoring.
        """
        charged = 0
        failed = 0
        skipped = 0
        for order in orders:
            if order.status == OrderStatus.CANCELLED:
                skipped += 1
                continue
            attempt = 0
            success = False
            while attempt < max_attempts and not success:
                attempt += 1
                if order.items and order.total_cents() > 0:
                    success = self.charge(order)
                elif attempt >= max_attempts:
                    break
            if success:
                charged += 1
            else:
                failed += 1
        return {"charged": charged, "failed": failed, "skipped": skipped}


def helper_for_legacy_billing(order: Order) -> str:
    """Unused legacy helper kept for the dead-code demo."""
    return f"{order.id}:{order.status}"
