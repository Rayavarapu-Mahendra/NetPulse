from datetime import timezone

import pytest

from app.models import DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def service() -> DeviceService:
    return DeviceService(InMemoryDeviceRepository())


@pytest.fixture
def device() -> DeviceCreate:
    return DeviceCreate(
        device_id="RTR-101",
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
    )


def test_registration(service: DeviceService, device: DeviceCreate) -> None:
    registered = service.register(device)
    assert registered.device_id == "RTR-101"
    assert registered.status == "online"
    assert service.get("RTR-101") == registered
    assert service.list() == [registered]


def test_duplicate_registration(service: DeviceService, device: DeviceCreate) -> None:
    service.register(device)
    with pytest.raises(DeviceAlreadyExistsError):
        service.register(device)


def test_missing_device(service: DeviceService) -> None:
    with pytest.raises(DeviceNotFoundError):
        service.get("missing")
    with pytest.raises(DeviceNotFoundError):
        service.update_status("missing", "offline")


def test_initial_offline_has_no_alert(service: DeviceService, device: DeviceCreate) -> None:
    service.register(device.model_copy(update={"status": "offline"}))
    assert service.list_alerts() == []


def test_offline_transition_and_repeated_update(
    service: DeviceService, device: DeviceCreate
) -> None:
    service.register(device)
    assert service.update_status("RTR-101", "offline").status == "offline"
    alerts = service.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == "RTR-101"
    assert "offline" in alerts[0].message
    assert alerts[0].timestamp.utcoffset() == timezone.utc.utcoffset(None)
    service.update_status("RTR-101", "offline")
    assert len(service.list_alerts()) == 1
    service.update_status("RTR-101", "online")
    service.update_status("RTR-101", "offline")
    assert len(service.list_alerts()) == 2


def test_repository_returns_copies(service: DeviceService, device: DeviceCreate) -> None:
    service.register(device).status = "offline"
    assert service.get(device.device_id).status == "online"
    service.update_status(device.device_id, "offline")
    service.list_alerts()[0].message = "changed"
    assert service.list_alerts()[0].message != "changed"