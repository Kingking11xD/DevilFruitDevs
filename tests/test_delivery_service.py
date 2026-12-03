import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from pydantic import ValidationError

from app.repositories.driver_repo import DriverRepo
from app.repositories.delivery_repo import (
    DeliveryExistsError,
    DeliveryNotFoundError,
    DeliveryRepo,
)
from app.services.delivery_service import (
    DeliveryService,
    DeliveryNotAssignedError,
    DeliveryNotOutForDeliveryError,
    DeliveryNotPendingError,
    DriverInactiveError,
    DriverNotFoundError,
    OrderNotReadyError,
)
from app.services.order_lifecycle import InvalidOrderTransitionError
from app.services.order_service import OrderNotFoundError


@pytest.fixture
def shopping_path(tmp_path: Path) -> Path:
    """Create a temporary shopping file with a ready order."""
    path = tmp_path / "shopping.json"
    shopping = {
        "carts": [],
        "orders": [{"id": 1, "status": "ready"}],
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
def service(
        shopping_path: Path, driver_path: Path
) -> DeliveryService:
    """Create a service with temporary repositories."""
    return DeliveryService(
        DeliveryRepo(shopping_path),
        DriverRepo(driver_path),
    )


def test_create_delivery_for_ready_order(shopping_path: Path) -> None:
    """Test that a ready order gets a pending delivery."""
    service = DeliveryService(DeliveryRepo(shopping_path))

    delivery = service.create_for_order(1)

    assert delivery == {
        "id": 1,
        "order_id": 1,
        "driver_id": None,
        "status": "pending",
    }

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert saved["deliveries"] == [delivery]
    assert saved["orders"] == [{"id": 1, "status": "ready"}]


def test_create_delivery_for_missing_order(shopping_path: Path) -> None:
    """Test that a missing order cannot have a delivery."""
    service = DeliveryService(DeliveryRepo(shopping_path))
    before = shopping_path.read_bytes()

    with pytest.raises(OrderNotFoundError):
        service.create_for_order(99)

    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "status",
    ["placed", "preparing", "out_for_delivery", "delivered", "cancelled"],
)
def test_create_delivery_for_ineligible_order(
        shopping_path: Path, status: str
) -> None:
    """Test that only ready orders can have a delivery."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["orders"][0]["status"] = status
    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    service = DeliveryService(DeliveryRepo(shopping_path))
    before = shopping_path.read_bytes()

    with pytest.raises(OrderNotReadyError):
        service.create_for_order(1)

    assert shopping_path.read_bytes() == before


def test_create_duplicate_delivery(shopping_path: Path) -> None:
    """Test that an order cannot have two deliveries."""
    service = DeliveryService(DeliveryRepo(shopping_path))
    service.create_for_order(1)

    before = shopping_path.read_bytes()

    with pytest.raises(DeliveryExistsError):
        service.create_for_order(1)

    assert shopping_path.read_bytes() == before


def test_assign_driver_success(
        service: DeliveryService,
        shopping_path: Path,
        driver_path: Path
) -> None:
    """Test that an active driver can be assigned."""
    delivery = service.create_for_order(1)
    drivers_before = driver_path.read_bytes()

    updated = service.assign_driver(delivery["id"], 1)

    assert updated == {
        "id": delivery["id"],
        "order_id": 1,
        "driver_id": 1,
        "status": "assigned",
    }

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert saved["deliveries"] == [updated]
    assert saved["orders"] == [{"id": 1, "status": "ready"}]
    assert driver_path.read_bytes() == drivers_before


@pytest.mark.parametrize(
    "driver_id, error",
    [
        (99, DriverNotFoundError),
        (3, DriverInactiveError),
    ],
)
def test_assign_ineligible_driver(
        service: DeliveryService,
        shopping_path: Path,
        driver_id: int,
        error
) -> None:
    """Test that missing and inactive drivers are rejected."""
    delivery = service.create_for_order(1)
    before = shopping_path.read_bytes()

    with pytest.raises(error):
        service.assign_driver(delivery["id"], driver_id)

    assert shopping_path.read_bytes() == before


def test_assign_driver_missing_delivery(
        service: DeliveryService, shopping_path: Path
) -> None:
    """Test that a missing delivery is rejected."""
    before = shopping_path.read_bytes()

    with pytest.raises(DeliveryNotFoundError):
        service.assign_driver(99, 1)

    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "status", ["assigned", "out_for_delivery", "delivered"]
)
def test_assign_driver_non_pending_delivery(
        service: DeliveryService,
        shopping_path: Path,
        status: str
) -> None:
    """Test that only pending deliveries can be assigned."""
    delivery = service.create_for_order(1)

    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["deliveries"][0]["status"] = status
    shopping["deliveries"][0]["driver_id"] = 1
    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    before = shopping_path.read_bytes()

    with pytest.raises(DeliveryNotPendingError):
        service.assign_driver(delivery["id"], 2)

    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "status",
    ["placed", "preparing", "out_for_delivery",
     "delivered", "cancelled", None],
)
def test_assign_driver_ineligible_order(
        service: DeliveryService,
        shopping_path: Path,
        status: str | None
) -> None:
    """Test that assignment requires a ready order."""
    delivery = service.create_for_order(1)

    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))

    if status is None:
        shopping["orders"] = []
    else:
        shopping["orders"][0]["status"] = status

    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    before = shopping_path.read_bytes()

    with pytest.raises(OrderNotReadyError):
        service.assign_driver(delivery["id"], 1)

    assert shopping_path.read_bytes() == before


def test_concurrent_driver_assignment(
        service: DeliveryService, shopping_path: Path
) -> None:
    """Test that concurrent requests cannot assign twice."""
    delivery = service.create_for_order(1)

    def assign(driver_id: int) -> bool:
        try:
            service.assign_driver(delivery["id"], driver_id)
            return True
        except DeliveryNotPendingError:
            return False

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(assign, 1)
        second = executor.submit(assign, 2)

        results = [first.result(), second.result()]

    assert results.count(True) == 1
    assert results.count(False) == 1

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert saved["deliveries"][0]["status"] == "assigned"
    assert saved["deliveries"][0]["driver_id"] in (1, 2)
    assert saved["orders"] == [{"id": 1, "status": "ready"}]


@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"id": True},
        {"id": 1.0},
        {"name": ""},
        {"active": "true"},
    ],
)
def test_assign_driver_rejects_invalid_saved_driver(
        service: DeliveryService,
        shopping_path: Path,
        driver_path: Path,
        invalid_fields: dict
) -> None:
    """Test that malformed saved driver records are rejected."""
    delivery = service.create_for_order(1)

    drivers = json.loads(driver_path.read_text(encoding="utf-8"))
    drivers[0].update(invalid_fields)
    driver_path.write_text(json.dumps(drivers), encoding="utf-8")

    before = shopping_path.read_bytes()
    drivers_before = driver_path.read_bytes()

    with pytest.raises(ValidationError):
        service.assign_driver(delivery["id"], 1)

    assert shopping_path.read_bytes() == before
    assert driver_path.read_bytes() == drivers_before


@pytest.fixture
def delivery_for_retrieval(
        service: DeliveryService, shopping_path: Path
) -> dict:
    """Create a delivery for an order with ownership information."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["orders"][0].update({
        "customer_id": 10,
        "restaurant_id": 20,
    })
    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    return service.create_for_order(1)


