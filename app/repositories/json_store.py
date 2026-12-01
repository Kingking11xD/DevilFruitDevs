import json
import os
from contextlib import contextmanager
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock, get_ident
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]

_storage_lock = Lock() # All JSON reads and updates take turns using this lock
_lock_owner: int | None = None

@contextmanager
def _locked() -> Iterator[None]:
    """Hold the storage lock, failing fast instead of deadlocking on nested use."""
    global _lock_owner
    if _lock_owner == get_ident():
        raise RuntimeError(
            "Storage lock is already held; don't call storage helpers or "
            "repository methods inside a change function"
        )
    with _storage_lock:
        _lock_owner = get_ident()
        try:
            yield
        finally:
            _lock_owner = None

def data_path(filename: str) -> Path:
    folder = Path(os.environ.get("DATA_DIR", "data"))
    if not folder.is_absolute():
        folder = PROJECT_ROOT / folder
    return folder / filename


def _read(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as file:
        records = json.load(file)

    if not isinstance(records, list):
        raise ValueError("Expected a JSON list of records")

    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Each record must be a JSON object")

    return records

def _read_shopping(path: Path) -> dict[str, list[dict]]:
    """Read and validates the shared shopping JSON file."""
    with path.open("r", encoding="utf-8") as file:
        shopping = json.load(file)

    if not isinstance(shopping, dict):
        raise ValueError("Expected a JSON shopping object")

    if set(shopping) not in (
        {"carts", "orders"},
        {"carts", "orders", "deliveries"},
    ):
        raise ValueError("Expected carts, orders, and optional deliveries in shopping data")

    shopping.setdefault("deliveries", [])

    for records in shopping.values():
        if not isinstance(records, list):
            raise ValueError("Expected a JSON list of records")

        for record in records:
            if not isinstance(record, dict):
                raise ValueError("Each record must be a JSON object")

    return shopping


def _save(
        path: Path, records: list[dict] | dict[str, list[dict]]
) -> None:
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(records, file, ensure_ascii=False, indent=2)
            file.write("\n")

        os.replace(temporary_path, path) # Close the temp file before replacing the original
    finally:
        if temporary_path is not None: # Remove the temp file if saving failed
            temporary_path.unlink(missing_ok=True)


def read_records(path: str | Path) -> list[dict]:
    path = Path(path).resolve()
    with _locked():
        return _read(path)

def read_shopping(path: str | Path) -> dict[str, list[dict]]:
    """Safely read and return shopping data."""
    path = Path(path).resolve()

    with _locked():
        return _read_shopping(path)

def update_records(
    path: str | Path,
    change: Callable[[list[dict]], Any],
) -> Any:
    """Run a repository's change function and save before returning its result."""
    path = Path(path).resolve()

    with _locked():
        records = _read(path)
        result = change(records) # The repository changes this list while the storage lock is held
        _save(path, records)
        return result

def update_shopping(
        path: str | Path,
        change: Callable[[dict[str, list[dict]]], Any],
) -> Any:
    """Safely update and save shopping data."""
    path = Path(path).resolve()

    with _locked():
        shopping = _read_shopping(path)
        result = change(shopping)
        _save(path, shopping)
        return result


def run_checkout_transaction(
        shopping_path: str | Path,
        reference_paths: Mapping[str, str | Path],
        change: Callable[[dict[str, list[dict]], dict[str, list[dict]]], Any],
) -> Any:
    """Read related data, run a checkout change and save shopping data atomically."""
    shopping_path = Path(shopping_path).resolve()
    resolved_paths = {name: Path(path).resolve() for name, path in reference_paths.items()}

    with _locked():
        references = {name: _read(path) for name, path in resolved_paths.items()}
        shopping = _read_shopping(shopping_path)
        result = change(shopping, references)
        _save(shopping_path, shopping)  # Order and closed cart are written in one replacement
        return result
