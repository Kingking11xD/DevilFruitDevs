import json
import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_account
from app.api.routes.orders import get_order_service, router
from app.repositories.order_repo import OrderRepo
from app.services.order_service import OrderService

CUSTOMER = {"id": 1, "role": "customer", "active": True, "managed_restaurant_ids": []}
ADMIN = {"id": 10, "role": "admin", "active": True, "managed_restaurant_ids": []}
STAFF = {"id": 11, "role": "restaurant_user", "active": True, "managed_restaurant_ids": [1]}

CANCEL_URL = "/orders/{}/cancel"


def make_order(order_id: int, customer_id: int, status: str = "placed") -> dict:
    """Return a valid order for tests."""
    return {
        "id": order_id,
        "customer_id": customer_id,
        "customer_name": "Test Customer",
        "restaurant_id": 1,
        "restaurant_name": "Test Restaurant",
        "source_cart_id": order_id,
        "status": status,
        "created_at": "2026-11-15T18:00:00Z",
        "delivery_address": "123 Test St",
        "items": [
            {"menu_item_id": 1, "name": "Burger", "unit_price": 1250, "quantity": 2, "line_total": 2500}
        ],
        "subtotal": 2500,
        "total": 2500,
    }


@pytest.fixture
def path(tmp_path: Path) -> Path:
    """Create a shopping file: order 1 placed and order 3 preparing for customer 1, order 2 for customer 2."""
    path = tmp_path / "shopping.json"
    orders = [make_order(1, 1), make_order(2, 2), make_order(3, 1, "preparing")]
    path.write_text(json.dumps({"carts": [], "orders": orders, "deliveries": []}), encoding="utf-8")
    return path


@pytest.fixture
def app(path: Path) -> Iterator[FastAPI]:
    """Create an app with the order routes using the isolated shopping file."""
    test_app = FastAPI()
    test_app.include_router(router)
    test_app.dependency_overrides[get_order_service] = lambda: OrderService(OrderRepo(path))
    yield test_app
    test_app.dependency_overrides.clear()


def inactive_account() -> dict:
    """Stand-in for get_current_account rejecting an inactive account."""
    raise HTTPException(status_code=403, detail="Account is inactive")


def client_as(app: FastAPI, account: dict | None) -> TestClient:
    """Return a client signed in as the account (None = no token, a function = custom check)."""
    if account is not None:
        app.dependency_overrides[get_current_account] = (
            account if callable(account) else lambda: account)
    return TestClient(app)


@pytest.mark.parametrize("account", [CUSTOMER, ADMIN])
def test_cancel_placed_order(app: FastAPI, path: Path, account: dict) -> None:
    """Test that the owning customer or an admin can cancel, and only the status changes."""
    before = json.loads(path.read_text(encoding="utf-8"))["orders"][0]

    response = client_as(app, account).post(CANCEL_URL.format(1))

    assert (response.status_code, response.json()["status"]) == (200, "cancelled")
    saved = json.loads(path.read_text(encoding="utf-8"))["orders"][0]
    assert saved == {**before, "status": "cancelled"}


def test_cancelled_order_stays_in_history(app: FastAPI) -> None:
    """Test that the customer still sees the cancelled order with its saved details."""
    client = client_as(app, CUSTOMER)
    client.post(CANCEL_URL.format(1))

    order = client.get("/orders/1").json()

    assert (order["status"], order["items"][0]["name"]) == ("cancelled", "Burger")


@pytest.mark.parametrize(
    "account, order_id, status_code",
    [
        (CUSTOMER, 3, 409),          # already preparing
        (CUSTOMER, 2, 404),          # another customer's order
        (CUSTOMER, 999, 404),        # missing
        (CUSTOMER, 0, 422),          # invalid ID
        (STAFF, 1, 403),             # staff can't cancel
        (inactive_account, 1, 403),  # inactive account
        (None, 1, 401),              # no token
    ],
)
def test_cancel_rejected(
        app: FastAPI, path: Path, account, order_id: int, status_code: int) -> None:
    """Test that blocked, late and invalid cancellations leave the file unchanged."""
    before = path.read_bytes()

    response = client_as(app, account).post(CANCEL_URL.format(order_id))

    assert response.status_code == status_code
    assert path.read_bytes() == before


def test_cancel_failed_save_returns_500(app: FastAPI, path: Path, monkeypatch) -> None:
    """Test that a storage failure returns 500 and the order stays placed."""
    before = path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_replace)

    response = client_as(app, CUSTOMER).post(CANCEL_URL.format(1))

    assert response.status_code == 500
    assert path.read_bytes() == before