"""End-to-end integration tests for delivery management."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app.api import dependencies
from app.api.routes import carts, menu
from app.repositories import json_store
from app.services import token_service
from main import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Use isolated data and sessions for each test."""
    (tmp_path / "accounts.json").write_text("[]", encoding="utf-8")
    (tmp_path / "shopping.json").write_text(
        '{"carts": [], "orders": [], "deliveries": []}',
        encoding="utf-8"
    )
    (tmp_path / "restaurants.json").write_text(json.dumps([
        {
            "id": 1,
            "name": "Baratie",
            "cuisine": "Seafood",
            "address": "East Blue",
            "active": True
        },
        {
            "id": 2,
            "name": "Second Restaurant",
            "cuisine": "Italian",
            "address": "West Blue",
            "active": True
        }
    ]), encoding="utf-8")
    (tmp_path / "menu_items.json").write_text(json.dumps([
        {
            "id": 1,
            "restaurant_id": 1,
            "name": "Burger",
            "price": 1250,
            "available": True,
            "active": True
        }
    ]), encoding="utf-8")
    (tmp_path / "drivers.json").write_text(json.dumps([
        {"id": 1, "name": "Sanji", "active": True},
        {"id": 2, "name": "Zoro", "active": False}
    ]), encoding="utf-8")

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(dependencies.repository, "file_path", tmp_path / "accounts.json")
    monkeypatch.setattr(carts.repository, "file_path", tmp_path / "shopping.json")
    monkeypatch.setattr(carts.menu_repository, "file_path", tmp_path / "menu_items.json")
    monkeypatch.setattr(carts.restaurant_repository, "file_path", tmp_path / "restaurants.json")
    monkeypatch.setattr(menu.menu_repository, "file_path", tmp_path / "menu_items.json")
    monkeypatch.setattr(menu.restaurant_repository, "file_path", tmp_path / "restaurants.json")
    monkeypatch.setattr(token_service, "sessions", {})

    with TestClient(app) as test_client:
        yield test_client


def customer_headers(
        client: TestClient, email: str = "customer@example.com"
) -> dict[str, str]:
    """Register and log in a customer with a delivery address."""
    response = client.post("/customers", json={
        "name": "Test Customer",
        "email": email,
        "password": "test-password-123"
    })
    assert response.status_code == 201

    response = client.post("/auth/login", json={
        "email": email,
        "password": "test-password-123"
    })
    assert response.status_code == 200

    headers = {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }

    response = client.patch(
        "/customers/me/address",
        headers=headers,
        json={"delivery_address": "123 Test Street"}
    )
    assert response.status_code == 200

    return headers


def place_order(client: TestClient, headers: dict[str, str]) -> dict:
    """Create a cart and check out through the API."""
    response = client.post("/customers/me/cart", headers=headers)
    assert response.status_code == 201
    cart_id = response.json()["id"]

    response = client.post(
        "/customers/me/cart/items",
        headers=headers,
        json={"menu_item_id": 1, "quantity": 2}
    )
    assert response.status_code == 200

    response = client.get("/customers/me/cart", headers=headers)
    assert response.status_code == 200
    total = response.json()["total"]
    assert total == 2500

    response = client.post(
        f"/carts/{cart_id}/checkout",
        headers=headers,
        json={"expected_total": total}
    )
    assert response.status_code == 201

    return response.json()


def staff_headers(
        role: str, restaurant_ids: list[int], email: str
) -> dict[str, str]:
    """Create a staff account and return its authentication headers."""
    account = dependencies.repository.create_staff(
        "Test Staff",
        email,
        "unused-hash",
        role,
        restaurant_ids
    )

    token = token_service.create_access_token(account["id"])
    return {"Authorization": f"Bearer {token}"}


def prepare_order(
        client: TestClient, headers: dict[str, str], order_id: int
) -> None:
    """Move a placed order to preparing and then ready."""
    for status in ("preparing", "ready"):
        response = client.patch(
            f"/orders/{order_id}/status",
            headers=headers,
            json={"status": status}
        )
        assert response.status_code == 200
        assert response.json()["status"] == status


