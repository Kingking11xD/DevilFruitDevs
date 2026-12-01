from typing import Any

from app.repositories.order_repo import OrderRepo


class ReportService:
    def __init__(self, repository: OrderRepo) -> None:
        self.repository = repository

    def revenue(self) -> list[dict[str, Any]]:
        totals: dict[int, dict[str, Any]] = {}
        # use the name from the earliest delivered order
        for order in sorted(self.repository.get_all(), key=lambda row: row["id"]):
            if order["status"] != "delivered":
                continue
            restaurant_id = order["restaurant_id"]
            if restaurant_id not in totals:
                totals[restaurant_id] = {
                    "restaurant_id": restaurant_id,
                    "restaurant_name": order["restaurant_name"],
                    "revenue": 0}
            totals[restaurant_id]["revenue"] += order["total"]
        return [totals[restaurant_id] for restaurant_id in sorted(totals)]

    def top_items(self) -> list[dict[str, Any]]:
        totals: dict[int, dict[str, Any]] = {}
        for order in sorted(self.repository.get_all(), key=lambda row: row["id"]):
            if order["status"] != "delivered":
                continue
            for item in order["items"]:
                item_id = item["menu_item_id"]
                if item_id not in totals:
                    totals[item_id] = {
                        "menu_item_id": item_id,
                        "name": item["name"],
                        "quantity": 0}
                totals[item_id]["quantity"] += item["quantity"]
        return sorted(totals.values(), key=lambda row: (-row["quantity"], row["menu_item_id"]))

    def order_counts(self) -> dict[str, int]:
        counts = {
            "placed": 0, "preparing": 0, "ready": 0,
            "out_for_delivery": 0, "delivered": 0, "cancelled": 0}
        for order in self.repository.get_all():
            status = order["status"]
            if status not in counts:
                raise ValueError("Unknown saved order status")
            counts[status] += 1
        return counts
