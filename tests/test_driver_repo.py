import json
from pathlib import Path

import pytest

from app.repositories.driver_repo import DriverRepo
from app.schemas.driver import Driver


@pytest.fixture
def drivers_path(tmp_path: Path) -> Path:
    """Create a temporary driver data file."""
    path = tmp_path / "drivers.json"
    drivers = [
        {"id": 1, "name": "Sanji", "active": True},
        {"id": 2, "name": "Usopp", "active": True},
        {"id": 3, "name": "Zoro", "active": False},
    ]
    path.write_text(json.dumps(drivers), encoding="utf-8")
    return path


def test_driver_repo_get_all(drivers_path: Path) -> None:
    """Test that all drivers are retrieved."""
    repo = DriverRepo(drivers_path)

    drivers = repo.get_all()

    assert len(drivers) == 3
    assert [driver["id"] for driver in drivers] == [1, 2, 3]


def test_driver_repo_get_by_id(drivers_path: Path) -> None:
    """Test that a driver can be retrieved by ID."""
    repo = DriverRepo(drivers_path)

    assert repo.get_by_id(2) == {
        "id": 2,
        "name": "Usopp",
        "active": True,
    }


def test_driver_repo_get_inactive_driver(drivers_path: Path) -> None:
    """Test that inactive drivers can still be retrieved."""
    repo = DriverRepo(drivers_path)

    assert repo.get_by_id(3) == {
        "id": 3,
        "name": "Zoro",
        "active": False,
    }


def test_driver_repo_missing_driver(drivers_path: Path) -> None:
    """Test that a missing driver returns None."""
    repo = DriverRepo(drivers_path)

    assert repo.get_by_id(55) is None


def test_driver_repo_empty_file(tmp_path: Path) -> None:
    """Test that an empty driver list is supported."""
    path = tmp_path / "drivers.json"
    path.write_text("[]", encoding="utf-8")

    repo = DriverRepo(path)

    assert repo.get_all() == []
    assert repo.get_by_id(1) is None


def test_driver_repo_missing_file(tmp_path: Path) -> None:
    """Test that a missing driver file raises an error."""
    repo = DriverRepo(tmp_path / "missing.json")

    with pytest.raises(FileNotFoundError):
        repo.get_all()


@pytest.mark.parametrize("data", [{}, [1]])
def test_driver_repo_invalid_structure(tmp_path: Path, data) -> None:
    """Test that invalid driver data structures are rejected."""
    path = tmp_path / "drivers.json"
    path.write_text(json.dumps(data), encoding="utf-8")

    repo = DriverRepo(path)

    with pytest.raises(ValueError):
        repo.get_all()


def test_driver_repo_read_keeps_data(drivers_path: Path) -> None:
    """Test that reading drivers doesn't modify saved data."""
    repo = DriverRepo(drivers_path)
    before = drivers_path.read_bytes()

    repo.get_all()
    repo.get_by_id(1)

    assert drivers_path.read_bytes() == before


def test_driver_repo_default_path_uses_data_dir(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that the repository uses the configured data directory."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    assert DriverRepo().file_path == tmp_path / "drivers.json"


def test_seeded_drivers_are_valid() -> None:
    "Test that the seeded drivers satisfy the Driver schema."
    path = Path(__file__).resolve().parents[1] / "data" / "drivers.json"
    repo = DriverRepo(path)

    drivers = repo.get_all()

    assert drivers

    for driver in drivers:
        Driver.model_validate(driver)
