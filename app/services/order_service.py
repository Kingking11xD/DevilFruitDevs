from collections.abc import Callable
from typing import Any
from app.repositories.order_repo import OrderRepo
from app.services.order_lifecycle import check_order_transition

class OrderNotFoundError(Exception):
    """Raised when an order doesn't exist or belongs to another customer."""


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