def assert_states(
        client: TestClient,
        headers: dict[str, str],
        order_id: int,
        order_status: str,
        delivery_status: str | None
) -> None:
    """Check the current order and delivery states through the API."""
    response = client.get(
        f"/orders/{order_id}", headers=headers
    )
    assert response.status_code == 200
    assert response.json()["status"] == order_status

    response = client.get(
        f"/orders/{order_id}/delivery", headers=headers
    )

    if delivery_status is None:
        assert response.status_code == 404
        assert response.json()["detail"] == "Delivery not found"
    else:
        assert response.status_code == 200
        assert response.json()["order_id"] == order_id
        assert response.json()["status"] == delivery_status


def test_checkout_to_delivered_workflow(
        client: TestClient, tmp_path: Path
) -> None:
    """Test the complete order and delivery workflow."""
    customer = customer_headers(client)
    staff = staff_headers(
        "restaurant_user", [1], "staff@example.com"
    )
    admin = staff_headers(
        "admin", [], "admin@example.com"
    )

    # Checkout
    order = place_order(client, customer)
    order_id = order["id"]
    order_url = f"/orders/{order_id}"
    delivery_url = f"{order_url}/delivery"

    assert order["status"] == "placed"
    assert_states(client, customer, order_id, "placed", None)

    # Prepare the order
    for status in ("preparing", "ready"):
        response = client.patch(
            f"{order_url}/status",
            headers=staff,
            json={"status": status}
        )
        assert response.status_code == 200
        assert response.json()["status"] == status
        assert_states(client, customer, order_id, status, None)

    # Create a delivery
    response = client.post(delivery_url, headers=admin)
    assert response.status_code == 201

    delivery = response.json()
    delivery_id = delivery["id"]

    assert delivery == {
        "id": delivery_id,
        "order_id": order_id,
        "driver_id": None,
        "status": "pending"
    }
    assert_states(client, customer, order_id, "ready", "pending")

    # List drivers
    response = client.get("/drivers", headers=admin)
    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "name": "Sanji", "active": True},
        {"id": 2, "name": "Zoro", "active": False}
    ]

    # Assign an active driver
    response = client.patch(
        f"/deliveries/{delivery_id}/driver",
        headers=admin,
        json={"driver_id": 1}
    )
    assert response.status_code == 200
    assert response.json() == {
        **delivery, "driver_id": 1, "status": "assigned"
    }
    assert_states(client, customer, order_id, "ready", "assigned")

    # Dispatch and complete the delivery
    for status in ("out_for_delivery", "delivered"):
        response = client.patch(
            f"/deliveries/{delivery_id}/status",
            headers=admin,
            json={"status": status}
        )
        assert response.status_code == 200
        assert response.json() == {
            **delivery, "driver_id": 1, "status": status
        }
        assert_states(client, customer, order_id, status, status)

    # Historical order information remains unchanged
    completed_order = {**order, "status": "delivered"}

    response = client.get(order_url, headers=customer)
    assert response.status_code == 200
    assert response.json() == completed_order

    response = client.get("/orders", headers=customer)
    assert response.status_code == 200
    assert response.json() == [completed_order]

    # Authorized accounts can retrieve the completed delivery
    completed_delivery = {
        **delivery, "driver_id": 1, "status": "delivered"
    }

    for headers in (customer, staff, admin):
        response = client.get(delivery_url, headers=headers)
        assert response.status_code == 200
        assert response.json() == completed_delivery

    # Completed order appears in the management queue
    for headers in (staff, admin):
        response = client.get("/management/orders", headers=headers)
        assert response.status_code == 200
        assert response.json() == [completed_order]

    # Completed order appears in reports
    response = client.get("/reports/revenue", headers=admin)
    assert response.status_code == 200
    assert response.json() == [{
        "restaurant_id": 1,
        "restaurant_name": "Baratie",
        "revenue": 2500
    }]

    response = client.get("/reports/top-items", headers=admin)
    assert response.status_code == 200
    assert response.json() == [{
        "menu_item_id": 1,
        "name": "Burger",
        "quantity": 2
    }]

    response = client.get("/reports/order-counts", headers=admin)
    assert response.status_code == 200
    assert response.json() == {
        "placed": 0,
        "preparing": 0,
        "ready": 0,
        "out_for_delivery": 0,
        "delivered": 1,
        "cancelled": 0
    }

    # Verify persisted records
    saved = json.loads(
        (tmp_path / "shopping.json").read_text(encoding="utf-8")
    )
    assert saved["orders"] == [completed_order]
    assert saved["deliveries"] == [completed_delivery]
    assert saved["carts"][0]["status"] == "closed"