@pytest.mark.parametrize(
    "account",
    [
        {"id": 1, "role": "admin", "active": True},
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
        service: DeliveryService,
        shopping_path: Path,
        delivery_for_retrieval: dict,
        account: dict
) -> None:
    """Test that authorized accounts can retrieve a delivery."""
    before = shopping_path.read_bytes()

    result = service.get_for_order(account, 1)

    assert result == delivery_for_retrieval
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
        service: DeliveryService,
        shopping_path: Path,
        delivery_for_retrieval: dict,
        account: dict
) -> None:
    """Test that inaccessible orders are treated as missing."""
    before = shopping_path.read_bytes()

    with pytest.raises(OrderNotFoundError):
        service.get_for_order(account, 1)

    assert shopping_path.read_bytes() == before


def test_get_delivery_missing_order(
        service: DeliveryService, shopping_path: Path
) -> None:
    """Test that a missing order is rejected."""
    account = {"id": 1, "role": "admin", "active": True}
    before = shopping_path.read_bytes()

    with pytest.raises(OrderNotFoundError):
        service.get_for_order(account, 99)

    assert shopping_path.read_bytes() == before


def test_get_delivery_missing_delivery(
        service: DeliveryService,
        shopping_path: Path,
        delivery_for_retrieval: dict
) -> None:
    """Test that an order without a delivery is rejected."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["deliveries"] = []
    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    account = {"id": 1, "role": "admin", "active": True}
    before = shopping_path.read_bytes()

    with pytest.raises(DeliveryNotFoundError):
        service.get_for_order(account, 1)

    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "status, driver_id",
    [
        ("assigned", 1),
        ("out_for_delivery", 1),
        ("delivered", 1),
    ],
)
def test_get_delivery_status(
        service: DeliveryService,
        shopping_path: Path,
        delivery_for_retrieval: dict,
        status: str,
        driver_id: int
) -> None:
    """Test that delivery information remains accessible as status changes."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["deliveries"][0].update({
        "status": status,
        "driver_id": driver_id,
    })
    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    account = {"id": 10, "role": "customer", "active": True}
    before = shopping_path.read_bytes()

    result = service.get_for_order(account, 1)

    assert result == shopping["deliveries"][0]
    assert shopping_path.read_bytes() == before


