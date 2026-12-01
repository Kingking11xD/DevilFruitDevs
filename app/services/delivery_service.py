from typing import Any

from app.repositories.delivery_repo import DeliveryRepo
from app.services.order_service import OrderNotFoundError


class OrderNotReadyError(Exception):
    """Raised when an order is not ready for delivery."""


class DeliveryService:
    """Handle delivery operations."""

    def __init__(self, repository: DeliveryRepo) -> None:
        """Initialize the service with a delivery repository."""
        self.repository = repository

    def create_for_order(self, order_id: int) -> dict[str, Any]:
        """Create a pending delivery for a ready order."""
        def check_order(order: dict[str, Any] | None) -> None:
            """Check whether the order is eligible for delivery."""
            if order is None:
                raise OrderNotFoundError(order_id)

            if order["status"] != "ready":
                raise OrderNotReadyError("Order is not ready")

        return self.repository.create(order_id, check_order=check_order)
