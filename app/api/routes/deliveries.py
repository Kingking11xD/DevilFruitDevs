from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path

from app.api.dependencies import get_current_account, get_current_admin
from app.repositories.delivery_repo import (
    DeliveryExistsError,
    DeliveryNotFoundError,
    DeliveryRepo,
)
from app.repositories.driver_repo import DriverRepo
from app.schemas.driver import Driver
from app.schemas.delivery import (
    Delivery,
    DeliveryStatusUpdate,
    DriverAssignment,
)
from app.services.delivery_service import (
    DeliveryService,
    DeliveryNotAssignedError,
    DeliveryNotOutForDeliveryError,
    DeliveryNotPendingError,
    DriverInactiveError,
    DriverNotFoundError,
    OrderNotReadyError,
)
from app.services.order_service import OrderNotFoundError
from app.services.driver_service import DriverService
from app.services.order_lifecycle import InvalidOrderTransitionError


router = APIRouter()


def get_delivery_service() -> DeliveryService:
    """Create the delivery service."""
    return DeliveryService(DeliveryRepo(), DriverRepo())


def get_driver_service() -> DriverService:
    """Create the driver service."""
    return DriverService(DriverRepo())


@router.post(
    "/orders/{order_id}/delivery",
    response_model=Delivery,
    status_code=201,
    summary="Create a delivery for an order",
    description="Create a pending delivery for a ready order. "
    "Only active administrators can create deliveries. "
    "The order remains ready and no driver is assigned.",
    responses={
        401: {"description": "Authentication required or invalid"},
        403: {"description": "Account is inactive or is not an administrator"},
        404: {"description": "Order not found"},
        409: {"description": "Order is not ready or delivery already exists"},
        422: {"description": "Invalid order ID"},
        500: {"description": "Delivery could not be saved"},
    },
)
def create_delivery(
        order_id: Annotated[int, Path(gt=0)],
        account: Annotated[dict[str, Any], Depends(get_current_admin)],
        service: Annotated[DeliveryService, Depends(get_delivery_service)],
) -> dict[str, Any]:
    """Create a delivery for an eligible order."""
    try:
        return service.create_for_order(order_id)
    except OrderNotFoundError as error:
        raise HTTPException(
            status_code=404, detail="Order not found") from error
    except OrderNotReadyError as error:
        raise HTTPException(
            status_code=409, detail="Order is not ready") from error
    except DeliveryExistsError as error:
        raise HTTPException(
            status_code=409, detail="Delivery already exists for this order") from error
    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=500, detail="Delivery could not be saved") from error


@router.get(
    "/drivers",
    response_model=list[Driver],
    status_code=200,
    summary="List drivers",
    description="List all seeded drivers and their active status. "
    "Only active administrators can view drivers. "
    "Only active drivers are eligible for assignment.",
    responses={
        401: {"description": "Authentication required or invalid"},
        403: {"description": "Account is inactive or is not an administrator"},
        500: {"description": "Drivers could not be loaded"},
    },
)
def list_drivers(
        account: Annotated[dict[str, Any], Depends(get_current_admin)],
        service: Annotated[DriverService, Depends(get_driver_service)],
) -> list[Driver]:
    """Return all drivers."""
    try:
        return service.list_drivers()
    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=500, detail="Drivers could not be loaded") from error


@router.patch(
    "/deliveries/{delivery_id}/driver",
    response_model=Delivery,
    status_code=200,
    summary="Assign a driver to a delivery",
    description="Assign an active driver to a pending delivery. "
    "Only active administrators can assign drivers. "
    "The associated order must be ready and remains ready.",
    responses={
        401: {"description": "Authentication required or invalid"},
        403: {"description": "Account is inactive or is not an administrator"},
        404: {"description": "Delivery or driver not found"},
        409: {"description": "Delivery, driver or order is not eligible"},
        422: {"description": "Invalid delivery ID or request data"},
        500: {"description": "Driver assignment could not be saved"},
    },
)
def assign_driver(
        delivery_id: Annotated[int, Path(gt=0)],
        assignment: DriverAssignment,
        account: Annotated[dict[str, Any], Depends(get_current_admin)],
        service: Annotated[DeliveryService, Depends(get_delivery_service)],
) -> dict[str, Any]:
    """Assign a driver to an eligible delivery."""
    try:
        return service.assign_driver(delivery_id, assignment.driver_id)
    except (DeliveryNotFoundError, DriverNotFoundError) as error:
        raise HTTPException(
            status_code=404, detail=str(error)) from error
    except (
        DriverInactiveError,
        DeliveryNotPendingError,
        OrderNotReadyError,
    ) as error:
        raise HTTPException(
            status_code=409, detail=str(error)) from error
    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=500,
            detail="Driver assignment could not be saved") from error


@router.get(
    "/orders/{order_id}/delivery",
    response_model=Delivery,
    status_code=200,
    summary="Retrieve delivery information",
    description="Return delivery information for an order. "
    "Accessible to the owning customer, assigned restaurant staff "
    "or an active administrator. "
    "Delivery information remains available after completion.",
    responses={
        401: {"description": "Authentication required or invalid"},
        403: {"description": "Account is inactive"},
        404: {"description": "Order is missing or inaccessible, or delivery not found"},
        422: {"description": "Invalid order ID"},
        500: {"description": "Delivery could not be loaded"},
    },
)
def get_delivery(
        order_id: Annotated[int, Path(gt=0)],
        account: Annotated[dict[str, Any], Depends(get_current_account)],
        service: Annotated[DeliveryService, Depends(get_delivery_service)],
) -> dict[str, Any]:
    """Return delivery information for an accessible order."""
    try:
        return service.get_for_order(account, order_id)
    except OrderNotFoundError as error:
        raise HTTPException(
            status_code=404, detail="Order not found") from error
    except DeliveryNotFoundError as error:
        raise HTTPException(
            status_code=404, detail="Delivery not found") from error
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(
            status_code=500, detail="Delivery could not be loaded") from error


@router.patch(
    "/deliveries/{delivery_id}/status",
    response_model=Delivery,
    status_code=200,
    summary="Dispatch or complete a delivery",
    description=(
        "Dispatch an assigned delivery for a ready order or complete "
        "an out-for-delivery delivery and order. Both statuses are "
        "updated atomically. Only active administrators can update "
        "delivery statuses."
    ),
    responses={
        401: {"description": "Authentication required or invalid"},
        403: {"description": "Administrator account required or account inactive"},
        404: {"description": "Delivery not found"},
        409: {"description": "Delivery or order is not eligible for the status update"},
        422: {"description": "Invalid delivery ID or request body"},
        500: {"description": "Delivery status could not be saved"},
    },
)
def update_delivery_status(
        delivery_id: Annotated[int, Path(gt=0)],
        update: DeliveryStatusUpdate,
        account: Annotated[dict[str, Any], Depends(get_current_admin)],
        service: Annotated[DeliveryService, Depends(get_delivery_service)],
) -> dict[str, Any]:
    """Dispatch or complete an eligible delivery."""
    try:
        if update.status == "out_for_delivery":
            return service.dispatch(delivery_id)

        return service.complete(delivery_id)
    except DeliveryNotFoundError as error:
        raise HTTPException(
            status_code=404, detail=str(error)) from error
    except (
        DeliveryNotAssignedError,
        DeliveryNotOutForDeliveryError,
        OrderNotReadyError,
        InvalidOrderTransitionError,
    ) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=500,
            detail="Delivery status could not be saved") from error
