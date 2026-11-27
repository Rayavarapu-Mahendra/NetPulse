from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Alert as AlertORM
from app.db.models import Device as DeviceORM
from app.models import AlertResponse, DeviceCreate, DeviceResponse


class MySqlDeviceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add_device(self, device: DeviceCreate) -> DeviceResponse:
        row = DeviceORM(
            device_id=device.device_id,
            name=device.name,
            device_type=device.device_type,
            ip_address=str(device.ip_address),
            status=device.status,
            location=device.location,
        )
        self.session.add(row)
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            from app.services.device_service import DeviceAlreadyExistsError

            raise DeviceAlreadyExistsError(device.device_id) from error
        self.session.refresh(row)
        return self._device_response(row)

    def list_devices(self) -> list[DeviceResponse]:
        rows = self.session.scalars(select(DeviceORM).order_by(DeviceORM.id)).all()
        return [self._device_response(row) for row in rows]

    def get_device(self, device_id: str) -> DeviceResponse | None:
        row = self.session.scalar(select(DeviceORM).where(DeviceORM.device_id == device_id))
        return self._device_response(row) if row is not None else None

    def update_status(
        self, device_id: str, status: Literal["online", "offline"]
    ) -> DeviceResponse:
        row = self.session.scalar(select(DeviceORM).where(DeviceORM.device_id == device_id))
        if row is None:
            raise KeyError(device_id)
        row.status = status
        try:
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            raise
        self.session.refresh(row)
        return self._device_response(row)

    def save_alert(self, alert: AlertResponse) -> None:
        row = AlertORM(
            device_id=alert.device_id,
            message=alert.message,
            timestamp=alert.timestamp,
        )
        self.session.add(row)
        try:
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            raise

    def list_alerts(self) -> list[AlertResponse]:
        rows = self.session.scalars(select(AlertORM).order_by(AlertORM.id)).all()
        return [
            AlertResponse(device_id=row.device_id, message=row.message, timestamp=row.timestamp)
            for row in rows
        ]

    @staticmethod
    def _device_response(row: DeviceORM) -> DeviceResponse:
        return DeviceResponse(
            device_id=row.device_id,
            name=row.name,
            device_type=row.device_type,
            ip_address=row.ip_address,
            status=row.status,
            location=row.location,
        )
