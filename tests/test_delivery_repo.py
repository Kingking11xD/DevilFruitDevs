import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.repositories.delivery_repo import (
    DeliveryExistsError,
    DeliveryNotFoundError,
    DeliveryRepo,
)
from app.repositories import json_store


@pytest.fixture
def shopping_path(tmp_path: Path) -> Path:
    """Create a temporary shopping file."""
    path = tmp_path / "shopping.json"
    shopping = {
        "carts": [{"id": 1}],
        "orders": [{"id": 1}, {"id": 2}],
        "deliveries": [],
    }
    path.write_text(json.dumps(shopping), encoding="utf-8")
    return path


def test_delivery_repo_create(shopping_path: Path) -> None:
    """Test that a pending delivery is created and saved."""
    repo = DeliveryRepo(shopping_path)

    delivery = repo.create(1)

    expected = {
        "id": 1,
        "order_id": 1,
        "driver_id": None,
        "status": "pending",
    }

    assert delivery == expected
    assert repo.get_all() == [expected]

    saved = json.loads(shopping_path.read_text(encoding="utf-8"))
    assert saved["deliveries"] == [expected]


def test_delivery_repo_get_all(shopping_path: Path) -> None:
    """Test that all deliveries are retrieved."""
    repo = DeliveryRepo(shopping_path)

    assert repo.get_all() == []

    first = repo.create(1)
    second = repo.create(2)

    assert repo.get_all() == [first, second]


def test_delivery_repo_get_by_id(shopping_path: Path) -> None:
    """Test retrieval by delivery ID."""
    repo = DeliveryRepo(shopping_path)
    delivery = repo.create(1)

    assert repo.get_by_id(delivery["id"]) == delivery
    assert repo.get_by_id(99) is None


def test_delivery_repo_get_by_order_id(shopping_path: Path) -> None:
    """Test retrieval by order ID."""
    repo = DeliveryRepo(shopping_path)
    delivery = repo.create(2)

    assert repo.get_by_order_id(2) == delivery
    assert repo.get_by_order_id(99) is None


def test_delivery_repo_assigns_next_id(shopping_path: Path) -> None:
    """Test that a delivery gets an ID higher than existing IDs."""
    shopping = json.loads(shopping_path.read_text(encoding="utf-8"))
    shopping["deliveries"] = [
        {
            "id": 2,
            "order_id": 1,
            "driver_id": None,
            "status": "pending",
        },
        {
            "id": 7,
            "order_id": 2,
            "driver_id": None,
            "status": "pending",
        },
    ]
    shopping["orders"].append({"id": 3})
    shopping_path.write_text(json.dumps(shopping), encoding="utf-8")

    repo = DeliveryRepo(shopping_path)

    assert repo.create(3)["id"] == 8


def test_delivery_repo_rejects_duplicate(shopping_path: Path) -> None:
    """Test that an order cannot have multiple deliveries."""
    repo = DeliveryRepo(shopping_path)
    repo.create(1)

    before = shopping_path.read_bytes()

    with pytest.raises(DeliveryExistsError):
        repo.create(1)

    assert shopping_path.read_bytes() == before
    assert len(repo.get_all()) == 1


@pytest.mark.parametrize("order_id", ["1", True, 1.0])
def test_delivery_repo_rejects_invalid_order_id_types(
        shopping_path: Path, order_id
) -> None:
    """Test that invalid order ID types cannot bypass validation."""
    repo = DeliveryRepo(shopping_path)
    repo.create(1)

    before = shopping_path.read_bytes()

    with pytest.raises(ValidationError):
        repo.create(order_id)

    assert shopping_path.read_bytes() == before
    assert len(repo.get_all()) == 1


def test_delivery_repo_invalid_order_id(shopping_path: Path) -> None:
    """Test that an invalid order ID is rejected before saving."""
    repo = DeliveryRepo(shopping_path)
    before = shopping_path.read_bytes()

    with pytest.raises(ValidationError):
        repo.create(0)

    assert shopping_path.read_bytes() == before


