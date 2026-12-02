import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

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
    DeliveryNotPendingError,
    DriverInactiveError,
    DriverNotFoundError,
    OrderNotReadyError,
)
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
