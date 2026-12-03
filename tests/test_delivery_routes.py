import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api import dependencies
from app.services import token_service
from app.api.dependencies import get_current_account
from app.api.routes.deliveries import get_delivery_service, router
from app.repositories.delivery_repo import DeliveryRepo
from app.repositories.driver_repo import DriverRepo
from app.repositories import json_store
from app.services.delivery_service import DeliveryService


ADMIN = {"id": 1, "name": "Admin", "role": "admin", "active": True}


@pytest.fixture
def shopping_path(tmp_path: Path) -> Path:
    """Create a temporary shopping file."""
    path = tmp_path / "shopping.json"
    shopping = {
        "carts": [],
        "orders": [
            {
                "id": 1,
                "status": "ready",
                "customer_id": 10,
                "restaurant_id": 20,
            },
            {
                "id": 2,
                "status": "placed",
                "customer_id": 11,
                "restaurant_id": 21,
            },
        ],
        "deliveries": [],
    }
    path.write_text(json.dumps(shopping), encoding="utf-8")
    return path


@pytest.fixture
def driver_path(tmp_path: Path) -> Path:
    """Create a temporary driver file."""
    path = tmp_path / "drivers.json"
    drivers = [
        {"id": 1, "name": "Sanji", "active": True},
        {"id": 2, "name": "Usopp", "active": True},
        {"id": 3, "name": "Zoro", "active": False},
    ]
    path.write_text(json.dumps(drivers), encoding="utf-8")
    return path


@pytest.fixture
def app(
        shopping_path: Path, driver_path: Path
) -> Iterator[FastAPI]:
    """Create an app with isolated delivery and driver data."""
    test_app = FastAPI()
    test_app.include_router(router)
    test_app.dependency_overrides[get_delivery_service] = (
        lambda: DeliveryService(
            DeliveryRepo(shopping_path),
            DriverRepo(driver_path),
        )
    )
    yield test_app
    test_app.dependency_overrides.clear()


@pytest.fixture
def signed_in(app: FastAPI) -> TestClient:
    """Return a client signed in as an administrator."""
    app.dependency_overrides[get_current_account] = lambda: ADMIN
    return TestClient(app)


def test_create_delivery(
        signed_in: TestClient, shopping_path: Path
) -> None:
    """Test that an admin can create a delivery for a ready order."""
    response = signed_in.post("/orders/1/delivery")

    assert response.status_code == 201
    assert response.json() == {
        "id": 1,
        "order_id": 1,
        "driver_id": None,
        "status": "pending",
    }

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert saved["deliveries"] == [response.json()]
    assert saved["orders"][0]["status"] == "ready"


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer invalid-token"}],
)
def test_delivery_requires_authentication(
        app: FastAPI, shopping_path: Path, headers: dict
) -> None:
    """Test that missing or invalid authentication is rejected."""
    before = shopping_path.read_bytes()

    response = TestClient(app).post(
        "/orders/1/delivery", headers=headers
    )

    assert response.status_code == 401
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("role", ["customer", "restaurant_user"])
def test_delivery_rejects_non_admin(
        app: FastAPI, shopping_path: Path, role: str
) -> None:
    """Test that only administrators can create deliveries."""
    app.dependency_overrides[get_current_account] = (
        lambda: {**ADMIN, "role": role}
    )
    before = shopping_path.read_bytes()

    response = TestClient(app).post("/orders/1/delivery")

    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator account required"
    assert shopping_path.read_bytes() == before


def test_delivery_rejects_inactive_admin(
        app: FastAPI, shopping_path: Path
) -> None:
    """Test that inactive administrators cannot create deliveries."""
    def inactive_account() -> dict:
        raise HTTPException(
            status_code=403, detail="Account is inactive"
        )

    app.dependency_overrides[get_current_account] = inactive_account
    before = shopping_path.read_bytes()

    response = TestClient(app).post("/orders/1/delivery")

    assert response.status_code == 403
    assert response.json()["detail"] == "Account is inactive"
    assert shopping_path.read_bytes() == before


