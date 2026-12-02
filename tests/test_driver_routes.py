import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_account
from app.api.routes.deliveries import get_driver_service, router
from app.repositories.driver_repo import DriverRepo
from app.services.driver_service import DriverService


ADMIN = {"id": 1, "name": "Admin", "role": "admin", "active": True}

DRIVERS = [
    {"id": 1, "name": "Driver One", "active": True},
    {"id": 2, "name": "Driver Two", "active": False},
]


@pytest.fixture
def drivers_path(tmp_path: Path) -> Path:
    """Create a temporary drivers file."""
    path = tmp_path / "drivers.json"
    path.write_text(json.dumps(DRIVERS), encoding="utf-8")
    return path


@pytest.fixture
def app(drivers_path: Path) -> Iterator[FastAPI]:
    """Create an app with isolated driver data."""
    test_app = FastAPI()
    test_app.include_router(router)
    test_app.dependency_overrides[get_driver_service] = (
        lambda: DriverService(DriverRepo(drivers_path))
    )
    yield test_app
    test_app.dependency_overrides.clear()


@pytest.fixture
def signed_in(app: FastAPI) -> TestClient:
    """Return a client signed in as an administrator."""
    app.dependency_overrides[get_current_account] = lambda: ADMIN
    return TestClient(app)


def test_list_drivers(
        signed_in: TestClient, drivers_path: Path
) -> None:
    """Test that an admin can retrieve all drivers."""
    before = drivers_path.read_bytes()

    response = signed_in.get("/drivers")

    assert response.status_code == 200
    assert response.json() == DRIVERS
    assert drivers_path.read_bytes() == before


def test_list_drivers_empty(
        signed_in: TestClient, drivers_path: Path
) -> None:
    """Test that an empty driver dataset returns an empty list."""
    drivers_path.write_text("[]", encoding="utf-8")
    before = drivers_path.read_bytes()

    response = signed_in.get("/drivers")

    assert response.status_code == 200
    assert response.json() == []
    assert drivers_path.read_bytes() == before


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer invalid-token"}],
)
def test_drivers_require_authentication(
        app: FastAPI, drivers_path: Path, headers: dict
) -> None:
    """Test that missing or invalid authentication is rejected."""
    before = drivers_path.read_bytes()

    response = TestClient(app).get("/drivers", headers=headers)

    assert response.status_code == 401
    assert drivers_path.read_bytes() == before


@pytest.mark.parametrize("role", ["customer", "restaurant_user"])
def test_drivers_reject_non_admin(
        app: FastAPI, drivers_path: Path, role: str
) -> None:
    """Test that only administrators can view drivers."""
    app.dependency_overrides[get_current_account] = (
        lambda: {**ADMIN, "role": role}
    )
    before = drivers_path.read_bytes()

    response = TestClient(app).get("/drivers")

    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator account required"
    assert drivers_path.read_bytes() == before


def test_drivers_reject_inactive_admin(
        app: FastAPI, drivers_path: Path
) -> None:
    """Test that inactive administrators cannot view drivers."""
    def inactive_account() -> dict:
        raise HTTPException(
            status_code=403, detail="Account is inactive"
        )

    app.dependency_overrides[get_current_account] = inactive_account
    before = drivers_path.read_bytes()

    response = TestClient(app).get("/drivers")

    assert response.status_code == 403
    assert response.json()["detail"] == "Account is inactive"
    assert drivers_path.read_bytes() == before


@pytest.mark.parametrize(
    "content",
    [
        None,
        "{}",
        '[{"id": 1, "name": "Driver One", "active": "yes"}]',
    ],
)
def test_drivers_storage_error(
        signed_in: TestClient,
        drivers_path: Path,
        content: str | None,
) -> None:
    """Test that storage errors return 500."""
    if content is None:
        drivers_path.unlink()
    else:
        drivers_path.write_text(content, encoding="utf-8")

    response = signed_in.get("/drivers")

    assert response.status_code == 500
    assert response.json()["detail"] == "Drivers could not be loaded"

    if content is None:
        assert not drivers_path.exists()
    else:
        assert drivers_path.read_text(encoding="utf-8") == content
