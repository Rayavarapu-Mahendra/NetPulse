import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes.devices import get_device_service
from app.routes import observability
from app.services.device_service import DeviceService


@pytest.fixture
def client():
    service = DeviceService(InMemoryDeviceRepository())
    app.dependency_overrides[get_device_service] = lambda: service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_endpoints_and_offline_alert(client: TestClient) -> None:
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "online",
    }
    assert client.get("/health").json() == {"status": "ok"}
    assert client.post("/devices", json=device).status_code == 201
    assert client.post("/devices", json=device).status_code == 409
    assert len(client.get("/devices").json()) == 1
    assert client.get("/devices/RTR-101").json() == {**device, "location": None}
    assert client.get("/devices/missing").status_code == 404
    assert client.patch("/devices/missing/status", json={"status": "offline"}).status_code == 404
    for _ in range(2):
        response = client.patch("/devices/RTR-101/status", json={"status": "offline"})
        assert response.status_code == 200
        assert response.json()["status"] == "offline"
    alerts = client.get("/alerts").json()
    assert len(alerts) == 1
    assert alerts[0]["device_id"] == "RTR-101"


def test_metrics_endpoint_exposes_http_request_metrics(client: TestClient) -> None:
    client.get("/health")

    response = client.get("/metrics")

    assert response.status_code == 200
    assert "http_requests_total" in response.text


def test_fault_injection_is_disabled_unless_explicitly_enabled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(observability, "NETPULSE_ENABLE_FAULT_INJECTION", False)
    assert client.get("/simulate-error").status_code == 404

    monkeypatch.setattr(observability, "NETPULSE_ENABLE_FAULT_INJECTION", True)
    assert client.get("/simulate-error").status_code == 500


@pytest.mark.parametrize(
    "field,value",
    [("ip_address", "2001:db8::1"), ("ip_address", "999.1.1.1"),
     ("device_type", "desktop"), ("status", "unknown")],
)
def test_invalid_device_returns_422(client: TestClient, field: str, value: str) -> None:
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "online",
    }
    device[field] = value
    assert client.post("/devices", json=device).status_code == 422


def test_openapi_documents_six_endpoints(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    operations = {(method, path) for path, methods in schema["paths"].items() for method in methods}
    assert operations == {
        ("post", "/devices"), ("get", "/devices"), ("get", "/devices/{device_id}"),
        ("patch", "/devices/{device_id}/status"), ("get", "/alerts"), ("get", "/health"),
    }
    assert "409" in schema["paths"]["/devices"]["post"]["responses"]
    assert "404" in schema["paths"]["/devices/{device_id}"]["get"]["responses"]
    assert "404" in schema["paths"]["/devices/{device_id}/status"]["patch"]["responses"]


def test_vite_origin_is_allowed_by_cors(client: TestClient) -> None:
    response = client.options(
        "/devices",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"