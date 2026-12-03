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

ADMIN = {"id": 10, "role": "admin", "active": True, "managed_restaurant_ids": []}
STAFF = {"id": 11, "role": "restaurant_user", "active": True, "managed_restaurant_ids": [1]}
CUSTOMER = {"id": 1, "role": "customer", "active": True, "managed_restaurant_ids": []}

LIST_URL = "/management/orders"
STATUS_URL = "/orders/{}/status"


def make_order(order_id: int, restaurant_id: int) -> dict:
    """Return a valid placed order for tests."""
    return {
        "id": order_id,
        "customer_id": 1,
        "customer_name": "Test Customer",
        "restaurant_id": restaurant_id,
        "restaurant_name": f"Restaurant {restaurant_id}",
        "source_cart_id": order_id,
        "status": "placed",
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
    """Create a shopping file with orders 1 and 3 at restaurant 1 and order 2 at restaurant 2."""
    path = tmp_path / "shopping.json"
    orders = [make_order(1, 1), make_order(2, 2), make_order(3, 1)]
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


def client_as(app: FastAPI, account: dict) -> TestClient:
    """Return a client signed in as the given account."""
    app.dependency_overrides[get_current_account] = lambda: account
    return TestClient(app)


# mgmt order

@pytest.mark.parametrize(
    "account, expected",
    [
        (ADMIN, [1, 2, 3]),
        (STAFF, [1, 3]),
        ({**STAFF, "managed_restaurant_ids": []}, []),
    ],
)
def test_list_managed_orders(app: FastAPI, account: dict, expected: list[int]) -> None:
    """Test that admins see all orders and staff see only their restaurants' orders."""
    response = client_as(app, account).get(LIST_URL)

    assert response.status_code == 200
    assert [order["id"] for order in response.json()] == expected
    for order in response.json():
        assert {"id", "restaurant_id", "status"} <= set(order)


# change of status

def test_staff_moves_order_to_preparing_then_ready(app: FastAPI, path: Path) -> None:
    """Test that assigned staff move an order one step at a time and it is saved."""
    client = client_as(app, STAFF)
    before = json.loads(path.read_text(encoding="utf-8"))["orders"][0]

    first = client.patch(STATUS_URL.format(1), json={"status": "preparing"})
    second = client.patch(STATUS_URL.format(1), json={"status": "ready"})

    assert (first.status_code, first.json()["status"]) == (200, "preparing")
    assert (second.status_code, second.json()["status"]) == (200, "ready")
    saved = json.loads(path.read_text(encoding="utf-8"))["orders"][0]
    assert saved == {**before, "status": "ready"}  # snapshot unchanged


def test_admin_can_update_any_restaurant(app: FastAPI) -> None:
    """Test that an admin can update an order at any restaurant."""
    response = client_as(app, ADMIN).patch(STATUS_URL.format(2), json={"status": "preparing"})

    assert response.status_code == 200


@pytest.mark.parametrize(
    "steps, status",
    [
        ([], "ready"),                        # skipped step
        (["preparing"], "preparing"),         # repeated step
        (["preparing", "ready"], "preparing"),  # backward step
    ],
)
def test_invalid_step_returns_409(
        app: FastAPI, path: Path, steps: list[str], status: str) -> None:
    """Test that skipped, repeated and backward steps return 409 and leave the order unchanged."""
    client = client_as(app, STAFF)
    for step in steps:
        client.patch(STATUS_URL.format(1), json={"status": step})
    before = path.read_bytes()

    response = client.patch(STATUS_URL.format(1), json={"status": status})

    assert response.status_code == 409
    assert path.read_bytes() == before

@pytest.mark.parametrize("current", ["out_for_delivery", "delivered", "cancelled"])
@pytest.mark.parametrize("status", ["preparing", "ready"])
def test_dispatched_or_final_order_returns_409(
        app: FastAPI, path: Path, current: str, status: str) -> None:
    """Test that dispatched, delivered and cancelled orders can't be moved back by staff."""
    shopping = json.loads(path.read_text(encoding="utf-8"))
    shopping["orders"][0]["status"] = current
    path.write_text(json.dumps(shopping), encoding="utf-8")
    before = path.read_bytes()

    response = client_as(app, STAFF).patch(STATUS_URL.format(1), json={"status": status})

    assert response.status_code == 409
    assert path.read_bytes() == before
    
@pytest.mark.parametrize("order_id", [2, 999])
def test_inaccessible_or_missing_order_returns_404(app: FastAPI, path: Path, order_id: int) -> None:
    """Test that another restaurant's order looks the same as a missing order."""
    before = path.read_bytes()

    response = client_as(app, STAFF).patch(STATUS_URL.format(order_id), json={"status": "preparing"})

    assert response.status_code == 404
    assert response.json()["detail"] == "Order not found"
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "order_id, body",
    [
        (1, {"status": "delivered"}),
        (1, {"status": "cancelled"}),
        (1, {"status": "out_for_delivery"}),
        (1, {}),
        (1, {"status": "preparing", "extra": True}),
        (0, {"status": "preparing"}),
    ],
)
def test_invalid_request_returns_422(
        app: FastAPI, path: Path, order_id: int, body: dict) -> None:
    """Test that only preparing or ready can be requested, for a valid order ID."""
    before = path.read_bytes()

    response = client_as(app, STAFF).patch(STATUS_URL.format(order_id), json=body)

    assert response.status_code == 422
    assert path.read_bytes() == before