def test_delivery_order_not_found(
        signed_in: TestClient, shopping_path: Path
) -> None:
    """Test that a missing order returns 404."""
    before = shopping_path.read_bytes()

    response = signed_in.post("/orders/99/delivery")

    assert response.status_code == 404
    assert response.json()["detail"] == "Order not found"
    assert shopping_path.read_bytes() == before


def test_delivery_order_not_ready(
        signed_in: TestClient, shopping_path: Path
) -> None:
    """Test that an order that is not ready returns 409."""
    before = shopping_path.read_bytes()

    response = signed_in.post("/orders/2/delivery")

    assert response.status_code == 409
    assert response.json()["detail"] == "Order is not ready"
    assert shopping_path.read_bytes() == before


def test_delivery_duplicate(
        signed_in: TestClient, shopping_path: Path
) -> None:
    """Test that creating a second delivery returns 409."""
    first = signed_in.post("/orders/1/delivery")
    assert first.status_code == 201

    before = shopping_path.read_bytes()

    response = signed_in.post("/orders/1/delivery")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Delivery already exists for this order"
    )
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("order_id", ["0", "abc"])
def test_delivery_invalid_order_id(
        signed_in: TestClient, shopping_path: Path, order_id: str
) -> None:
    """Test that invalid order IDs return 422."""
    before = shopping_path.read_bytes()

    response = signed_in.post(f"/orders/{order_id}/delivery")

    assert response.status_code == 422
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("file_exists", [True, False])
def test_delivery_storage_error(
        app: FastAPI, tmp_path: Path, file_exists: bool
) -> None:
    """Test that storage errors return 500."""
    path = tmp_path / "broken.json"

    if file_exists:
        path.write_text("[]", encoding="utf-8")

    app.dependency_overrides[get_current_account] = lambda: ADMIN
    app.dependency_overrides[get_delivery_service] = (
        lambda: DeliveryService(DeliveryRepo(path))
    )

    response = TestClient(app).post("/orders/1/delivery")

    assert response.status_code == 500
    assert response.json()["detail"] == "Delivery could not be saved"

    if file_exists:
        assert path.read_text(encoding="utf-8") == "[]"
    else:
        assert not path.exists()


