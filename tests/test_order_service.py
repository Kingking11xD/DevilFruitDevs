import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from app.repositories.order_repo import OrderRepo
from app.services.order_lifecycle import InvalidOrderTransitionError
from app.services.order_service import OrderNotFoundError, OrderService
from app.services.permissions import PermissionDeniedError
from app.services.report_service import ReportService


def make_order(order_id: int, customer_id: int, created_at: str) -> dict:
    """Return a valid order record for tests."""
    return {
        "id": order_id,
        "customer_id": customer_id,
        "customer_name": "Test Customer",
        "restaurant_id": 1,
        "restaurant_name": "Test Restaurant",
        "source_cart_id": order_id,
        "status": "placed",
        "created_at": created_at,
        "delivery_address": "123 Test St",
        "items": [
            {"menu_item_id": 1, "name": "Burger", "unit_price": 1250, "quantity": 2, "line_total": 2500}
        ],
        "subtotal": 2500,
        "total": 2500,
    }


@pytest.fixture
def service(tmp_path: Path) -> OrderService:
    """Create an order service over an isolated shopping file."""
    path = tmp_path / "shopping.json"
    orders = [
        make_order(1, 1, "2026-11-14T18:00:00Z"),
        make_order(2, 2, "2026-11-15T18:00:00Z"),
        make_order(3, 1, "2026-11-16T18:00:00Z"),
    ]
    path.write_text(json.dumps({"carts": [], "orders": orders}), encoding="utf-8")
    return OrderService(OrderRepo(path))


def test_list_for_customer_returns_own_orders_newest_first(service: OrderService) -> None:
    """Test that a customer only sees their own orders, newest first."""
    orders = service.list_for_customer(1)

    assert [order["id"] for order in orders] == [3, 1]


def test_list_for_customer_with_no_orders(service: OrderService) -> None:
    """Test that a customer with no orders gets an empty list."""
    assert service.list_for_customer(99) == []


def test_get_for_customer_returns_own_order(service: OrderService) -> None:
    """Test that a customer can retrieve one of their orders."""
    order = service.get_for_customer(1, 3)

    assert order["id"] == 3
    assert order["customer_id"] == 1


def test_get_for_customer_missing_order(service: OrderService) -> None:
    """Test that a missing order raises a not-found error."""
    with pytest.raises(OrderNotFoundError):
        service.get_for_customer(1, 999)


def test_get_for_customer_other_customers_order(service: OrderService) -> None:
    """Test that another customer's order is treated as not found."""
    with pytest.raises(OrderNotFoundError):
        service.get_for_customer(1, 2)

# M3 updated status

def test_change_status_full_lifecycle(service: OrderService) -> None:
    """Test that an order moves through every step to delivered and each step is saved."""
    for status in ["preparing", "ready", "out_for_delivery", "delivered"]:
        assert service.change_status(1, status)["status"] == status
        assert service.repository.get_by_id(1)["status"] == status


def test_change_status_cancel_placed_order(service: OrderService) -> None:
    """Test that a placed order can be cancelled and stays retrievable."""
    service.change_status(1, "cancelled")

    order = service.get_for_customer(1, 1)
    assert order["status"] == "cancelled"
    assert order["items"][0]["name"] == "Burger"


@pytest.mark.parametrize(
    "order_id, steps, rejected, error",
    [
        (99, [], "preparing", OrderNotFoundError),               # missing order
        (1, [], "ready", InvalidOrderTransitionError),           # skipped step
        (1, ["preparing"], "placed", InvalidOrderTransitionError),     # backward step
        (1, ["preparing"], "cancelled", InvalidOrderTransitionError),  # late cancellation
        (1, ["cancelled"], "preparing", InvalidOrderTransitionError),  # cancelled is final
    ],
)
def test_change_status_rejected_keeps_order(
        service: OrderService, order_id: int, steps: list[str], rejected: str,
        error: type[Exception]) -> None:
    """Test that invalid changes raise and leave the saved data unchanged."""
    for status in steps:
        service.change_status(order_id, status)
    before = service.repository.file_path.read_bytes()

    with pytest.raises(error):
        service.change_status(order_id, rejected)

    assert service.repository.file_path.read_bytes() == before


def test_change_status_access_check_runs_first(service: OrderService) -> None:
    """Test that a blocked user is stopped before the transition check and nothing is saved."""
    before = service.repository.file_path.read_bytes()

    def block(order: dict) -> None:
        raise PermissionError("blocked")

    with pytest.raises(PermissionError):
        service.change_status(1, "delivered", check_access=block)  # also an invalid step

    assert service.repository.file_path.read_bytes() == before