def test_invalid_steps_do_not_change_data(
        client: TestClient, tmp_path: Path
) -> None:
    """Reject invalid transitions without changing saved data."""
    customer = customer_headers(client)
    staff = staff_headers(
        "restaurant_user", [1], "staff@example.com"
    )
    admin = staff_headers(
        "admin", [], "admin@example.com"
    )

    order = place_order(client, customer)
    order_id = order["id"]
    order_url = f"/orders/{order_id}"
    delivery_url = f"{order_url}/delivery"
    shopping_path = tmp_path / "shopping.json"

    # Cannot create a delivery for a placed order
    before = shopping_path.read_bytes()

    response = client.post(delivery_url, headers=admin)
    assert response.status_code == 409
    assert shopping_path.read_bytes() == before

    # Cannot skip order preparation
    response = client.patch(
        f"{order_url}/status",
        headers=staff,
        json={"status": "ready"}
    )
    assert response.status_code == 409
    assert shopping_path.read_bytes() == before

    prepare_order(client, staff, order_id)

    response = client.post(delivery_url, headers=admin)
    assert response.status_code == 201
    delivery_id = response.json()["id"]
    status_url = f"/deliveries/{delivery_id}/status"
    driver_url = f"/deliveries/{delivery_id}/driver"

    before = shopping_path.read_bytes()

    # Cannot create a duplicate delivery
    response = client.post(delivery_url, headers=admin)
    assert response.status_code == 409
    assert shopping_path.read_bytes() == before

    # Cannot dispatch a pending delivery
    response = client.patch(
        status_url,
        headers=admin,
        json={"status": "out_for_delivery"}
    )
    assert response.status_code == 409
    assert shopping_path.read_bytes() == before

    # Cannot assign an inactive driver
    response = client.patch(
        driver_url,
        headers=admin,
        json={"driver_id": 2}
    )
    assert response.status_code == 409
    assert shopping_path.read_bytes() == before

    assert_states(client, customer, order_id, "ready", "pending")

    # Assign an active driver
    response = client.patch(
        driver_url,
        headers=admin,
        json={"driver_id": 1}
    )
    assert response.status_code == 200

    before = shopping_path.read_bytes()

    # Cannot complete a delivery before dispatch
    response = client.patch(
        status_url,
        headers=admin,
        json={"status": "delivered"}
    )
    assert response.status_code == 409
    assert shopping_path.read_bytes() == before

    assert_states(client, customer, order_id, "ready", "assigned")

    # Dispatch the delivery
    response = client.patch(
        status_url,
        headers=admin,
        json={"status": "out_for_delivery"}
    )
    assert response.status_code == 200

    before = shopping_path.read_bytes()

    # Cannot move the order backwards
    response = client.patch(
        f"{order_url}/status",
        headers=staff,
        json={"status": "ready"}
    )
    assert response.status_code == 409
    assert shopping_path.read_bytes() == before

    # Cannot cancel an order after dispatch
    response = client.post(
        f"{order_url}/cancel",
        headers=customer
    )
    assert response.status_code == 409
    assert shopping_path.read_bytes() == before

    assert_states(
        client, customer, order_id,
        "out_for_delivery", "out_for_delivery"
    )

    # Complete the delivery
    response = client.patch(
        status_url,
        headers=admin,
        json={"status": "delivered"}
    )
    assert response.status_code == 200

    before = shopping_path.read_bytes()

    # Cannot complete the same delivery twice
    response = client.patch(
        status_url,
        headers=admin,
        json={"status": "delivered"}
    )
    assert response.status_code == 409
    assert shopping_path.read_bytes() == before

    assert_states(client, customer, order_id, "delivered", "delivered")