def test_delivery_repo_preserves_carts_and_orders(
        shopping_path: Path
) -> None:
    """Test that creating a delivery preserves carts and orders."""
    repo = DeliveryRepo(shopping_path)
    before = json.loads(shopping_path.read_text(encoding="utf-8"))

    repo.create(1)

    after = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert after["carts"] == before["carts"]
    assert after["orders"] == before["orders"]


def test_delivery_repo_m2_compatibility(tmp_path: Path) -> None:
    """Test that deliveries can be added to an M2 shopping file."""
    path = tmp_path / "shopping.json"
    shopping = {
        "carts": [{"id": 1}],
        "orders": [{"id": 1}],
    }
    path.write_text(json.dumps(shopping), encoding="utf-8")

    repo = DeliveryRepo(path)

    assert repo.get_all() == []

    delivery = repo.create(1)

    saved = json.loads(path.read_text(encoding="utf-8"))

    assert saved["carts"] == shopping["carts"]
    assert saved["orders"] == shopping["orders"]
    assert saved["deliveries"] == [delivery]


def test_delivery_repo_read_keeps_data(shopping_path: Path) -> None:
    """Test that reading deliveries does not modify saved data."""
    repo = DeliveryRepo(shopping_path)
    repo.create(1)

    before = shopping_path.read_bytes()

    repo.get_all()
    repo.get_by_id(1)
    repo.get_by_order_id(1)

    assert shopping_path.read_bytes() == before


def test_delivery_repo_missing_file(tmp_path: Path) -> None:
    """Test that a missing shopping file raises an error."""
    repo = DeliveryRepo(tmp_path / "missing.json")

    with pytest.raises(FileNotFoundError):
        repo.get_all()


@pytest.mark.parametrize(
    "shopping",
    [
        [],
        {"carts": [], "orders": [], "deliveries": "invalid"},
        {"carts": [], "orders": [], "deliveries": [1]},
    ],
)
def test_delivery_repo_invalid_structure(
        tmp_path: Path, shopping
) -> None:
    """Test that invalid shopping structures are rejected."""
    path = tmp_path / "shopping.json"
    path.write_text(json.dumps(shopping), encoding="utf-8")

    repo = DeliveryRepo(path)

    with pytest.raises(ValueError):
        repo.get_all()