def test_delivery_failed_save(
        signed_in: TestClient,
        shopping_path: Path,
        monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that a failed delivery save returns 500 and preserves data."""
    before = shopping_path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("Simulated save failure")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", fail_replace)

        response = signed_in.post("/orders/1/delivery")

    assert response.status_code == 500
    assert response.json()["detail"] == "Delivery could not be saved"
    assert shopping_path.read_bytes() == before


def test_assign_driver(
        signed_in: TestClient, shopping_path: Path
) -> None:
    """Test that an admin can assign an active driver."""
    created = signed_in.post("/orders/1/delivery")
    assert created.status_code == 201

    response = signed_in.patch(
        "/deliveries/1/driver", json={"driver_id": 1}
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": 1,
        "order_id": 1,
        "driver_id": 1,
        "status": "assigned",
    }

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert saved["deliveries"] == [response.json()]
    assert saved["orders"][0]["status"] == "ready"


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer invalid-token"}],
)
def test_assignment_requires_authentication(
        app: FastAPI, shopping_path: Path, headers: dict
) -> None:
    """Test that missing or invalid authentication is rejected."""
    DeliveryRepo(shopping_path).create(1)
    before = shopping_path.read_bytes()

    response = TestClient(app).patch(
        "/deliveries/1/driver",
        json={"driver_id": 1},
        headers=headers,
    )

    assert response.status_code == 401
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("role", ["customer", "restaurant_user"])
def test_assignment_rejects_non_admin(
        app: FastAPI, shopping_path: Path, role: str
) -> None:
    """Test that only administrators can assign drivers."""
    app.dependency_overrides[get_current_account] = (
        lambda: {**ADMIN, "role": role}
    )

    DeliveryRepo(shopping_path).create(1)
    before = shopping_path.read_bytes()

    response = TestClient(app).patch(
        "/deliveries/1/driver", json={"driver_id": 1}
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator account required"
    assert shopping_path.read_bytes() == before


def test_assignment_rejects_inactive_admin(
        app: FastAPI, shopping_path: Path
) -> None:
    """Test that inactive administrators cannot assign drivers."""
    def inactive_account() -> dict:
        raise HTTPException(
            status_code=403, detail="Account is inactive"
        )

    app.dependency_overrides[get_current_account] = inactive_account

    DeliveryRepo(shopping_path).create(1)
    before = shopping_path.read_bytes()

    response = TestClient(app).patch(
        "/deliveries/1/driver", json={"driver_id": 1}
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Account is inactive"
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "delivery_id, driver_id, detail",
    [
        (99, 1, "Delivery not found"),
        (1, 99, "Driver not found"),
    ],
)
def test_assignment_not_found(
        signed_in: TestClient,
        shopping_path: Path,
        delivery_id: int,
        driver_id: int,
        detail: str
) -> None:
    """Test that missing deliveries and drivers return 404."""
    DeliveryRepo(shopping_path).create(1)
    before = shopping_path.read_bytes()

    response = signed_in.patch(
        f"/deliveries/{delivery_id}/driver",
        json={"driver_id": driver_id},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == detail
    assert shopping_path.read_bytes() == before


def test_assignment_rejects_inactive_driver(
        signed_in: TestClient, shopping_path: Path
) -> None:
    """Test that inactive drivers cannot be assigned."""
    DeliveryRepo(shopping_path).create(1)
    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/driver", json={"driver_id": 3}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Driver is inactive"
    assert shopping_path.read_bytes() == before


def test_assignment_rejects_non_pending_delivery(
        signed_in: TestClient, shopping_path: Path
) -> None:
    """Test that an assigned delivery cannot be reassigned."""
    DeliveryRepo(shopping_path).create(1)

    first = signed_in.patch(
        "/deliveries/1/driver", json={"driver_id": 1}
    )
    assert first.status_code == 200

    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/driver", json={"driver_id": 2}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Delivery is not pending"
    assert shopping_path.read_bytes() == before


def test_assignment_rejects_order_not_ready(
        signed_in: TestClient, shopping_path: Path
) -> None:
    """Test that assignment requires a ready order."""
    DeliveryRepo(shopping_path).create(2)
    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/driver", json={"driver_id": 1}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Order is not ready"
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"driver_id": "1"},
        {"driver_id": True},
        {"driver_id": 0},
        {"driver_id": 1, "status": "assigned"},
    ],
)
def test_assignment_invalid_body(
        signed_in: TestClient, shopping_path: Path, data: dict
) -> None:
    """Test that invalid request bodies return 422."""
    DeliveryRepo(shopping_path).create(1)
    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/driver", json=data
    )

    assert response.status_code == 422
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("delivery_id", ["0", "abc"])
def test_assignment_invalid_delivery_id(
        signed_in: TestClient,
        shopping_path: Path,
        delivery_id: str
) -> None:
    """Test that invalid delivery IDs return 422."""
    before = shopping_path.read_bytes()

    response = signed_in.patch(
        f"/deliveries/{delivery_id}/driver",
        json={"driver_id": 1},
    )

    assert response.status_code == 422
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "filename, malformed",
    [
        ("shopping.json", False),
        ("shopping.json", True),
        ("drivers.json", False),
    ],
)
def test_assignment_storage_error(
        signed_in: TestClient,
        shopping_path: Path,
        driver_path: Path,
        filename: str,
        malformed: bool
) -> None:
    """Test that storage read errors return 500."""
    DeliveryRepo(shopping_path).create(1)

    path = shopping_path if filename == "shopping.json" else driver_path

    if malformed:
        path.write_text("[]", encoding="utf-8")
    else:
        path.unlink()

    before = shopping_path.read_bytes() if shopping_path.exists() else None

    response = signed_in.patch(
        "/deliveries/1/driver", json={"driver_id": 1}
    )

    assert response.status_code == 500
    assert response.json()["detail"] == "Driver assignment could not be saved"

    if before is None:
        assert not shopping_path.exists()
    else:
        assert shopping_path.read_bytes() == before


def test_assignment_failed_save(
        signed_in: TestClient,
        shopping_path: Path,
        monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that a failed assignment save preserves data."""
    DeliveryRepo(shopping_path).create(1)
    before = shopping_path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("Simulated save failure")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", fail_replace)

        response = signed_in.patch(
            "/deliveries/1/driver", json={"driver_id": 1}
        )

    assert response.status_code == 500
    assert response.json()["detail"] == "Driver assignment could not be saved"
    assert shopping_path.read_bytes() == before


def test_assignment_invalid_saved_driver(
        signed_in: TestClient,
        shopping_path: Path,
        driver_path: Path
) -> None:
    """Test that a malformed saved driver returns 500."""
    DeliveryRepo(shopping_path).create(1)

    drivers = json.loads(driver_path.read_text(encoding="utf-8"))
    drivers[0]["id"] = True
    driver_path.write_text(json.dumps(drivers), encoding="utf-8")

    before = shopping_path.read_bytes()
    drivers_before = driver_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/driver", json={"driver_id": 1}
    )

    assert response.status_code == 500
    assert response.json()["detail"] == "Driver assignment could not be saved"
    assert shopping_path.read_bytes() == before
    assert driver_path.read_bytes() == drivers_before


