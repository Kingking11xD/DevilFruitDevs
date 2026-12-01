from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_current_admin
from app.repositories.order_repo import OrderRepo
from app.schemas.report import OrderCounts, RestaurantRevenue, TopItem
from app.services.report_service import ReportService


router = APIRouter(
    prefix="/reports", tags=["Reports"], dependencies=[Depends(get_current_admin)],
    responses={
        401: {"description": "Authentication required or invalid"},
        403: {"description": "Account is inactive or is not an admin"},
        500: {"description": "Reports could not be loaded"}})


def get_report_service() -> ReportService:
    return ReportService(OrderRepo())


@router.get(
    "/revenue", response_model=list[RestaurantRevenue],
    summary="View restaurant revenue",
    description="Admin only. Sum saved totals from delivered orders in whole Berries, "
    "grouped and sorted by restaurant ID. Use the name from the earliest delivered "
    "order ID in each group. Return an empty list when there are no delivered orders.")
def revenue(
        service: Annotated[ReportService, Depends(get_report_service)]) -> list[dict[str, Any]]:
    try:
        return service.revenue()
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=500, detail="Reports could not be loaded") from error


@router.get(
    "/top-items", response_model=list[TopItem],
    summary="View top items from delivered orders",
    description="Admin only. Sum saved quantities by menu item ID from delivered orders. "
    "Sort by quantity descending, then item ID ascending. Use the name from the earliest "
    "delivered order ID containing that item. Return an empty list when there are no "
    "delivered orders.")
def top_items(
        service: Annotated[ReportService, Depends(get_report_service)]) -> list[dict[str, Any]]:
    try:
        return service.top_items()
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=500, detail="Reports could not be loaded") from error


@router.get(
    "/order-counts", response_model=OrderCounts,
    summary="View order counts by status",
    description="Admin only. Count all saved orders, including cancelled orders. "
    "Return all six lifecycle statuses with zero for unused statuses.")
def order_counts(
        service: Annotated[ReportService, Depends(get_report_service)]) -> dict[str, int]:
    try:
        return service.order_counts()
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=500, detail="Reports could not be loaded") from error
