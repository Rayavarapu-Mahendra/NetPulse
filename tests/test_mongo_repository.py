from datetime import datetime, timezone

import pytest
from pymongo.errors import DuplicateKeyError

from app.db.collections import (
    alert_from_document,
    alert_to_document,
    device_from_document,
    device_to_document,
    ensure_indexes,
)
from app.models import AlertResponse, DeviceCreate
from app.repositories.mongo_device_repository import MongoDeviceRepository
from app.services.device_service import DeviceAlreadyExistsError


class RecordingCollection:
    def __init__(self) -> None:
        self.indexes: list[tuple[list[tuple[str, int]], dict[str, object]]] = []

    def create_index(
        self, keys: list[tuple[str, int]], **options: object
    ) -> None:
        self.indexes.append((keys, options))


class RecordingDatabase:
    def __init__(self) -> None:
        self.collections: dict[str, RecordingCollection] = {}

    def __getitem__(self, name: str) -> RecordingCollection:
        return self.collections.setdefault(name, RecordingCollection())


class DuplicateDeviceCollection:
    def insert_one(self, _: dict[str, object]) -> None:
        raise DuplicateKeyError("duplicate device_id")


class DuplicateDeviceDatabase:
    def __getitem__(self, name: str) -> object:
        if name == "devices":
            return DuplicateDeviceCollection()
        return RecordingCollection()


def test_legacy_device_document_defaults_location_and_strips_id() -> None:
    result = device_from_document(
        {
            "_id": "internal-id",
            "device_id": "RTR-101",
            "name": "Branch Router",
            "device_type": "router",
            "ip_address": "192.168.10.1",
            "status": "online",
        }
    )
    assert result.location is None
    assert "_id" not in result.model_dump()


def test_device_serialization_includes_optional_location() -> None:
    device = DeviceCreate(
        device_id="RTR-101",
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
        location="Building A",
    )
    document = device_to_document(device)
    assert document["ip_address"] == "192.168.10.1"
    assert document["location"] == "Building A"


def test_alert_serialization_preserves_utc_timestamp() -> None:
    timestamp = datetime.now(timezone.utc)
    alert = AlertResponse(
        device_id="RTR-101", message="went offline", timestamp=timestamp
    )
    assert alert_from_document(alert_to_document(alert)).timestamp == timestamp


def test_index_initialization_declares_unique_device_id_and_alert_lookups() -> None:
    db = RecordingDatabase()
    ensure_indexes(db)  # type: ignore[arg-type]
    devices = db["devices"].indexes
    alerts = db["alerts"].indexes
    assert devices == [([("device_id", 1)], {"unique": True})]
    assert alerts == [([("device_id", 1)], {}), ([("timestamp", 1)], {})]


def test_duplicate_device_key_becomes_service_error() -> None:
    repository = MongoDeviceRepository(DuplicateDeviceDatabase())  # type: ignore[arg-type]
    device = DeviceCreate(
        device_id="RTR-101",
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
    )
    with pytest.raises(DeviceAlreadyExistsError):
        repository.add_device(device)