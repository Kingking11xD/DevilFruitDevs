from typing import Any

from app.repositories.delivery_repo import DeliveryNotFoundError, DeliveryRepo
from app.repositories.driver_repo import DriverRepo
from app.repositories.order_repo import OrderRepo
from app.schemas.delivery import Delivery
from app.schemas.driver import Driver
from app.services.order_service import OrderNotFoundError
from app.services.permissions import (
    PermissionDeniedError,
    ResourceNotFoundError,
    require_owner,
    require_restaurant_access,
)
from app.services.order_lifecycle import check_order_transition


class OrderNotReadyError(Exception):
    """Raised when an order is not ready for delivery."""


class DriverNotFoundError(Exception):
    """Raised when a driver does not exist."""


class DriverInactiveError(Exception):
    """Raised when a driver is inactive."""


class DeliveryNotPendingError(Exception):
    """Raised when a delivery is not pending."""


class DeliveryNotAssignedError(Exception):
    """Raised when a delivery is not assigned."""


class DeliveryNotOutForDeliveryError(Exception):
    """Raised when a delivery is not out for delivery."""


class DeliveryService:
    """Handle delivery operations."""

    def __init__(
            self, repository: DeliveryRepo,
            driver_repository: DriverRepo | None = None,
            order_repository: OrderRepo | None = None
    ) -> None:
        """Initialize the service with its repositories."""
        self.repository = repository
        self.driver_repository = driver_repository or DriverRepo()
        self.order_repository = order_repository or OrderRepo(
            repository.file_path
        )

    def create_for_order(self, order_id: int) -> dict[str, Any]:
        """Create a pending delivery for a ready order."""
        def check_order(order: dict[str, Any] | None) -> None:
            """Check whether the order is eligible for delivery."""
            if order is None:
                raise OrderNotFoundError(order_id)

            if order["status"] != "ready":
                raise OrderNotReadyError("Order is not ready")

        return self.repository.create(order_id, check_order=check_order)

    def assign_driver(
            self, delivery_id: int, driver_id: int
    ) -> dict[str, Any]:
        """Assign an active driver to a pending delivery."""
        driver = self.driver_repository.get_by_id(driver_id)

        if driver is None:
            raise DriverNotFoundError("Driver not found")

        validated_driver = Driver.model_validate(driver)

        if not validated_driver.active:
            raise DriverInactiveError("Driver is inactive")

        def check(
                delivery: dict[str, Any],
                order: dict[str, Any] | None
        ) -> None:
            if delivery["status"] != "pending":
                raise DeliveryNotPendingError("Delivery is not pending")

            if order is None or order["status"] != "ready":
                raise OrderNotReadyError("Order is not ready")

        return self.repository.assign_driver(delivery_id, driver_id, check)

    def dispatch(self, delivery_id: int) -> dict[str, Any]:
        """Dispatch an assigned delivery for a ready order."""

        def check(
                delivery: dict[str, Any],
                order: dict[str, Any] | None
        ) -> None:
            if delivery["status"] != "assigned":
                raise DeliveryNotAssignedError("Delivery is not assigned")

            if order is None:
                raise OrderNotReadyError("Order is not ready")

            check_order_transition(
                order["status"], "out_for_delivery"
            )

        return self.repository.update_status(
            delivery_id, "out_for_delivery", check
        )

    def complete(self, delivery_id: int) -> dict[str, Any]:
        """Complete a delivery and its associated order."""

        def check(
                delivery: dict[str, Any],
                order: dict[str, Any] | None
        ) -> None:
            if delivery["status"] != "out_for_delivery":
                raise DeliveryNotOutForDeliveryError(
                    "Delivery is not out for delivery"
                )

            if order is None:
                raise OrderNotReadyError("Order is not out for delivery")

            check_order_transition(order["status"], "delivered")

        return self.repository.update_status(
            delivery_id, "delivered", check
        )

    def get_for_order(
            self, account: dict[str, Any], order_id: int
    ) -> dict[str, Any]:
        """Return delivery information for an accessible order."""
        order = self.order_repository.get_by_id(order_id)

        if order is None:
            raise OrderNotFoundError(order_id)

        for field in ("customer_id", "restaurant_id"):
            value = order[field]

            if type(value) is not int or value <= 0:
                raise ValueError(f"Invalid saved {field}")

        try:
            if account["role"] == "customer":
                require_owner(account, order["customer_id"])
            else:
                require_restaurant_access(account, order["restaurant_id"])
        except (ResourceNotFoundError, PermissionDeniedError):
            raise OrderNotFoundError(order_id) from None

        delivery = self.repository.get_by_order_id(order_id)

        if delivery is None:
            raise DeliveryNotFoundError("Delivery not found")

        return Delivery.model_validate(delivery).model_dump()
