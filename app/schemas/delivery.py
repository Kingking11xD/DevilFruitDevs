from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


DeliveryStatus = Literal[
    "pending",
    "assigned",
    "out_for_delivery",
    "delivered",
]


class Delivery(BaseModel):
    """Represent a delivery associated with an order."""
    id: int = Field(strict=True, gt=0)
    order_id: int = Field(strict=True, gt=0)
    driver_id: int | None = Field(strict=True, gt=0)
    status: DeliveryStatus

    @model_validator(mode="after")
    def check_driver(self) -> "Delivery":
        """Validate the driver assignment based on delivery status."""
        if self.status == "pending" and self.driver_id is not None:
            raise ValueError("Pending delivery must not have a driver")

        if self.status != "pending" and self.driver_id is None:
            raise ValueError("Delivery must have an assigned driver")

        return self


class DriverAssignment(BaseModel):
    """Request to assign a driver to a delivery."""

    model_config = ConfigDict(extra="forbid")

    driver_id: int = Field(strict=True, gt=0)


class DeliveryStatusUpdate(BaseModel):
    """Request to update a delivery's status."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["out_for_delivery", "delivered"]
