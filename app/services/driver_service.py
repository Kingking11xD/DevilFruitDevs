from app.repositories.driver_repo import DriverRepo
from app.schemas.driver import Driver


class DriverService:
    def __init__(self, repository: DriverRepo) -> None:
        self.repository = repository

    def list_drivers(self) -> list[Driver]:
        """Return all drivers."""
        return [
            Driver.model_validate(record)
            for record in self.repository.get_all()
        ]
