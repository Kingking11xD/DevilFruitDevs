import pytest
from pydantic import ValidationError

from app.schemas.driver import Driver


@pytest.mark.parametrize("active", [True, False])
def test_valid_driver(active: bool) -> None:
    """Test valid active and inactive drivers."""
    driver = Driver(
        id=1,
        name="Driver One",
        active=active,
    )

    assert driver.id == 1
    assert driver.name == "Driver One"
    assert driver.active == active


@pytest.mark.parametrize(
    "field, value",
    [
        ("id", 0),
        ("id", -1),
        ("id", "1"),
        ("id", True),
        ("name", ""),
        ("name", "a" * 101),
        ("active", None),
        ("active", "invalid"),
        ("active", "true"),
        ("active", "yes"),
        ("active", 1),
    ],
)
def test_invalid_driver_fields(field: str, value) -> None:
    """Test that invalid driver fields are rejected."""
    data = {
        "id": 1,
        "name": "Driver One",
        "active": True,
    }
    data[field] = value

    with pytest.raises(ValidationError):
        Driver(**data)


@pytest.mark.parametrize("field", ["id", "name", "active"])
def test_missing_driver_fields(field: str) -> None:
    """Test that all driver fields are required."""
    data = {
        "id": 1,
        "name": "Driver One",
        "active": True,
    }
    del data[field]

    with pytest.raises(ValidationError):
        Driver(**data)