@pytest.mark.parametrize(
    "account",
    [
        ADMIN,
        {"id": 10, "role": "customer", "active": True},
        {
            "id": 2,
            "role": "restaurant_user",
            "active": True,
            "managed_restaurant_ids": [20],
        },
    ],
)
def test_get_delivery_authorized(
        app: FastAPI, shopping_path: Path, account: dict
) -> None:
    """Test that authorized accounts can retrieve delivery information."""
    delivery = DeliveryRepo(shopping_path).create(1)
    app.dependency_overrides[get_current_account] = lambda: account
    before = shopping_path.read_bytes()

    response = TestClient(app).get("/orders/1/delivery")

    assert response.status_code == 200
    assert response.json() == delivery
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer invalid-token"}],
)
def test_get_delivery_requires_authentication(
        app: FastAPI, shopping_path: Path, headers: dict
) -> None:
    """Test that missing or invalid authentication is rejected."""
    DeliveryRepo(shopping_path).create(1)
    before = shopping_path.read_bytes()

    response = TestClient(app).get(
        "/orders/1/delivery", headers=headers
    )

    assert response.status_code == 401
    assert shopping_path.read_bytes() == before


def test_get_delivery_rejects_inactive_account(
        app: FastAPI,
        shopping_path: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that an old token cannot retrieve a delivery after deactivation."""
    accounts_path = tmp_path / "accounts.json"
    accounts_path.write_text("[]", encoding="utf-8")

    monkeypatch.setattr(dependencies.repository, "file_path", accounts_path)
    monkeypatch.setattr(token_service, "sessions", {})

    account = dependencies.account_service.register_customer(
        "Test Customer", "customer@example.com", "test-password-123"
    )

    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["orders"][0]["customer_id"] = account["id"]
    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    delivery = DeliveryRepo(shopping_path).create(1)

    token = token_service.create_access_token(account["id"])
    headers = {"Authorization": f"Bearer {token}"}

    client = TestClient(app)
    before = shopping_path.read_bytes()

    response = client.get("/orders/1/delivery", headers=headers)

    assert response.status_code == 200
    assert response.json() == delivery
    assert shopping_path.read_bytes() == before

    dependencies.account_service.deactivate(account["id"])

    response = client.get("/orders/1/delivery", headers=headers)

    assert response.status_code == 403
    assert response.json()["detail"] == "Account is inactive"
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "account",
    [
        {"id": 11, "role": "customer", "active": True},
        {
            "id": 2,
            "role": "restaurant_user",
            "active": True,
            "managed_restaurant_ids": [21],
        },
    ],
)
def test_get_delivery_unauthorized(
        app: FastAPI, shopping_path: Path, account: dict
) -> None:
    """Test that inaccessible orders are treated as missing."""
    DeliveryRepo(shopping_path).create(1)
    app.dependency_overrides[get_current_account] = lambda: account
    before = shopping_path.read_bytes()

    client = TestClient(app)
    response = client.get("/orders/1/delivery")
    missing = client.get("/orders/99/delivery")

    assert response.status_code == 404
    assert missing.status_code == 404
    assert response.json() == missing.json()
    assert response.json()["detail"] == "Order not found"
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "order_id, detail",
    [
        (99, "Order not found"),
        (1, "Delivery not found"),
    ],
)
def test_get_delivery_not_found(
        signed_in: TestClient,
        shopping_path: Path,
        order_id: int,
        detail: str
) -> None:
    """Test that missing orders and deliveries return 404."""
    before = shopping_path.read_bytes()

    response = signed_in.get(f"/orders/{order_id}/delivery")

    assert response.status_code == 404
    assert response.json()["detail"] == detail
    assert shopping_path.read_bytes() == before


def test_get_completed_delivery(
        signed_in: TestClient, shopping_path: Path
) -> None:
    """Test that completed delivery information remains accessible."""
    DeliveryRepo(shopping_path).create(1)

    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["deliveries"][0].update({
        "driver_id": 1,
        "status": "delivered",
    })
    shopping["orders"][0]["status"] = "delivered"
    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    before = shopping_path.read_bytes()

    response = signed_in.get("/orders/1/delivery")

    assert response.status_code == 200
    assert response.json() == {
        "id": 1,
        "order_id": 1,
        "driver_id": 1,
        "status": "delivered",
    }
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("order_id", ["0", "abc"])
def test_get_delivery_invalid_order_id(
        signed_in: TestClient, shopping_path: Path, order_id: str
) -> None:
    """Test that invalid order IDs return 422."""
    before = shopping_path.read_bytes()

    response = signed_in.get(f"/orders/{order_id}/delivery")

    assert response.status_code == 422
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("malformed", [True, False])
def test_get_delivery_storage_error(
        signed_in: TestClient, shopping_path: Path, malformed: bool
) -> None:
    """Test that storage read errors return 500."""
    if malformed:
        shopping_path.write_text("[]", encoding="utf-8")
    else:
        shopping_path.unlink()

    response = signed_in.get("/orders/1/delivery")

    assert response.status_code == 500
    assert response.json()["detail"] == "Delivery could not be loaded"

    if malformed:
        assert shopping_path.read_text(encoding="utf-8") == "[]"
    else:
        assert not shopping_path.exists()


@pytest.mark.parametrize(
    "invalid_record",
    ["delivery_status", "order_ownership"],
)
def test_get_delivery_invalid_saved_record(
        signed_in: TestClient,
        shopping_path: Path,
        invalid_record: str
) -> None:
    """Test that malformed saved records return 500."""
    DeliveryRepo(shopping_path).create(1)

    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))

    if invalid_record == "delivery_status":
        shopping["deliveries"][0]["status"] = "invalid"
    else:
        del shopping["orders"][0]["restaurant_id"]

    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")
    before = shopping_path.read_bytes()

    response = signed_in.get("/orders/1/delivery")

    assert response.status_code == 500
    assert response.json()["detail"] == "Delivery could not be loaded"
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("invalid_id", [True, 1.0, 0])
@pytest.mark.parametrize("field", ["customer_id", "restaurant_id"])
def test_get_delivery_invalid_ownership_id(
        app: FastAPI,
        shopping_path: Path,
        invalid_id,
        field: str
) -> None:
    """Test that malformed ownership IDs are rejected."""
    DeliveryRepo(shopping_path).create(1)

    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["orders"][0][field] = invalid_id
    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    if field == "customer_id":
        account = {"id": 1, "role": "customer", "active": True}
    else:
        account = {
            "id": 2,
            "role": "restaurant_user",
            "active": True,
            "managed_restaurant_ids": [1],
        }

    app.dependency_overrides[get_current_account] = lambda: account
    before = shopping_path.read_bytes()

    response = TestClient(app).get("/orders/1/delivery")

    assert response.status_code == 500
    assert response.json()["detail"] == "Delivery could not be loaded"
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "account",
    [
        {"id": 11, "role": "customer", "active": True},
        {
            "id": 2,
            "role": "restaurant_user",
            "active": True,
            "managed_restaurant_ids": [21],
        },
    ],
)
def test_get_delivery_unauthorized_without_delivery(
        app: FastAPI,
        shopping_path: Path,
        account: dict
) -> None:
    """Test that access is checked before delivery lookup."""
    app.dependency_overrides[get_current_account] = lambda: account
    before = shopping_path.read_bytes()

    response = TestClient(app).get("/orders/1/delivery")

    assert response.status_code == 404
    assert response.json()["detail"] == "Order not found"
    assert shopping_path.read_bytes() == before


@pytest.fixture
def assigned_delivery(
        signed_in: TestClient, shopping_path: Path
) -> dict:
    """Create an assigned delivery with a complete ready order."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))

    shopping["orders"][0].update({
        "customer_name": "Test Customer",
        "restaurant_name": "Test Restaurant",
        "source_cart_id": 1,
        "created_at": "2026-12-02T12:00:00Z",
        "delivery_address": "123 Test Street",
        "items": [
            {
                "menu_item_id": 1,
                "name": "Burger",
                "unit_price": 1000,
                "quantity": 2,
                "line_total": 2000,
            }
        ],
        "subtotal": 2000,
        "total": 2000,
    })

    shopping_path.write_text(
        json.dumps(shopping), encoding="utf-8"
    )

    created = signed_in.post("/orders/1/delivery")
    assert created.status_code == 201

    assigned = signed_in.patch(
        "/deliveries/1/driver", json={"driver_id": 1}
    )
    assert assigned.status_code == 200

    return assigned.json()


@pytest.fixture
def dispatched_delivery(
        signed_in: TestClient,
        assigned_delivery: dict
) -> dict:
    """Create an out-for-delivery delivery and order."""
    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "out_for_delivery"}
    )
    assert response.status_code == 200
    return response.json()


