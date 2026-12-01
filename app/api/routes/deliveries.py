from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path

from app.api.dependencies import get_current_admin
from app.repositories.delivery_repo import DeliveryExistsError, DeliveryRepo
from app.schemas.delivery import Delivery
from app.services.delivery_service import DeliveryService, OrderNotReadyError
from app.services.order_service import OrderNotFoundError


router = APIRouter()


def get_delivery_service() -> DeliveryService:
    """Create the delivery service."""
    return DeliveryService(DeliveryRepo())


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
