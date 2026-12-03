import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import dependencies
from app.services import token_service
from main import app


REPORT_URLS = ["/reports/revenue", "/reports/top-items", "/reports/order-counts"]


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    paths = {name: tmp_path / f"{name}.json" for name in ["accounts", "shopping"]}
    paths["accounts"].write_text(json.dumps([{
        "id": 1, "name": "Admin", "role": "admin", "active": True}]), encoding="utf-8")
    paths["shopping"].write_text(json.dumps({"carts": [], "orders": [{
        "id": 1, "customer_id": 2, "customer_name": "Customer",
        "restaurant_id": 1, "restaurant_name": "Saved restaurant", "source_cart_id": 1,
        "status": "delivered", "created_at": "2026-11-29T12:00:00Z",
        "delivery_address": "123 Test Street",
        "items": [{"menu_item_id": 3, "name": "Saved burger", "quantity": 2,
                   "unit_price": 1250, "line_total": 2500}],
        "subtotal": 2500, "total": 2500}]}), encoding="utf-8")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(dependencies.repository, "file_path", paths["accounts"])
    monkeypatch.setattr(token_service, "sessions", {})
    return paths


@pytest.fixture
def client(files: dict[str, Path]):
    with TestClient(app) as test_client:
        token = token_service.create_access_token(1)
        test_client.headers["Authorization"] = f"Bearer {token}"
        yield test_client


def test_admin_can_read_all_reports(client: TestClient, files: dict[str, Path]) -> None:
    before = {name: path.read_bytes() for name, path in files.items()}
    expected = [
        [{"restaurant_id": 1, "restaurant_name": "Saved restaurant", "revenue": 2500}],
        [{"menu_item_id": 3, "name": "Saved burger", "quantity": 2}],
        {"placed": 0, "preparing": 0, "ready": 0, "out_for_delivery": 0,
         "delivered": 1, "cancelled": 0}]
    for url, body in zip(REPORT_URLS, expected):
        response = client.get(url)
        assert response.status_code == 200
        assert response.json() == body
    assert {name: path.read_bytes() for name, path in files.items()} == before


def test_reports_require_sign_in(client: TestClient, files: dict[str, Path]) -> None:
    del client.headers["Authorization"]
    # authentication should run before reading report data
    files["shopping"].unlink()
    for url in REPORT_URLS:
        response = client.get(url)
        assert response.status_code == 401, url
        assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("role,active", [
    ("customer", True), ("restaurant_user", True), ("admin", False)])
def test_reports_enforce_current_account_access(
        client: TestClient, files: dict[str, Path], role: str, active: bool) -> None:
    # reuse the token after changing the account
    files["accounts"].write_text(json.dumps([{
        "id": 1, "name": "Account", "role": role, "active": active,
        "managed_restaurant_ids": [1]}]), encoding="utf-8")
    before = files["shopping"].read_bytes()
    for url in REPORT_URLS:
        assert client.get(url).status_code == 403, url
    assert files["shopping"].read_bytes() == before


@pytest.mark.parametrize("problem", ["missing", "invalid_order"])
def test_storage_errors_return_500_without_replacing_data(
        client: TestClient, files: dict[str, Path], problem: str) -> None:
    path = files["shopping"]
    if problem == "missing":
        path.unlink()
    else:
        path.write_text('{"carts": [], "orders": [{}]}', encoding="utf-8")
    before = path.read_bytes() if path.exists() else None

    for url in REPORT_URLS:
        response = client.get(url)
        assert response.status_code == 500, url
        assert response.json() == {"detail": "Reports could not be loaded"}
    assert (path.read_bytes() if path.exists() else None) == before


def test_completed_delivery_appears_in_reports(
        client, files
) -> None:
    """Test that completing a delivery updates admin reports."""
    shopping = json.loads(
        files["shopping"].read_text(encoding="utf-8")
    )

    shopping["orders"][0]["status"] = "out_for_delivery"
    shopping["deliveries"] = [{
        "id": 1,
        "order_id": 1,
        "driver_id": 1,
        "status": "out_for_delivery"
    }]

    files["shopping"].write_text(
        json.dumps(shopping), encoding="utf-8"
    )

    response = client.get("/reports/revenue")
    assert response.status_code == 200
    assert response.json() == []

    response = client.get("/reports/top-items")
    assert response.status_code == 200
    assert response.json() == []

    response = client.patch(
        "/deliveries/1/status",
        json={"status": "delivered"}
    )
    assert response.status_code == 200

    expected = [
        [{
            "restaurant_id": 1,
            "restaurant_name": "Saved restaurant",
            "revenue": 2500
        }],
        [{
            "menu_item_id": 3,
            "name": "Saved burger",
            "quantity": 2
        }],
        {
            "placed": 0,
            "preparing": 0,
            "ready": 0,
            "out_for_delivery": 0,
            "delivered": 1,
            "cancelled": 0
        }
    ]

    for url, result in zip(REPORT_URLS, expected):
        response = client.get(url)
        assert response.status_code == 200
        assert response.json() == result
