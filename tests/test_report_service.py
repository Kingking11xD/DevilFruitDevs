import json
from pathlib import Path

import pytest

from app.repositories.order_repo import OrderRepo
from app.services.report_service import ReportService


def order(order_id: int, status: str = "delivered", restaurant_id: int = 1,
          item_id: int = 1, quantity: int = 2, price: int = 1250,
          restaurant_name: str = "Original restaurant", name: str = "Original burger") -> dict:
    return {
        "id": order_id, "customer_id": 1, "customer_name": "Customer",
        "restaurant_id": restaurant_id, "restaurant_name": restaurant_name,
        "source_cart_id": order_id, "status": status,
        "created_at": "2026-11-29T12:00:00Z", "delivery_address": "123 Test Street",
        "items": [{"menu_item_id": item_id, "name": name, "quantity": quantity,
                   "unit_price": price, "line_total": price * quantity}],
        "subtotal": price * quantity, "total": price * quantity}


def service_for(path: Path, orders: list[dict]) -> ReportService:
    path.write_text(json.dumps({"carts": [], "orders": orders}), encoding="utf-8")
    return ReportService(OrderRepo(path))


def test_revenue_uses_delivered_totals_and_sorts_restaurants(tmp_path: Path) -> None:
    service = service_for(tmp_path / "shopping.json", [
        order(3, restaurant_id=2, price=600),
        order(2, quantity=3, price=500, restaurant_name="Renamed restaurant"),
        order(1, price=400),
        *[order(10 + i, status=status, price=9999) for i, status in enumerate([
            "placed", "preparing", "ready", "out_for_delivery", "cancelled"])]])

    assert service.revenue() == [
        {"restaurant_id": 1, "restaurant_name": "Original restaurant", "revenue": 2300},
        {"restaurant_id": 2, "restaurant_name": "Original restaurant", "revenue": 1200}]


def test_top_items_sums_units_and_breaks_ties_by_id(tmp_path: Path) -> None:
    service = service_for(tmp_path / "shopping.json", [
        order(5, item_id=3, quantity=6),
        order(4, item_id=2, quantity=5),
        order(3, item_id=1, quantity=3, name="Renamed burger"),
        order(2, item_id=1, quantity=2),
        order(1, "cancelled", quantity=100, name="Cancelled name"),
        *[order(10 + i, status=status, quantity=100) for i, status in enumerate([
            "placed", "preparing", "ready", "out_for_delivery"])]])

    assert service.top_items() == [
        {"menu_item_id": 3, "name": "Original burger", "quantity": 6},
        {"menu_item_id": 1, "name": "Original burger", "quantity": 5},
        {"menu_item_id": 2, "name": "Original burger", "quantity": 5}]


def test_reports_use_snapshot_names_prices_and_all_items(tmp_path: Path) -> None:
    saved = order(2)
    saved["items"].append({
        "menu_item_id": 2, "name": "Fries", "quantity": 3,
        "unit_price": 100, "line_total": 300})
    saved["subtotal"] = saved["total"] = 2800
    service = service_for(tmp_path / "shopping.json", [
        order(1, "placed", restaurant_name="Earlier uncompleted name"), saved])
    # live menu changes should not affect saved orders
    (tmp_path / "restaurants.json").write_text(json.dumps([
        {"id": 1, "name": "New restaurant", "active": False}]), encoding="utf-8")
    (tmp_path / "menu_items.json").write_text(json.dumps([
        {"id": 1, "name": "New burger", "price": 9999, "active": False}]), encoding="utf-8")

    assert service.revenue() == [
        {"restaurant_id": 1, "restaurant_name": "Original restaurant", "revenue": 2800}]
    assert service.top_items() == [
        {"menu_item_id": 2, "name": "Fries", "quantity": 3},
        {"menu_item_id": 1, "name": "Original burger", "quantity": 2}]


def test_order_counts_include_every_status(tmp_path: Path) -> None:
    statuses = ["placed", "preparing", "ready", "out_for_delivery", "delivered", "cancelled"]
    service = service_for(tmp_path / "shopping.json", [
        *[order(i + 1, status) for i, status in enumerate(statuses)], order(7, "delivered")])
    assert service.order_counts() == {
        "placed": 1, "preparing": 1, "ready": 1, "out_for_delivery": 1,
        "delivered": 2, "cancelled": 1}


def test_empty_reports(tmp_path: Path) -> None:
    service = service_for(tmp_path / "shopping.json", [])
    assert service.revenue() == []
    assert service.top_items() == []
    assert service.order_counts() == {
        "placed": 0, "preparing": 0, "ready": 0,
        "out_for_delivery": 0, "delivered": 0, "cancelled": 0}


def test_reports_preserve_shopping_file_and_refresh_on_next_read(tmp_path: Path) -> None:
    path = tmp_path / "shopping.json"
    service = service_for(path, [order(1, "ready")])
    before = path.read_bytes()
    modified = path.stat().st_mtime_ns
    assert service.revenue() == []
    assert service.top_items() == []
    assert service.order_counts()["ready"] == 1
    assert path.read_bytes() == before
    assert path.stat().st_mtime_ns == modified

    # complete the order and read the reports again
    service_for(path, [order(1, "delivered")])
    completed = path.read_bytes()
    assert service.revenue()[0]["revenue"] == 2500
    assert service.top_items()[0]["quantity"] == 2
    assert service.order_counts()["delivered"] == 1
    assert path.read_bytes() == completed


def test_unknown_status_is_not_silently_dropped(tmp_path: Path) -> None:
    service = service_for(tmp_path / "shopping.json", [order(1, "unknown")])
    with pytest.raises(ValueError, match="Unknown saved order status"):
        service.order_counts()