def test_delivery_repo_failed_save(
        shopping_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that a failed save leaves existing data unchanged."""
    repo = DeliveryRepo(shopping_path)
    repo.create(1)

    before = shopping_path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("Simulated save failure")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", fail_replace)

        with pytest.raises(OSError):
            repo.create(2)

    assert shopping_path.read_bytes() == before
    assert list(shopping_path.parent.iterdir()) == [shopping_path]
    assert len(repo.get_all()) == 1
    assert repo.get_by_order_id(2) is None


def test_delivery_repo_concurrent_creation(shopping_path: Path) -> None:
    """Test that concurrent creation cannot produce duplicate deliveries."""
    repo = DeliveryRepo(shopping_path)

    def create_delivery() -> bool:
        try:
            repo.create(1)
            return True
        except DeliveryExistsError:
            return False

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(create_delivery)
        second = executor.submit(create_delivery)

        results = [first.result(), second.result()]

    assert results.count(True) == 1
    assert results.count(False) == 1
    assert len(repo.get_all()) == 1


def test_delivery_repo_default_path_uses_data_dir(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that the repository uses the configured data directory."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    assert DeliveryRepo().file_path == tmp_path / "shopping.json"


def test_delivery_repo_check_order(shopping_path: Path) -> None:
    """Test that the callback receives the matching order."""
    repo = DeliveryRepo(shopping_path)

    def check_order(order) -> None:
        assert order == {"id": 2}

    delivery = repo.create(2, check_order=check_order)

    assert delivery["order_id"] == 2
    assert repo.get_all() == [delivery]


def test_delivery_repo_check_missing_order(shopping_path: Path) -> None:
    """Test that the callback receives None for a missing order."""
    repo = DeliveryRepo(shopping_path)

    def check_order(order) -> None:
        assert order is None
        raise ValueError("Order not found")

    with pytest.raises(ValueError, match="Order not found"):
        repo.create(99, check_order=check_order)

    assert repo.get_all() == []


def test_delivery_repo_failed_order_check(shopping_path: Path) -> None:
    """Test that failed order validation leaves saved data unchanged."""
    repo = DeliveryRepo(shopping_path)
    repo.create(1)

    before = shopping_path.read_bytes()

    def check_order(order) -> None:
        raise ValueError("Order is not ready")

    with pytest.raises(ValueError, match="Order is not ready"):
        repo.create(2, check_order=check_order)

    assert shopping_path.read_bytes() == before
    assert len(repo.get_all()) == 1


def test_delivery_repo_assign_driver(shopping_path: Path) -> None:
    """Test that driver assignment is saved."""
    repo = DeliveryRepo(shopping_path)
    delivery = repo.create(1)

    before = json.loads(shopping_path.read_text(encoding="utf-8"))

    def check(delivery, order) -> None:
        assert delivery["status"] == "pending"
        assert order == {"id": 1}

    updated = repo.assign_driver(delivery["id"], 2, check)

    assert updated == {
        "id": delivery["id"],
        "order_id": 1,
        "driver_id": 2,
        "status": "assigned",
    }
    assert repo.get_by_id(delivery["id"]) == updated

    after = json.loads(shopping_path.read_text(encoding="utf-8"))

    assert after["deliveries"] == [updated]
    assert after["orders"] == before["orders"]
    assert after["carts"] == before["carts"]


def test_delivery_repo_assign_missing_delivery(shopping_path: Path) -> None:
    """Test that assigning a missing delivery leaves data unchanged."""
    repo = DeliveryRepo(shopping_path)
    before = shopping_path.read_bytes()

    with pytest.raises(DeliveryNotFoundError):
        repo.assign_driver(99, 1, lambda delivery, order: None)

    assert shopping_path.read_bytes() == before


def test_delivery_repo_failed_assignment_check(shopping_path: Path) -> None:
    """Test that failed assignment validation leaves data unchanged."""
    repo = DeliveryRepo(shopping_path)
    delivery = repo.create(1)
    before = shopping_path.read_bytes()

    def check(delivery, order) -> None:
        raise ValueError("Assignment rejected")

    with pytest.raises(ValueError, match="Assignment rejected"):
        repo.assign_driver(delivery["id"], 1, check)

    assert shopping_path.read_bytes() == before


def test_delivery_repo_failed_assignment_save(
        shopping_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that a failed assignment save leaves data unchanged."""
    repo = DeliveryRepo(shopping_path)
    delivery = repo.create(1)
    before = shopping_path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("Simulated save failure")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", fail_replace)

        with pytest.raises(OSError):
            repo.assign_driver(
                delivery["id"], 1, lambda delivery, order: None
            )

    assert shopping_path.read_bytes() == before
    assert repo.get_by_id(delivery["id"]) == delivery
    assert list(shopping_path.parent.iterdir()) == [shopping_path]


@pytest.fixture
def dispatch_shopping_path(tmp_path: Path) -> Path:
    """Create shopping data for delivery dispatch tests."""
    path = tmp_path / "shopping.json"

    order = {
        "id": 1,
        "customer_id": 1,
        "customer_name": "Test Customer",
        "restaurant_id": 1,
        "restaurant_name": "Test Restaurant",
        "source_cart_id": 1,
        "status": "ready",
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
    }

    shopping = {
        "carts": [{"id": 1}],
        "orders": [
            order,
            {**order, "id": 2, "source_cart_id": 2},
        ],
        "deliveries": [
            {
                "id": 1,
                "order_id": 1,
                "driver_id": 2,
                "status": "assigned",
            },
            {
                "id": 2,
                "order_id": 2,
                "driver_id": None,
                "status": "pending",
            },
        ],
    }

    path.write_text(json.dumps(shopping), encoding="utf-8")
    return path


@pytest.mark.parametrize("new_status", ["out_for_delivery", "delivered"])
def test_delivery_repo_update_status(
        dispatch_shopping_path: Path,
        new_status: str
) -> None:
    """Test that both statuses change and other data is preserved."""
    repo = DeliveryRepo(dispatch_shopping_path)

    if new_status == "delivered":
        repo.update_status(
            1, "out_for_delivery", lambda delivery, order: None
        )

    before = json.loads(
        dispatch_shopping_path.read_text(encoding="utf-8")
    )

    def check(delivery, order) -> None:
        assert delivery == before["deliveries"][0]
        assert order == before["orders"][0]

    updated = repo.update_status(1, new_status, check)

    before["deliveries"][0]["status"] = new_status
    before["orders"][0]["status"] = new_status

    after = json.loads(
        dispatch_shopping_path.read_text(encoding="utf-8")
    )

    assert updated == before["deliveries"][0]
    assert after == before


def test_delivery_repo_update_missing_delivery(
        dispatch_shopping_path: Path
) -> None:
    """Test that updating a missing delivery leaves data unchanged."""
    repo = DeliveryRepo(dispatch_shopping_path)
    before = dispatch_shopping_path.read_bytes()

    with pytest.raises(DeliveryNotFoundError):
        repo.update_status(
            99, "out_for_delivery", lambda delivery, order: None
        )

    assert dispatch_shopping_path.read_bytes() == before


def test_delivery_repo_failed_status_check(
        dispatch_shopping_path: Path
) -> None:
    """Test that failed status validation leaves data unchanged."""
    repo = DeliveryRepo(dispatch_shopping_path)
    before = dispatch_shopping_path.read_bytes()

    def check(delivery, order) -> None:
        raise ValueError("Status update rejected")

    with pytest.raises(ValueError, match="Status update rejected"):
        repo.update_status(1, "out_for_delivery", check)

    assert dispatch_shopping_path.read_bytes() == before


@pytest.mark.parametrize("collection, field, value", [
    ("deliveries", "id", True),
    ("deliveries", "id", 1.0),
    ("deliveries", "order_id", True),
    ("deliveries", "driver_id", None),
    ("deliveries", "status", "invalid"),
    ("orders", "id", True),
    ("orders", "id", 1.0),
    ("orders", "status", "invalid"),
    ("orders", "subtotal", 999),
])
def test_delivery_repo_update_invalid_record(
        dispatch_shopping_path: Path, collection, field, value
) -> None:
    """Test that malformed saved records cannot be updated."""
    shopping = json.loads(
        dispatch_shopping_path.read_text(encoding="utf-8")
    )
    shopping[collection][0][field] = value
    dispatch_shopping_path.write_text(
        json.dumps(shopping), encoding="utf-8"
    )

    repo = DeliveryRepo(dispatch_shopping_path)
    before = dispatch_shopping_path.read_bytes()

    with pytest.raises(ValueError):
        repo.update_status(
            1, "out_for_delivery", lambda delivery, order: None
        )

    assert dispatch_shopping_path.read_bytes() == before


def test_delivery_repo_invalid_new_status(
        dispatch_shopping_path: Path
) -> None:
    """Test that an invalid new status leaves data unchanged."""
    repo = DeliveryRepo(dispatch_shopping_path)
    before = dispatch_shopping_path.read_bytes()

    with pytest.raises(ValidationError):
        repo.update_status(
            1, "invalid", lambda delivery, order: None
        )

    assert dispatch_shopping_path.read_bytes() == before


@pytest.mark.parametrize("new_status", ["out_for_delivery", "delivered"])
def test_delivery_repo_failed_status_save(
        dispatch_shopping_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        new_status: str
) -> None:
    """Test that a failed save leaves both statuses unchanged."""
    repo = DeliveryRepo(dispatch_shopping_path)

    if new_status == "delivered":
        repo.update_status(
            1, "out_for_delivery", lambda delivery, order: None
        )

    before = dispatch_shopping_path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("Simulated save failure")

    with monkeypatch.context() as patch:
        patch.setattr(json_store.os, "replace", fail_replace)

        with pytest.raises(OSError):
            repo.update_status(
                1, new_status, lambda delivery, order: None
            )

    assert dispatch_shopping_path.read_bytes() == before
    assert list(dispatch_shopping_path.parent.iterdir()) == [
        dispatch_shopping_path
    ]