def test_get_delivery_invalid_record(
        service: DeliveryService,
        shopping_path: Path,
        delivery_for_retrieval: dict
) -> None:
    """Test that malformed saved deliveries are rejected."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["deliveries"][0]["status"] = "invalid"
    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    account = {"id": 1, "role": "admin", "active": True}
    before = shopping_path.read_bytes()

    with pytest.raises(ValidationError):
        service.get_for_order(account, 1)

    assert shopping_path.read_bytes() == before


@pytest.fixture
def assigned_delivery(
        service: DeliveryService, shopping_path: Path
) -> dict:
    """Create an assigned delivery with a complete ready order."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))

    shopping["orders"][0].update({
        "customer_id": 10,
        "customer_name": "Test Customer",
        "restaurant_id": 20,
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

    delivery = service.create_for_order(1)
    return service.assign_driver(delivery["id"], 1)


def test_dispatch_success(
        service: DeliveryService,
        shopping_path: Path,
        driver_path: Path,
        assigned_delivery: dict
) -> None:
    """Test that dispatch updates both statuses without changing drivers."""
    drivers_before = driver_path.read_bytes()

    updated = service.dispatch(assigned_delivery["id"])

    assert updated == {
        **assigned_delivery,
        "status": "out_for_delivery",
    }

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert saved["deliveries"] == [updated]
    assert saved["orders"][0]["status"] == "out_for_delivery"
    assert driver_path.read_bytes() == drivers_before


def test_dispatch_missing_delivery(
        service: DeliveryService, shopping_path: Path
) -> None:
    """Test that a missing delivery cannot be dispatched."""
    before = shopping_path.read_bytes()

    with pytest.raises(DeliveryNotFoundError):
        service.dispatch(99)

    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "status", ["pending", "out_for_delivery", "delivered"]
)
def test_dispatch_ineligible_delivery(
        service: DeliveryService,
        shopping_path: Path,
        assigned_delivery: dict,
        status: str
) -> None:
    """Test that only assigned deliveries can be dispatched."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["deliveries"][0]["status"] = status

    if status == "pending":
        shopping["deliveries"][0]["driver_id"] = None

    shopping_path.write_text(
        json.dumps(shopping), encoding="utf-8"
    )

    before = shopping_path.read_bytes()

    with pytest.raises(DeliveryNotAssignedError):
        service.dispatch(assigned_delivery["id"])

    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "status",
    ["placed", "preparing", "out_for_delivery", "delivered", "cancelled"],
)
def test_dispatch_ineligible_order(
        service: DeliveryService,
        shopping_path: Path,
        assigned_delivery: dict,
        status: str
) -> None:
    """Test that dispatch requires a ready order."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["orders"][0]["status"] = status

    shopping_path.write_text(
        json.dumps(shopping), encoding="utf-8"
    )

    before = shopping_path.read_bytes()

    with pytest.raises(InvalidOrderTransitionError):
        service.dispatch(assigned_delivery["id"])

    assert shopping_path.read_bytes() == before


def test_dispatch_missing_order(
        service: DeliveryService,
        shopping_path: Path,
        assigned_delivery: dict
) -> None:
    """Test that a delivery without an order cannot be dispatched."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["orders"] = []

    shopping_path.write_text(
        json.dumps(shopping), encoding="utf-8"
    )

    before = shopping_path.read_bytes()

    with pytest.raises(OrderNotReadyError):
        service.dispatch(assigned_delivery["id"])

    assert shopping_path.read_bytes() == before


def test_dispatch_does_not_require_driver_file(
        service: DeliveryService,
        driver_path: Path,
        assigned_delivery: dict
) -> None:
    """Test that dispatch does not access driver storage."""
    driver_path.unlink()

    updated = service.dispatch(assigned_delivery["id"])

    assert updated["status"] == "out_for_delivery"
    assert updated["driver_id"] == assigned_delivery["driver_id"]
    assert not driver_path.exists()


def test_concurrent_dispatch(
        service: DeliveryService,
        shopping_path: Path,
        assigned_delivery: dict
) -> None:
    """Test that concurrent requests cannot dispatch twice."""
    barrier = Barrier(2)

    def dispatch() -> bool:
        barrier.wait(timeout=5)

        try:
            service.dispatch(assigned_delivery["id"])
            return True
        except DeliveryNotAssignedError:
            return False

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(dispatch)
        second = executor.submit(dispatch)

        results = [first.result(), second.result()]

    assert results.count(True) == 1
    assert results.count(False) == 1

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert saved["deliveries"][0]["status"] == "out_for_delivery"
    assert saved["orders"][0]["status"] == "out_for_delivery"
    assert saved["deliveries"][0]["driver_id"] == 1


@pytest.fixture
def dispatched_delivery(
        service: DeliveryService,
        assigned_delivery: dict
) -> dict:
    """Create an out-for-delivery delivery and order."""
    return service.dispatch(assigned_delivery["id"])


def test_complete_success(
        service: DeliveryService,
        shopping_path: Path,
        driver_path: Path,
        dispatched_delivery: dict
) -> None:
    """Test that completion updates both statuses and preserves other data."""
    drivers_before = driver_path.read_bytes()
    before = json.loads(shopping_path.read_text(encoding="utf-8"))

    updated = service.complete(dispatched_delivery["id"])

    before["deliveries"][0]["status"] = "delivered"
    before["orders"][0]["status"] = "delivered"

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert updated == before["deliveries"][0]
    assert saved == before
    assert driver_path.read_bytes() == drivers_before


def test_complete_missing_delivery(
        service: DeliveryService,
        shopping_path: Path
) -> None:
    """Test that completing a missing delivery is rejected."""
    before = shopping_path.read_bytes()

    with pytest.raises(DeliveryNotFoundError):
        service.complete(99)

    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize("status", ["pending", "assigned", "delivered"])
def test_complete_ineligible_delivery(
        service: DeliveryService,
        shopping_path: Path,
        dispatched_delivery: dict,
        status: str
) -> None:
    """Test that only out-for-delivery deliveries can be completed."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["deliveries"][0]["status"] = status

    if status == "pending":
        shopping["deliveries"][0]["driver_id"] = None

    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")
    before = shopping_path.read_bytes()

    with pytest.raises(DeliveryNotOutForDeliveryError):
        service.complete(dispatched_delivery["id"])

    assert shopping_path.read_bytes() == before


@pytest.mark.parametrize(
    "status", ["placed", "preparing", "ready", "delivered", "cancelled"]
)
def test_complete_ineligible_order(
        service: DeliveryService,
        shopping_path: Path,
        dispatched_delivery: dict,
        status: str
) -> None:
    """Test that only out-for-delivery orders can be completed."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["orders"][0]["status"] = status

    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")
    before = shopping_path.read_bytes()

    with pytest.raises(InvalidOrderTransitionError):
        service.complete(dispatched_delivery["id"])

    assert shopping_path.read_bytes() == before


def test_complete_missing_order(
        service: DeliveryService,
        shopping_path: Path,
        dispatched_delivery: dict
) -> None:
    """Test that completion requires an associated order."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["orders"] = []

    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")
    before = shopping_path.read_bytes()

    with pytest.raises(OrderNotReadyError):
        service.complete(dispatched_delivery["id"])

    assert shopping_path.read_bytes() == before


def test_complete_does_not_require_driver_file(
        service: DeliveryService,
        driver_path: Path,
        dispatched_delivery: dict
) -> None:
    """Test that completion does not require driver storage."""
    driver_path.unlink()

    updated = service.complete(dispatched_delivery["id"])

    assert updated["status"] == "delivered"
    assert updated["driver_id"] == dispatched_delivery["driver_id"]
    assert not driver_path.exists()


def test_concurrent_completion(
        service: DeliveryService,
        shopping_path: Path,
        dispatched_delivery: dict
) -> None:
    """Test that concurrent requests cannot complete twice."""
    barrier = Barrier(2)

    def complete() -> bool:
        barrier.wait(timeout=5)
        try:
            service.complete(dispatched_delivery["id"])
            return True
        except DeliveryNotOutForDeliveryError:
            return False

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(complete)
        second = executor.submit(complete)
        results = [first.result(), second.result()]

    assert results.count(True) == 1
    assert results.count(False) == 1

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert saved["deliveries"][0]["status"] == "delivered"
    assert saved["orders"][0]["status"] == "delivered"
    assert saved["deliveries"][0]["driver_id"] == dispatched_delivery["driver_id"]