def test_dispatch_delivery(
        signed_in: TestClient,
        shopping_path: Path,
        driver_path: Path,
        assigned_delivery: dict
) -> None:
    """Test that dispatch updates both statuses and allows retrieval."""
    drivers_before = driver_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "out_for_delivery"},
    )

    assert response.status_code == 200
    assert response.json() == {
        **assigned_delivery,
        "status": "out_for_delivery",
    }

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert saved["deliveries"] == [response.json()]
    assert saved["orders"][0]["status"] == "out_for_delivery"
    assert driver_path.read_bytes() == drivers_before

    before = shopping_path.read_bytes()

    retrieved = signed_in.get("/orders/1/delivery")

    assert retrieved.status_code == 200
    assert retrieved.json() == response.json()
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("target", ["out_for_delivery", "delivered"])
@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer invalid-token"}],
)
def test_delivery_status_requires_authentication(
        app: FastAPI,
        shopping_path: Path,
        assigned_delivery: dict,
        headers: dict,
        target: str
) -> None:
    """Test that delivery status updates require valid authentication."""
    app.dependency_overrides.pop(get_current_account)
    before = shopping_path.read_bytes()

    response = TestClient(app).patch(
        "/deliveries/1/status",
        json={"status": target},
        headers=headers,
    )

    assert response.status_code == 401
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("target", ["out_for_delivery", "delivered"])
@pytest.mark.parametrize("role", ["customer", "restaurant_user"])
def test_delivery_status_rejects_non_admin(
        app: FastAPI,
        shopping_path: Path,
        assigned_delivery: dict,
        role: str,
        target: str
) -> None:
    """Test that only administrators can update delivery statuses."""
    app.dependency_overrides[get_current_account] = (
        lambda: {**ADMIN, "role": role}
    )

    before = shopping_path.read_bytes()

    response = TestClient(app).patch(
        "/deliveries/1/status",
        json={"status": target},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator account required"
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("target", ["out_for_delivery", "delivered"])
def test_delivery_status_missing_delivery(
        signed_in: TestClient, shopping_path: Path, target: str
) -> None:
    """Test that updating a missing delivery returns 404."""
    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/99/status",
        json={"status": target},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Delivery not found"
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "status", ["pending", "out_for_delivery", "delivered"]
)
def test_dispatch_ineligible_delivery(
        signed_in: TestClient,
        shopping_path: Path,
        assigned_delivery: dict,
        status: str
) -> None:
    """Test that ineligible delivery statuses return 409."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["deliveries"][0]["status"] = status

    if status == "pending":
        shopping["deliveries"][0]["driver_id"] = None

    shopping_path.write_text(
        json.dumps(shopping), encoding="utf-8"
    )

    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "out_for_delivery"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Delivery is not assigned"
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("status", ["preparing", None])
def test_dispatch_ineligible_order(
        signed_in: TestClient,
        shopping_path: Path,
        assigned_delivery: dict,
        status: str | None
) -> None:
    """Test that dispatch requires an existing ready order."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))

    if status is None:
        shopping["orders"] = []
    else:
        shopping["orders"][0]["status"] = status

    shopping_path.write_text(
        json.dumps(shopping), encoding="utf-8"
    )

    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "out_for_delivery"},
    )

    assert response.status_code == 409
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("data", [
    {},
    {"status": "cancelled"},
    {"status": None},
    {"status": True},
    {"status": "out_for_delivery", "driver_id": 1},
    {"status": "delivered", "driver_id": 1},
])
def test_delivery_status_invalid_body(
        signed_in: TestClient,
        shopping_path: Path,
        assigned_delivery: dict,
        data: dict
) -> None:
    """Test that invalid status update requests return 422."""
    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/status", json=data
    )

    assert response.status_code == 422
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("target", ["out_for_delivery", "delivered"])
@pytest.mark.parametrize("delivery_id", ["0", "abc"])
def test_delivery_status_invalid_delivery_id(
        signed_in: TestClient,
        shopping_path: Path,
        delivery_id: str,
        target: str
) -> None:
    """Test that invalid delivery IDs return 422."""
    before = shopping_path.read_bytes()

    response = signed_in.patch(
        f"/deliveries/{delivery_id}/status",
        json={"status": target},
    )

    assert response.status_code == 422
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("target", ["out_for_delivery", "delivered"])
@pytest.mark.parametrize("malformed", [True, False])
def test_delivery_status_storage_error(
        signed_in: TestClient,
        shopping_path: Path,
        malformed: bool,
        target: str
) -> None:
    """Test that storage read failures return 500."""
    if malformed:
        shopping_path.write_text("[]", encoding="utf-8")
    else:
        shopping_path.unlink()

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": target},
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Delivery status could not be saved"
    )

    if malformed:
        assert shopping_path.read_text(encoding="utf-8") == "[]"
    else:
        assert not shopping_path.exists()


