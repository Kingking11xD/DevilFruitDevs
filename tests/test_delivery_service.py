import json
from pathlib import Path

import pytest

from app.repositories.delivery_repo import DeliveryExistsError, DeliveryRepo
from app.services.delivery_service import DeliveryService, OrderNotReadyError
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
