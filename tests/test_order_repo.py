import json
import os
from pathlib import Path
import pytest
from app.repositories.order_repo import OrderRepo
from app.services.order_lifecycle import InvalidOrderTransitionError

def make_order(order_id: int, customer_id: int, source_cart_id: int, created_at: str = "2026-11-15T18:00:00Z",) -> dict:
    """Return a valid order record for tests."""
    return {
        "id": order_id,
        "customer_id": customer_id,
        "customer_name": "Test Customer",
        "restaurant_id": 1,
        "restaurant_name": "Test Restaurant",
        "source_cart_id": source_cart_id,
        "status": "placed",
        "created_at": created_at,
        "delivery_address": "123 Test St",
        "items": [
            {
                "menu_item_id": 1,
                "name": "Burger",
                "unit_price": 1250,
                "quantity": 2,
                "line_total": 2500,
            }
        ],
        "subtotal": 2500,
        "total": 2500,
    }


def write_shopping(path: Path, carts: list | None = None, orders: list | None = None) -> None:
    """Write a shopping file with the given carts and orders."""
    path.write_text(
        json.dumps({"carts": carts or [], "orders": orders or []}),
        encoding="utf-8",
    )

def test_order_repo_get_by_id(tmp_path: Path) -> None:
    """Test retrieving an order by ID and handling a missing order."""
    path = tmp_path / "shopping.json"
    orders = [make_order(1, 1, 1), make_order(2, 2, 2)]
    write_shopping(path, orders=orders)
    repo = OrderRepo(path)

    assert repo.get_by_id(2) == orders[1]
    assert repo.get_by_id(999) is None

def test_order_repo_get_for_customer_newest_first(tmp_path: Path) -> None:
    """Test that only a customer's orders are returned, newest first by creation time."""
    path = tmp_path / "shopping.json"
    orders = [
        make_order(1, 1, 1, "2026-11-15T18:00:00Z"),
        make_order(2, 2, 2, "2026-11-16T18:00:00Z"),
        make_order(3, 1, 3, "2026-11-14T18:00:00Z"),  # Higher ID but older
        make_order(4, 1, 4, "2026-11-17T09:30:00+00:00"),
    ]
    write_shopping(path, orders=orders)
    repo = OrderRepo(path)
    result = repo.get_for_customer(1)

    assert [order["id"] for order in result] == [4, 1, 3]
    assert all(order["customer_id"] == 1 for order in result)

 
def test_order_repo_get_for_customer_no_orders(tmp_path: Path) -> None:
    """Test that a customer with no orders gets an empty list."""
    path = tmp_path / "shopping.json"
    write_shopping(path, orders=[make_order(1, 1, 1)])

    assert OrderRepo(path).get_for_customer(2) == []


def test_order_repo_get_by_source_cart(tmp_path: Path) -> None:
    """Test finding the order created from a cart."""
    path = tmp_path / "shopping.json"
    orders = [make_order(1, 1, 5), make_order(2, 2, 6)]
    write_shopping(path, orders=orders)
    repo = OrderRepo(path)

    assert repo.get_by_source_cart(6) == orders[1]
    assert repo.get_by_source_cart(999) is None

def test_order_repo_does_not_change_file(tmp_path: Path) -> None:
    """Test that reading orders leaves the shopping file unchanged."""
    path = tmp_path / "shopping.json"
    write_shopping(path, orders=[make_order(1, 1, 1)])
    before = path.read_bytes()
    repo = OrderRepo(path)

    repo.get_all()
    repo.get_by_id(1)
    repo.get_for_customer(1)
    repo.get_by_source_cart(1)

    assert path.read_bytes() == before

# M3 updating status

@pytest.fixture
def m3_path(tmp_path: Path) -> Path:
    """Create a shopping file with a cart, two orders and a delivery."""
    path = tmp_path / "shopping.json"
    path.write_text(json.dumps({
        "carts": [{"id": 1, "status": "closed"}],
        "orders": [make_order(1, 1, 1), make_order(2, 2, 2)],
        "deliveries": [{"id": 1, "order_id": 9, "driver_id": None, "status": "pending"}],
    }), encoding="utf-8")
    return path


def reject(order: dict | None) -> None:
    """Check that always blocks the change."""
    raise PermissionError("blocked")


def test_update_status_changes_only_status(m3_path: Path) -> None:
    """Test that only the order's status is saved; its snapshot and other records stay the same."""
    before = json.loads(m3_path.read_text(encoding="utf-8"))

    updated = OrderRepo(m3_path).update_status(1, "preparing")

    after = json.loads(m3_path.read_text(encoding="utf-8"))
    assert updated["status"] == "preparing"
    assert after == {
        **before,
        "orders": [{**before["orders"][0], "status": "preparing"}, before["orders"][1]],
    }


def test_update_status_m2_file(tmp_path: Path) -> None:
    """Test that an M2 shopping file without deliveries can be updated."""
    path = tmp_path / "shopping.json"
    write_shopping(path, orders=[make_order(1, 1, 1)])

    OrderRepo(path).update_status(1, "preparing")

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["orders"][0]["status"] == "preparing"
    assert saved["deliveries"] == []


@pytest.mark.parametrize(
    "order_id, status, check, error",
    [
        (99, "preparing", None, LookupError),       # missing order
        (1, "delivered", None, InvalidOrderTransitionError),    # skipped steps, no check passed
        (1, "placed", None, InvalidOrderTransitionError),       # repeated status
        (1, "shipped", None, InvalidOrderTransitionError),      # unknown status
        (1, None, None, InvalidOrderTransitionError),           # wrong type
        (1, "preparing", reject, PermissionError),  # check blocks the change
    ],
)
def test_update_status_rejected_keeps_file(
        m3_path: Path, order_id: int, status, check, error: type[Exception]) -> None:
    """Test that a rejected update leaves the file unchanged."""
    before = m3_path.read_bytes()

    with pytest.raises(error):
        OrderRepo(m3_path).update_status(order_id, status, check_order=check)

    assert m3_path.read_bytes() == before


def test_update_status_failed_save_keeps_file(m3_path: Path, monkeypatch) -> None:
    """Test that a storage failure leaves the saved order unchanged and no temp file."""
    before = m3_path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_replace)

    with pytest.raises(OSError):
        OrderRepo(m3_path).update_status(1, "preparing")

    assert m3_path.read_bytes() == before
    assert [file.name for file in m3_path.parent.iterdir()] == ["shopping.json"]