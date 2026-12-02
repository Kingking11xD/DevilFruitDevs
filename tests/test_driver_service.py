from unittest.mock import Mock

import pytest

from app.repositories.driver_repo import DriverRepo
from app.schemas.driver import Driver
from app.services.driver_service import DriverService


@pytest.fixture
def repository():
    return Mock(spec=DriverRepo)


@pytest.fixture
def service(repository):
    return DriverService(repository)


def test_list_drivers(service, repository):
    repository.get_all.return_value = [
        {"id": 1, "name": "Driver One", "active": True},
        {"id": 2, "name": "Driver Two", "active": False},
    ]

    result = service.list_drivers()

    assert result == [
        Driver(id=1, name="Driver One", active=True),
        Driver(id=2, name="Driver Two", active=False),
    ]


def test_list_drivers_empty(service, repository):
    repository.get_all.return_value = []

    assert service.list_drivers() == []


def test_list_drivers_invalid_record(service, repository):
    repository.get_all.return_value = [
        {"id": 1, "name": "Driver One", "active": "yes"},
    ]

    with pytest.raises(ValueError):
        service.list_drivers()


def test_list_drivers_storage_failure(service, repository):
    repository.get_all.side_effect = FileNotFoundError()

    with pytest.raises(OSError):
        service.list_drivers()
        