@pytest.mark.parametrize("target", ["out_for_delivery", "delivered"])
@pytest.mark.parametrize("collection, field, value", [
    ("deliveries", "driver_id", None),
    ("orders", "id", True),
    ("orders", "subtotal", 999),
])
def test_delivery_status_invalid_saved_record(
        signed_in: TestClient,
        shopping_path: Path,
        assigned_delivery: dict,
        collection: str,
        field: str,
        value,
        target: str
) -> None:
    """Test that malformed saved records return 500."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping[collection][0][field] = value

    shopping_path.write_text(
        json.dumps(shopping), encoding="utf-8"
    )

    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": target},
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Delivery status could not be saved"
    )
    assert shopping_path.read_bytes() == before


def test_dispatch_failed_save(
        signed_in: TestClient,
        shopping_path: Path,
        assigned_delivery: dict,
        monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that failed dispatch saves leave both statuses unchanged."""
    before = shopping_path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("Simulated save failure")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", fail_replace)

        response = signed_in.patch(
            "/deliveries/1/status",
            json={"status": "out_for_delivery"},
        )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Delivery status could not be saved"
    )
    assert shopping_path.read_bytes() == before
    assert not list(shopping_path.parent.glob(".shopping.json.*.tmp"))


@pytest.mark.parametrize("target", ["out_for_delivery", "delivered"])
def test_delivery_status_rejects_inactive_admin(
        app: FastAPI,
        shopping_path: Path,
        assigned_delivery: dict,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        target: str
) -> None:
    """Test that inactive administrators cannot update delivery statuses."""
    accounts_path = tmp_path / "accounts.json"
    accounts_path.write_text("[]", encoding="utf-8")

    monkeypatch.setattr(
        dependencies.repository, "file_path", accounts_path
    )
    monkeypatch.setattr(token_service, "sessions", {})

    account = dependencies.repository.create_staff(
        "Test Admin",
        "admin@example.com",
        "unused-hash",
        "admin",
        [],
    )

    app.dependency_overrides.pop(get_current_account)

    token = token_service.create_access_token(account["id"])
    headers = {"Authorization": f"Bearer {token}"}

    client = TestClient(app)
    before = shopping_path.read_bytes()

    response = client.get("/orders/1/delivery", headers=headers)

    assert response.status_code == 200
    assert response.json() == assigned_delivery
    assert shopping_path.read_bytes() == before

    deactivated = dependencies.account_service.deactivate(account["id"])
    assert deactivated["active"] is False

    response = client.patch(
        "/deliveries/1/status",
        json={"status": target},
        headers=headers,
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Account is inactive"
    assert shopping_path.read_bytes() == before


def test_complete_delivery(
        signed_in: TestClient,
        shopping_path: Path,
        driver_path: Path,
        dispatched_delivery: dict
) -> None:
    """Test completion, persistence and delivery retrieval."""
    drivers_before = driver_path.read_bytes()
    before = json.loads(shopping_path.read_text(encoding="utf-8"))

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "delivered"}
    )

    assert response.status_code == 200
    assert response.json() == {
        **dispatched_delivery, "status": "delivered"
    }

    before["deliveries"][0]["status"] = "delivered"
    before["orders"][0]["status"] = "delivered"

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert saved == before
    assert driver_path.read_bytes() == drivers_before

    saved_bytes = shopping_path.read_bytes()

    retrieved = signed_in.get("/orders/1/delivery")

    assert retrieved.status_code == 200
    assert retrieved.json() == response.json()
    assert shopping_path.read_bytes() == saved_bytes


