from typing import Any

from pymongo import ASCENDING
from pymongo.database import Database

from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION
from app.models import AlertResponse, DeviceCreate, DeviceResponse


def device_to_document(device: DeviceCreate) -> dict[str, Any]:
    document = device.model_dump()
    document["ip_address"] = str(device.ip_address)
    return document


def device_from_document(document: dict[str, Any]) -> DeviceResponse:
    return DeviceResponse(
        device_id=document["device_id"],
        name=document["name"],
        device_type=document["device_type"],
        ip_address=document["ip_address"],
        status=document["status"],
        location=document.get("location"),
    )


def alert_to_document(alert: AlertResponse) -> dict[str, Any]:
    return alert.model_dump()


def alert_from_document(document: dict[str, Any]) -> AlertResponse:
    return AlertResponse(
        device_id=document["device_id"],
        message=document["message"],
        timestamp=document["timestamp"],
    )


def ensure_indexes(db: Database) -> None:
    db[DEVICES_COLLECTION].create_index(
        [("device_id", ASCENDING)], unique=True
    )
    db[ALERTS_COLLECTION].create_index([("device_id", ASCENDING)])
    db[ALERTS_COLLECTION].create_index([("timestamp", ASCENDING)])