def test_concurrent_delivery_creation(
        client: TestClient, tmp_path: Path
) -> None:
    """Concurrent requests create only one delivery for an order."""
    customer = customer_headers(client)
    staff = staff_headers(
        "restaurant_user", [1], "staff@example.com"
    )
    admin = staff_headers(
        "admin", [], "admin@example.com"
    )

    order = place_order(client, customer)
    order_id = order["id"]
    prepare_order(client, staff, order_id)

    delivery_url = f"/orders/{order_id}/delivery"
    barrier = Barrier(2)

    def create_delivery():
        with TestClient(app) as thread_client:
            barrier.wait(timeout=10)
            return thread_client.post(delivery_url, headers=admin)

    # Send two concurrent delivery creation requests
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(create_delivery)
            for _ in range(2)
        ]
        responses = [future.result() for future in futures]

    assert sorted(
        response.status_code for response in responses
    ) == [201, 409]

    successful = next(
        response for response in responses
        if response.status_code == 201
    )
    rejected = next(
        response for response in responses
        if response.status_code == 409
    )

    assert rejected.json()["detail"] == (
        "Delivery already exists for this order"
    )

    delivery = successful.json()
    assert delivery["order_id"] == order_id
    assert delivery["status"] == "pending"
    assert delivery["driver_id"] is None

    # Only one delivery is persisted
    saved = json.loads(
        (tmp_path / "shopping.json").read_text(encoding="utf-8")
    )
    assert saved["deliveries"] == [delivery]
    assert saved["orders"] == [{**order, "status": "ready"}]

    # Both records remain consistent and accessible
    assert_states(client, customer, order_id, "ready", "pending")

    response = client.get(delivery_url, headers=customer)
    assert response.status_code == 200
    assert response.json() == delivery


