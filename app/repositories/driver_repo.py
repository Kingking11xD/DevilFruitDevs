from pathlib import Path
from typing import Any

from app.repositories.json_store import data_path, read_records


class DriverRepo:
    """Read seeded driver records."""
    def __init__(self, file_path: str | Path | None = None) -> None:
        self.file_path = (
            Path(file_path)
            if file_path is not None
            else data_path("drivers.json")
        )

    def get_all(self) -> list[dict[str, Any]]:
        """Return all drivers."""
        return read_records(self.file_path)

    def get_by_id(self, driver_id: int) -> dict[str, Any] | None:
        """Return a driver by ID, or None if not found."""
        for driver in self.get_all():
            if driver["id"] == driver_id:
                return driver

        return None