# authentication of roles and storage

REQUESTS = [("get", LIST_URL, None), ("patch", STATUS_URL.format(1), {"status": "preparing"})]


@pytest.mark.parametrize("method, url, body", REQUESTS)
def test_requires_authentication(app: FastAPI, method: str, url: str, body) -> None:
    """Test that requests without a token return 401."""
    response = TestClient(app).request(method, url, json=body)

    assert response.status_code == 401


@pytest.mark.parametrize("method, url, body", REQUESTS)
def test_customers_are_blocked(app: FastAPI, path: Path, method: str, url: str, body) -> None:
    """Test that customer accounts get 403 and nothing changes."""
    before = path.read_bytes()

    response = client_as(app, CUSTOMER).request(method, url, json=body)

    assert response.status_code == 403
    assert path.read_bytes() == before


@pytest.mark.parametrize("method, url, body", REQUESTS)
def test_inactive_accounts_are_blocked(app: FastAPI, method: str, url: str, body) -> None:
    """Test that inactive accounts get 403."""
    def inactive_account() -> dict:
        raise HTTPException(status_code=403, detail="Account is inactive")  # As get_current_account does

    app.dependency_overrides[get_current_account] = inactive_account

    response = TestClient(app).request(method, url, json=body)

    assert response.status_code == 403


@pytest.mark.parametrize("method, url, body", REQUESTS)
def test_storage_error_returns_500(app: FastAPI, tmp_path: Path, method: str, url: str, body) -> None:
    """Test that a broken shopping file returns 500 instead of crashing."""
    broken = tmp_path / "broken.json"
    broken.write_text("[]", encoding="utf-8")
    app.dependency_overrides[get_order_service] = lambda: OrderService(OrderRepo(broken))

    response = client_as(app, ADMIN).request(method, url, json=body)

    assert response.status_code == 500


def test_failed_save_returns_500_and_keeps_order(
        app: FastAPI, path: Path, monkeypatch) -> None:
    """Test that a storage failure while saving returns 500 and the order stays placed."""
    before = path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_replace)

    response = client_as(app, STAFF).patch(STATUS_URL.format(1), json={"status": "preparing"})

    assert response.status_code == 500
    assert response.json()["detail"] == "Order status could not be saved"
    assert path.read_bytes() == before