def test_failed_completion_save_keeps_records_consistent(
        client: TestClient,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed completion save preserves both records and allows a retry."""
    customer = customer_headers(client)
    staff = staff_headers(
        "restaurant_user", [1], "staff@example.com"
    )
    admin = staff_headers(
        "admin", [], "admin@example.com"
    )

    order = place_order(client, customer)
    order_id = order["id"]
    prepare_order(client, staff, order_id)

    # Create and assign a delivery
    response = client.post(
        f"/orders/{order_id}/delivery", headers=admin
    )
    assert response.status_code == 201
    delivery_id = response.json()["id"]

    response = client.patch(
        f"/deliveries/{delivery_id}/driver",
        headers=admin,
        json={"driver_id": 1}
    )
    assert response.status_code == 200

    # Dispatch the delivery
    status_url = f"/deliveries/{delivery_id}/status"

    response = client.patch(
        status_url,
        headers=admin,
        json={"status": "out_for_delivery"}
    )
    assert response.status_code == 200

    dispatched_delivery = response.json()

    assert_states(
        client, customer, order_id,
        "out_for_delivery", "out_for_delivery"
    )

    shopping_path = tmp_path / "shopping.json"
    before = shopping_path.read_bytes()

    # Simulate a failed atomic save
    def fail_replace(source, destination) -> None:
        raise OSError("Simulated save failure")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", fail_replace)

        response = client.patch(
            status_url,
            headers=admin,
            json={"status": "delivered"}
        )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Delivery status could not be saved"
    )

    # Both persisted records remain unchanged
    assert shopping_path.read_bytes() == before
    assert not list(tmp_path.glob(".shopping.json.*.tmp"))

    assert_states(
        client, customer, order_id,
        "out_for_delivery", "out_for_delivery"
    )

    # Retry after persistence is restored
    response = client.patch(
        status_url,
        headers=admin,
        json={"status": "delivered"}
    )
    assert response.status_code == 200

    completed_delivery = {
        **dispatched_delivery, "status": "delivered"
    }
    assert response.json() == completed_delivery

    assert_states(client, customer, order_id, "delivered", "delivered")

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))
    assert saved["orders"] == [{**order, "status": "delivered"}]
    assert saved["deliveries"] == [completed_delivery]
    assert saved["carts"] == json.loads(before)["carts"]


def test_delivery_permissions_with_real_accounts(
        client: TestClient, tmp_path: Path
) -> None:
    """Test delivery permissions using real accounts and tokens."""
    customer = customer_headers(client)
    other_customer = customer_headers(
        client, "other@example.com"
    )
    staff = staff_headers(
        "restaurant_user", [1], "staff@example.com"
    )
    other_staff = staff_headers(
        "restaurant_user", [2], "other-staff@example.com"
    )
    admin = staff_headers(
        "admin", [], "admin@example.com"
    )

    order = place_order(client, customer)
    order_id = order["id"]
    prepare_order(client, staff, order_id)

    delivery_url = f"/orders/{order_id}/delivery"
    shopping_path = tmp_path / "shopping.json"
    before = shopping_path.read_bytes()

    # Only administrators can create deliveries
    for headers in (customer, other_customer, staff, other_staff):
        response = client.post(delivery_url, headers=headers)
        assert response.status_code == 403
        assert shopping_path.read_bytes() == before

    response = client.post(delivery_url)
    assert response.status_code == 401
    assert shopping_path.read_bytes() == before

    # Administrator creates the delivery
    response = client.post(delivery_url, headers=admin)
    assert response.status_code == 201

    delivery = response.json()
    delivery_id = delivery["id"]
    driver_url = f"/deliveries/{delivery_id}/driver"
    status_url = f"/deliveries/{delivery_id}/status"

    before = shopping_path.read_bytes()

    # Authorized accounts can retrieve the delivery
    for headers in (customer, staff, admin):
        response = client.get(delivery_url, headers=headers)
        assert response.status_code == 200
        assert response.json() == delivery

    # Unrelated customers and staff cannot retrieve it
    for headers in (other_customer, other_staff):
        response = client.get(delivery_url, headers=headers)
        assert response.status_code == 404
        assert response.json()["detail"] == "Order not found"

    response = client.get(delivery_url)
    assert response.status_code == 401

    # Non-admin accounts cannot manage deliveries or view reports
    for headers in (customer, other_customer, staff, other_staff):
        assert client.get(
            "/drivers", headers=headers
        ).status_code == 403

        assert client.patch(
            driver_url,
            headers=headers,
            json={"driver_id": 1}
        ).status_code == 403

        for status in ("out_for_delivery", "delivered"):
            assert client.patch(
                status_url,
                headers=headers,
                json={"status": status}
            ).status_code == 403

        for url in (
            "/reports/revenue",
            "/reports/top-items",
            "/reports/order-counts"
        ):
            assert client.get(url, headers=headers).status_code == 403

        assert shopping_path.read_bytes() == before

    # Unauthenticated management requests are rejected
    assert client.get("/drivers").status_code == 401

    assert client.patch(
        driver_url, json={"driver_id": 1}
    ).status_code == 401

    assert client.patch(
        status_url, json={"status": "out_for_delivery"}
    ).status_code == 401

    assert shopping_path.read_bytes() == before

    # A deactivated administrator cannot use an existing token
    account = dependencies.repository.get_by_email(
        "admin@example.com"
    )
    assert account is not None
    dependencies.account_service.deactivate(account["id"])

    assert client.get(
        delivery_url, headers=admin
    ).status_code == 403

    assert client.get(
        "/drivers", headers=admin
    ).status_code == 403

    assert client.patch(
        driver_url,
        headers=admin,
        json={"driver_id": 1}
    ).status_code == 403

    assert client.patch(
        status_url,
        headers=admin,
        json={"status": "out_for_delivery"}
    ).status_code == 403

    # Rejected requests leave the order and delivery unchanged
    assert shopping_path.read_bytes() == before
    assert_states(client, customer, order_id, "ready", "pending")
