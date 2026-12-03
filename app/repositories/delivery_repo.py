from collections.abc import Callable
from pathlib import Path
from typing import Any

from app. repositories.json_store import data_path, read_shopping, update_shopping
from app. schemas. delivery import Delivery
from app.schemas.order import Order


class DeliveryExistsError(Exception):
    """A delivery already exists for the order."""


class DeliveryNotFoundError(Exception):
    """The requested delivery does not exist."""


class DeliveryRepo:
    """Manage deliveries stored in the shared shopping JSON file."""
    def __init__(self, file_path: str | Path | None = None) -> None:
        self.file_path = (
            Path(file_path) if file_path is not None else data_path("shopping.json")
        )

    def get_all(self) -> list[dict[str, Any]]:
        """Return all deliveries."""
        shopping = read_shopping(self.file_path)
        return shopping["deliveries"]

    def get_by_id(self, delivery_id: int) -> dict[str, Any] | None:
        """Return a delivery by ID, or None if not found."""
        for delivery in self.get_all():
            if delivery["id"] == delivery_id:
                return delivery

        return None

    def get_by_order_id(self, order_id: int) -> dict[str, Any] | None:
        """Return a delivery associated with an order."""
        for delivery in self.get_all():
            if delivery["order_id"] == order_id:
                return delivery

        return None

    def create(
            self, order_id: int,
            check_order: Callable[[dict[str, Any] | None], None] | None = None
    ) -> dict[str, Any]:
        """Create a pending delivery with optional order validation.

        The check_order callback runs inside the storage lock.
        It should raise an exception if the order is ineligible and
        must not call repository or storage methods that acquire the lock.
        """
        def add(shopping: dict[str, Any]) -> dict[str, Any]:
            deliveries = shopping["deliveries"]

            new_id = max((delivery["id"] for delivery in deliveries), default=0) + 1

            delivery = Delivery(
                id=new_id,
                order_id=order_id,
                driver_id=None,
                status="pending",
            ).model_dump()

            if check_order is not None:
                order = next(
                    (order for order in shopping["orders"]
                        if order["id"] == order_id),
                    None,
                )
                check_order(order)

            for existing in deliveries:
                if existing["order_id"] == delivery["order_id"]:
                    raise DeliveryExistsError("Delivery already exists for this order")

            deliveries.append(delivery)
            return delivery

        return update_shopping(self.file_path, add)

    def assign_driver(
            self, delivery_id: int, driver_id: int,
            check: Callable[[dict[str, Any], dict[str, Any] | None], None]
    ) -> dict[str, Any]:
        """Assign a driver after validating the delivery and order."""

        def assign(shopping: dict[str, Any]) -> dict[str, Any]:
            for index, delivery in enumerate(shopping["deliveries"]):
                if delivery["id"] == delivery_id:
                    order = next(
                        (order for order in shopping["orders"]
                            if order["id"] == delivery["order_id"]),
                        None,
                    )

                    check(delivery, order)

                    updated = Delivery.model_validate({
                        **delivery,
                        "driver_id": driver_id,
                        "status": "assigned",
                    }).model_dump()

                    shopping["deliveries"][index] = updated
                    return updated

            raise DeliveryNotFoundError("Delivery not found")

        return update_shopping(self.file_path, assign)


    def update_status(
            self, delivery_id: int, new_status: str,
            check: Callable[[dict[str, Any], dict[str, Any] | None], None]
    ) -> dict[str, Any]:
        """Update the delivery and order statuses atomically."""

        def change(shopping: dict[str, Any]) -> dict[str, Any]:
            for delivery in shopping["deliveries"]:
                if delivery.get("id") != delivery_id:
                    continue

                Delivery.model_validate(delivery)

                order = next(
                    (order for order in shopping["orders"]
                        if order.get("id") == delivery["order_id"]),
                    None,
                )

                if order is not None:
                    if type(order.get("id")) is not int or order["id"] <= 0:
                        raise ValueError("Invalid saved order ID")

                    Order.model_validate(order)

                check(delivery, order)

                if order is None:
                    raise ValueError("Associated order not found")

                Delivery.model_validate({
                    **delivery,
                    "status": new_status,
                })

                Order.model_validate({
                    **order,
                    "status": new_status,
                })

                delivery["status"] = new_status
                order["status"] = new_status

                return dict(delivery)

            raise DeliveryNotFoundError("Delivery not found")

        return update_shopping(self.file_path, change)
