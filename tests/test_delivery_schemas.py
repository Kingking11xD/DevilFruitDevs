import pytest
from pydantic import ValidationError

from app.schemas.delivery import (
    Delivery,
    DeliveryStatusUpdate,
    DriverAssignment,
)


def test_valid_pending_delivery() -> None:
    """Test that a pending delivery can have no driver."""
    delivery = Delivery(
        id=1,
        order_id=1,
        driver_id=None,
        status="pending",
    )

    assert delivery.id == 1
    assert delivery.order_id == 1
    assert delivery.driver_id is None
    assert delivery.status == "pending"


@pytest.mark.parametrize(
    "status",
    ["assigned", "out_for_delivery", "delivered"],
)
def test_valid_delivery_with_driver(status: str) -> None:
    """Test valid delivery statuses with an assigned driver."""
    delivery = Delivery(
        id=1,
        order_id=1,
        driver_id=2,
        status=status,
    )

    assert delivery.driver_id == 2
    assert delivery.status == status


@pytest.mark.parametrize(
    "field, value",
    [
        ("id", 0),
        ("id", -1),
        ("id", "1"),
        ("id", True),
        ("order_id", 0),
        ("order_id", -1),
        ("order_id", "1"),
        ("order_id", True),
        ("order_id", 1.0),
        ("driver_id", 0),
        ("driver_id", -1),
        ("driver_id", "2"),
        ("driver_id", True),
        ("status", "invalid"),
    ],
)
def test_invalid_delivery_fields(field: str, value) -> None:
    """Test that invalid delivery fields are rejected."""
    data = {
        "id": 1,
        "order_id": 1,
        "driver_id": 2,
        "status": "assigned",
    }
    data[field] = value

    with pytest.raises(ValidationError):
        Delivery(**data)


@pytest.mark.parametrize(
    "field",
    ["id", "order_id", "driver_id", "status"],
)
def test_missing_delivery_fields(field: str) -> None:
    """Test that all delivery fields are required."""
    data = {
        "id": 1,
        "order_id": 1,
        "driver_id": None,
        "status": "pending",
    }
    del data[field]

    with pytest.raises(ValidationError):
        Delivery(**data)


def test_pending_delivery_with_driver() -> None:
    """Test that a pending delivery can't have an assigned driver."""
    with pytest.raises(ValidationError):
        Delivery(
            id=1,
            order_id=1,
            driver_id=2,
            status="pending",
        )


@pytest.mark.parametrize(
    "status",
    ["assigned", "out_for_delivery", "delivered"],
)
def test_delivery_without_required_driver(status: str) -> None:
    """Test that non-pending deliveries require a driver."""
    with pytest.raises(ValidationError):
        Delivery(
            id=1,
            order_id=1,
            driver_id=None,
            status=status,
        )


def test_driver_assignment_valid():
    """Accept a valid driver ID."""
    assignment = DriverAssignment(driver_id=1)

    assert assignment.driver_id == 1


@pytest.mark.parametrize("data", [
    {},
    {"driver_id": "1"},
    {"driver_id": 1.0},
    {"driver_id": True},
    {"driver_id": 0},
    {"driver_id": -1},
    {"driver_id": None},
    {"driver_id": 1, "status": "assigned"},
])
def test_driver_assignment_invalid(data):
    """Reject invalid driver assignment requests."""
    with pytest.raises(ValidationError):
        DriverAssignment(**data)


def test_delivery_status_update_valid():
    """Accept a valid dispatch status."""
    update = DeliveryStatusUpdate(status="out_for_delivery")

    assert update.status == "out_for_delivery"


@pytest.mark.parametrize("data", [
    {},
    {"status": "pending"},
    {"status": "assigned"},
    {"status": "cancelled"},
    {"status": "invalid"},
    {"status": None},
    {"status": 1},
    {"status": True},
    {"status": "out_for_delivery", "driver_id": 1},
])
def test_delivery_status_update_invalid(data):
    """Reject invalid delivery status update requests."""
    with pytest.raises(ValidationError):
        DeliveryStatusUpdate(**data)


def test_delivery_status_update_delivered():
    """Test that delivered is a valid status update."""
    update = DeliveryStatusUpdate(status="delivered")
    assert update.status == "delivered"
