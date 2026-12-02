from typing import Annotated, Any
from fastapi import APIRouter, Depends, HTTPException, Path
from app.api.dependencies import (
    get_current_customer, get_current_customer_or_admin, get_current_manager)
from app.repositories.order_repo import OrderRepo
from app.schemas.order import Order, OrderStatusUpdate
from app.services.order_lifecycle import InvalidOrderTransitionError
from app.services.order_service import OrderNotFoundError, OrderService

router = APIRouter()

AUTH_ERRORS = {
    401: {"description": "Authentication required or invalid"},
    403: {"description": "Account is inactive or is not a customer account"},
    500: {"description": "Orders could not be loaded"},
}

def get_order_service() -> OrderService:
    """Create the order service. Tests replace this with isolated data."""
    return OrderService(OrderRepo())


@router.get(
    "/orders",
    response_model=list[Order],
    summary="View my order history",
    description="Return the signed-in customer's orders, newest first. "
    "A customer with no orders gets an empty list.",
    responses=AUTH_ERRORS,
)
def list_my_orders(
        account: Annotated[dict[str, Any], Depends(get_current_customer)],
        service: Annotated[OrderService, Depends(get_order_service)]) -> list[dict[str, Any]]:
    try:
        return service.list_for_customer(account["id"])
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=500, detail="Orders could not be loaded") from error


@router.get(
    "/orders/{order_id}",
    response_model=Order,
    summary="View one of my orders",
    description="Return one of the signed-in customer's orders with the item, price "
    "and address details saved at checkout.",
    responses={
        **AUTH_ERRORS,
        404: {"description": "Order not found (or it belongs to another customer)"},
    },
)
def get_my_order(
        order_id: int,
        account: Annotated[dict[str, Any], Depends(get_current_customer)],
        service: Annotated[OrderService, Depends(get_order_service)]) -> dict[str, Any]:
    try:
        return service.get_for_customer(account["id"], order_id)
    except OrderNotFoundError as error:
        raise HTTPException(status_code=404, detail="Order not found") from error
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=500, detail="Orders could not be loaded") from error

MANAGER_ERRORS = {
    401: {"description": "Authentication required or invalid"},
    403: {"description": "Account is inactive or is not restaurant staff or an administrator"},
}

@router.get(
    "/management/orders",
    response_model=list[Order],
    summary="View the order management queue",
    description="Return the orders the signed-in account can manage, oldest first. "
    "Admins see every order; restaurant staff see orders for their assigned "
    "restaurants. Staff with no matching orders get an empty list.",
    responses={**MANAGER_ERRORS, 500: {"description": "Orders could not be loaded"}},
)
def list_managed_orders(
        account: Annotated[dict[str, Any], Depends(get_current_manager)],
        service: Annotated[OrderService, Depends(get_order_service)]) -> list[dict[str, Any]]:
    try:
        return service.list_for_manager(account)
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=500, detail="Orders could not be loaded") from error

@router.patch(
    "/orders/{order_id}/status",
    response_model=Order,
    summary="Move an order to preparing or ready",
    responses={
        **MANAGER_ERRORS,
        404: {"description": "Order not found (or belongs to a restaurant you don't manage)"},
        409: {"description": "The order can't move to that status from its current status"},
        422: {"description": "Invalid order ID or status (only preparing or ready)"},
        500: {"description": "Order status could not be saved"},
    },
)
def update_order_status(
        order_id: Annotated[int, Path(gt=0)],
        update: OrderStatusUpdate,
        account: Annotated[dict[str, Any], Depends(get_current_manager)],
        service: Annotated[OrderService, Depends(get_order_service)]) -> dict[str, Any]:
    try:
        return service.update_status_as_manager(account, order_id, update.status)
    except OrderNotFoundError as error:
        raise HTTPException(status_code=404, detail="Order not found") from error
    except InvalidOrderTransitionError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=500, detail="Order status could not be saved") from error

@router.post(
    "/orders/{order_id}/cancel",
    response_model=Order,
    summary="Cancel a placed order",
    description="The customer who placed the order, or an admin, cancels it while it is "
    "still placed. Cancelled orders stay in order history with their saved details "
    "and are not counted in revenue or top-item reports.",
    responses={
        401: {"description": "Authentication required or invalid"},
        403: {"description": "Account is inactive or is restaurant staff"},
        404: {"description": "Order not found (or it belongs to another customer)"},
        409: {"description": "The order is no longer placed and can't be cancelled"},
        422: {"description": "Invalid order ID"},
        500: {"description": "Order could not be cancelled"},
    },
)
def cancel_order(
        order_id: Annotated[int, Path(gt=0)],
        account: Annotated[dict[str, Any], Depends(get_current_customer_or_admin)],
        service: Annotated[OrderService, Depends(get_order_service)]) -> dict[str, Any]:
    try:
        return service.cancel(account, order_id)
    except OrderNotFoundError as error:
        raise HTTPException(status_code=404, detail="Order not found") from error
    except InvalidOrderTransitionError as error:
        raise HTTPException(
            status_code=409, detail="Only placed orders can be cancelled") from error
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=500, detail="Order could not be cancelled") from error