def test_dispatch_then_complete(
        signed_in: TestClient,
        shopping_path: Path,
        assigned_delivery: dict
) -> None:
    """Test dispatch, completion and rejection of further transitions."""
    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "out_for_delivery"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "out_for_delivery"

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "delivered"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "delivered"

    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "delivered"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Delivery is not out for delivery"
    )
    assert shopping_path.read_bytes() == before

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "out_for_delivery"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Delivery is not assigned"
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("status", ["pending", "assigned"])
def test_complete_ineligible_delivery(
        signed_in: TestClient,
        shopping_path: Path,
        assigned_delivery: dict,
        status: str
) -> None:
    """Test that completion cannot skip delivery states."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["deliveries"][0]["status"] = status

    if status == "pending":
        shopping["deliveries"][0]["driver_id"] = None

    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")
    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "delivered"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Delivery is not out for delivery"
    )
    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "status", ["ready", "delivered", "cancelled", None]
)
def test_complete_ineligible_order(
        signed_in: TestClient,
        shopping_path: Path,
        dispatched_delivery: dict,
        status: str | None
) -> None:
    """Test that completion requires an out-for-delivery order."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))

    if status is None:
        shopping["orders"] = []
    else:
        shopping["orders"][0]["status"] = status

    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")
    before = shopping_path.read_bytes()

    response = signed_in.patch(
        "/deliveries/1/status",
        json={"status": "delivered"}
    )

    assert response.status_code == 409

    if status is None:
        assert response.json()["detail"] == (
            "Order is not out for delivery"
        )

    assert shopping_path.read_bytes() == before


def test_complete_failed_save(
        signed_in: TestClient,
        shopping_path: Path,
        dispatched_delivery: dict,
        monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that a failed completion save preserves both records."""
    before = shopping_path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("Simulated save failure")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", fail_replace)

        response = signed_in.patch(
            "/deliveries/1/status",
            json={"status": "delivered"}
        )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Delivery status could not be saved"
    )
    assert shopping_path.read_bytes() == before
    assert not list(shopping_path.parent.glob(".shopping.json.*.tmp"))
