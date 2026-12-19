"""FastAPI routes for the demo shop (presentation layer)."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from ..models import OrderStatus, Product, User
from ..repositories.memory_repo import MemoryOrderRepository
from ..services.billing import BillingService
from ..services.order_service import OrderService

app = FastAPI(title="Demo Shop")
repository = MemoryOrderRepository()
billing = BillingService(repository)
orders = OrderService(repository, billing)


@app.get("/orders")
def list_orders() -> list[dict]:
    """List all orders."""
    return [
        {"id": order.id, "status": order.status.value, "total_cents": order.total_cents()}
        for order in repository.all()
    ]


@app.get("/orders/{order_id}")
def get_order(order_id: str) -> dict:
    """Return one order or 404."""
    order = repository.get(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    return {"id": order.id, "status": order.status.value, "total_cents": order.total_cents()}


@app.post("/orders")
def create_order(user_id: str, sku: str, quantity: int = 1) -> dict:
    """Create an order with a single line item."""
    product = Product(sku=sku, name=sku.title(), price_cents=1000, stock=10)
    order = orders.create_order(User(id=user_id, email=f"{user_id}@example.com"), [(product, quantity)])
    return {"id": order.id, "status": order.status.value}


@app.post("/orders/{order_id}/pay")
def pay_order(order_id: str) -> dict:
    """Pay an order."""
    order = repository.get(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    if order.status != OrderStatus.NEW:
        raise HTTPException(status_code=409, detail="order is not payable")
    return {"paid": orders.checkout(order)}
