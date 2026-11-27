from typing import Literal

from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION
from app.db.collections import (
    alert_from_document,
    alert_to_document,
    device_from_document,
    device_to_document,
)
from app.models import AlertResponse, DeviceCreate, DeviceResponse


class MongoDeviceRepository:
    def __init__(self, db: Database) -> None:
        self.devices = db[DEVICES_COLLECTION]
        self.alerts = db[ALERTS_COLLECTION]

    def add_device(self, device: DeviceCreate) -> DeviceResponse:
        document = device_to_document(device)
        try:
            self.devices.insert_one(document)
        except DuplicateKeyError as error:
            from app.services.device_service import DeviceAlreadyExistsError

            raise DeviceAlreadyExistsError(device.device_id) from error
        return device_from_document(document)

    def list_devices(self) -> list[DeviceResponse]:
        return [
            device_from_document(document)
            for document in self.devices.find().sort("_id", 1)
        ]

    def get_device(self, device_id: str) -> DeviceResponse | None:
        document = self.devices.find_one({"device_id": device_id})
        return device_from_document(document) if document is not None else None

    def update_status(
        self, device_id: str, status: Literal["online", "offline"]
    ) -> DeviceResponse:
        document = self.devices.find_one_and_update(
            {"device_id": device_id},
            {"$set": {"status": status}},
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise KeyError(device_id)
        return device_from_document(document)

    def save_alert(self, alert: AlertResponse) -> None:
        self.alerts.insert_one(alert_to_document(alert))

    def list_alerts(self) -> list[AlertResponse]:
        return [
            alert_from_document(document)
            for document in self.alerts.find().sort("_id", 1)
        ]