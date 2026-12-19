"""Tests for the demo shop services."""

from __future__ import annotations

import pytest

from shopapp.models import OrderStatus, Product, User
from shopapp.repositories.memory_repo import MemoryOrderRepository
from shopapp.services.billing import BillingService
from shopapp.services.order_service import OrderService


def _make_service() -> tuple[OrderService, BillingService, MemoryOrderRepository]:
    repository = MemoryOrderRepository()
    billing = BillingService(repository)
    return OrderService(repository, billing), billing, repository


def test_create_and_pay_order() -> None:
    service, _, repository = _make_service()
    user = User(id="u1", email="u1@example.com")
    product = Product(sku="sku-1", name="Widget", price_cents=500, stock=5)
    order = service.create_order(user, [(product, 2)])
    assert order.total_cents() == 1000
    assert repository.get(order.id) is order
    assert service.checkout(order) is True
    assert order.status == OrderStatus.PAID


def test_inactive_user_is_rejected() -> None:
    service, _, _ = _make_service()
    with pytest.raises(ValueError):
        service.create_order(User(id="u2", email="u2@example.com", is_active=False), [])


def test_retry_failed_charges() -> None:
    service, billing, _ = _make_service()
    user = User(id="u3", email="u3@example.com")
    product = Product(sku="sku-2", name="Gadget", price_cents=250, stock=5)
    order = service.create_order(user, [(product, 1)])
    result = billing.retry_failed_charges([order])
    assert result == {"charged": 1, "failed": 0, "skipped": 0}
