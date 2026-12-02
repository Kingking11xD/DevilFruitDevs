from collections.abc import Callable
from typing import Any
from app.repositories.order_repo import OrderRepo
from app.services.order_lifecycle import InvalidOrderTransitionError, check_order_transition
from app.services.permissions import require_role

class OrderNotFoundError(Exception):
    """Raised when an order doesn't exist or belongs to another customer."""

MANAGEMENT_STATUSES = {"preparing", "ready"}

class OrderNotFoundError(Exception):
    """Raised when an order doesn't exist or belongs to another customer."""


def _can_manage(account: dict[str, Any], order: dict[str, Any]) -> bool:
    """Return whether an admin or staff account can manage this order."""
    return (account["role"] == "admin"
            or order["restaurant_id"] in account["managed_restaurant_ids"])

class OrderService:
    """Retrieve orders for the signed-in customer."""

    def __init__(self, repository: OrderRepo) -> None:
        """Initialize the service with an order repository."""
        self.repository = repository

    def list_for_customer(self, customer_id: int) -> list[dict[str, Any]]:
        """Return a customer's orders, newest first."""
        return self.repository.get_for_customer(customer_id)

    def get_for_customer(self, customer_id: int, order_id: int) -> dict[str, Any]:
        """Return one of a customer's orders.
        Another customer's order is treated the same as a missing order, so
        the response doesn't reveal which order IDs exist.
        """
        order = self.repository.get_by_id(order_id)
        if order is None or order["customer_id"] != customer_id:
            raise OrderNotFoundError(order_id)
        return order

    def change_status(
            self, order_id: int, new_status: str,
            check_access: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Move an order to a new status if the lifecycle allows it."""
        def check(order: dict[str, Any] | None) -> None:
            if order is None:
                raise OrderNotFoundError(order_id)
            if check_access is not None:
                check_access(order)
            check_order_transition(order["status"], new_status)

        return self.repository.update_status(order_id, new_status, check_order=check)

    def list_for_manager(self, account: dict[str, Any]) -> list[dict[str, Any]]:
        """Return the orders an admin or staff account can manage, oldest first.
        Admins see every order; staff see orders for their assigned restaurants.
        """
        require_role(account, {"admin", "restaurant_user"})
        orders = [order for order in self.repository.get_all() if _can_manage(account, order)]
        return sorted(orders, key=lambda order: order["id"])

    def update_status_as_manager(
            self, account: dict[str, Any], order_id: int, new_status: str) -> dict[str, Any]:
        """Move an order to preparing or ready for an admin or assigned staff member."""
        require_role(account, {"admin", "restaurant_user"})
        if new_status not in MANAGEMENT_STATUSES:
            raise InvalidOrderTransitionError(f"Staff cannot set status {new_status}")

        def check_access(order: dict[str, Any]) -> None:
            if not _can_manage(account, order):
                raise OrderNotFoundError(order_id)

        return self.change_status(order_id, new_status, check_access=check_access)

    def cancel(self, account: dict[str, Any], order_id: int) -> dict[str, Any]:
        """Cancel a placed order for customer or admin."""
        require_role(account, {"customer", "admin"})

        def check_access(order: dict[str, Any]) -> None:
            if account["role"] == "customer" and order["customer_id"] != account["id"]:
                raise OrderNotFoundError(order_id)

        return self.change_status(order_id, "cancelled", check_access=check_access)