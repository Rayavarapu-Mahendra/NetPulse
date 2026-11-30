from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import NETPULSE_STORAGE
from app.db.mongo import get_mongo_db
from app.db.session import get_db
from app.models import AlertResponse, DeviceCreate, DeviceResponse, StatusUpdate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.repositories.mongo_device_repository import MongoDeviceRepository
from app.repositories.mysql_device_repository import MySqlDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)

router = APIRouter()
memory_repository = InMemoryDeviceRepository()
memory_service = DeviceService(memory_repository)


def get_device_service(db: Session = Depends(get_db)) -> DeviceService:
    if NETPULSE_STORAGE == "mysql":
        return DeviceService(MySqlDeviceRepository(db))
    if NETPULSE_STORAGE in {"mongo", "mongodb"}:
        return DeviceService(MongoDeviceRepository(get_mongo_db()))
    return memory_service


@router.post(
    "/devices",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Device ID already exists"}},
)
def register_device(
    device: DeviceCreate, device_service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    try:
        return device_service.register(device)
    except DeviceAlreadyExistsError as error:
        raise HTTPException(status_code=409, detail="Device ID already exists") from error


@router.get("/devices", response_model=list[DeviceResponse])
def list_devices(
    device_service: DeviceService = Depends(get_device_service),
) -> list[DeviceResponse]:
    return device_service.list()


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def get_device(
    device_id: str, device_service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    try:
        return device_service.get(device_id)
    except DeviceNotFoundError as error:
        raise HTTPException(status_code=404, detail="Device not found") from error


@router.patch(
    "/devices/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def update_device_status(
    device_id: str,
    update: StatusUpdate,
    device_service: DeviceService = Depends(get_device_service),
) -> DeviceResponse:
    try:
        return device_service.update_status(device_id, update.status)
    except DeviceNotFoundError as error:
        raise HTTPException(status_code=404, detail="Device not found") from error


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(
    device_service: DeviceService = Depends(get_device_service),
) -> list[AlertResponse]:
    return device_service.list_alerts()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}