@pytest.mark.parametrize(
    "requests",
    [["preparing", "preparing"], ["preparing", "cancelled"]],
)
def test_change_status_concurrent_requests(service: OrderService, requests: list[str]) -> None:
    """Test that two simultaneous changes to a placed order can't both succeed."""
    def attempt(status: str) -> str | None:
        try:
            return service.change_status(1, status)["status"]
        except InvalidOrderTransitionError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, requests))

    winners = [result for result in results if result is not None]
    assert len(winners) == 1
    assert service.repository.get_by_id(1)["status"] == winners[0]

# mgmt

ADMIN = {"id": 10, "role": "admin", "active": True, "managed_restaurant_ids": []}
STAFF = {"id": 11, "role": "restaurant_user", "active": True, "managed_restaurant_ids": [1]}

@pytest.fixture
def mixed_service(tmp_path: Path) -> OrderService:
    """Create a service with orders 1 and 3 at restaurant 1 and order 2 at restaurant 2."""
    path = tmp_path / "shopping.json"
    orders = [make_order(order_id, 1, "2026-11-15T18:00:00Z") for order_id in (3, 1, 2)]
    orders[2]["restaurant_id"] = 2
    path.write_text(json.dumps({"carts": [], "orders": orders}), encoding="utf-8")
    return OrderService(OrderRepo(path))


@pytest.mark.parametrize(
    "account, expected",
    [
        (ADMIN, [1, 2, 3]),
        (STAFF, [1, 3]),
        ({**STAFF, "managed_restaurant_ids": []}, []),
    ],
)
def test_list_for_manager(mixed_service: OrderService, account: dict, expected: list[int]) -> None:
    """Test that admins see all orders and staff see their restaurants' orders, oldest first."""
    assert [order["id"] for order in mixed_service.list_for_manager(account)] == expected


@pytest.mark.parametrize("account", [ADMIN, STAFF])
def test_update_status_as_manager(mixed_service: OrderService, account: dict) -> None:
    """Test that admins and assigned staff can move an order to preparing."""
    updated = mixed_service.update_status_as_manager(account, 1, "preparing")

    assert updated["status"] == "preparing"


@pytest.mark.parametrize(
    "order_id, status, error",
    [
        (2, "preparing", OrderNotFoundError),            # another restaurant's order
        (1, "delivered", InvalidOrderTransitionError),   # not a management step
        (1, "cancelled", InvalidOrderTransitionError),   # cancellation has its own operation
    ],
)
def test_update_status_as_manager_rejected(
        mixed_service: OrderService, order_id: int, status: str, error: type[Exception]) -> None:
    """Test that staff can't reach other restaurants' orders or set other statuses."""
    before = mixed_service.repository.file_path.read_bytes()

    with pytest.raises(error):
        mixed_service.update_status_as_manager(STAFF, order_id, status)

    assert mixed_service.repository.file_path.read_bytes() == before

# canceling the order

CUSTOMER = {"id": 1, "role": "customer", "active": True, "managed_restaurant_ids": []}


@pytest.mark.parametrize("account", [CUSTOMER, ADMIN])
def test_cancel_placed_order(service: OrderService, account: dict) -> None:
    """Test that the owning customer or an admin can cancel a placed order."""
    assert service.cancel(account, 1)["status"] == "cancelled"
    assert service.repository.get_by_id(1)["status"] == "cancelled"


@pytest.mark.parametrize(
    "account, order_id, steps, error",
    [
        (CUSTOMER, 2, [], OrderNotFoundError),                    # another customer's order
        (CUSTOMER, 99, [], OrderNotFoundError),                   # missing order
        (CUSTOMER, 1, ["preparing"], InvalidOrderTransitionError),  # too late
        (ADMIN, 1, ["preparing"], InvalidOrderTransitionError),     # too late, even for admins
        (CUSTOMER, 1, ["cancelled"], InvalidOrderTransitionError),  # already cancelled
        (STAFF, 1, [], PermissionDeniedError),                    # staff can't cancel
    ],
)
def test_cancel_rejected_keeps_order(
        service: OrderService, account: dict, order_id: int, steps: list[str],
        error: type[Exception]) -> None:
    """Test that blocked or late cancellations raise and leave the saved data unchanged."""
    for status in steps:
        service.change_status(order_id, status)
    before = service.repository.file_path.read_bytes()

    with pytest.raises(error):
        service.cancel(account, order_id)

    assert service.repository.file_path.read_bytes() == before


def test_cancelled_order_left_out_of_revenue(service: OrderService) -> None:
    """Test that reports count a cancelled order but don't include it in revenue or top items."""
    for status in ["preparing", "ready", "out_for_delivery", "delivered"]:
        service.change_status(3, status)
    service.cancel(CUSTOMER, 1)
    reports = ReportService(service.repository)

    assert [row["revenue"] for row in reports.revenue()] == [2500]   # only order 3
    assert [row["quantity"] for row in reports.top_items()] == [2]
    counts = reports.order_counts()
    assert (counts["cancelled"], counts["delivered"], counts["placed"]) == (1, 1, 1)