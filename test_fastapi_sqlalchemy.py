import os

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from fastapi_sqlalchemy_lab import AlertEvent, Base, DeviceNode, app, get_db


TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")


@pytest_asyncio.fixture
async def test_session_factory():
    engine = create_async_engine(TEST_DB_URL)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    yield session_factory

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def client(test_session_factory):
    async def override_get_db():
        async with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_onboard_device_creates_node_and_initial_alert(client: AsyncClient):
    response = await client.post(
        "/devices",
        json={"hostname": "cisco-core-01", "ip_address": "10.20.1.10"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["hostname"] == "cisco-core-01"
    assert data["status"] == "ACTIVE"
    assert len(data["alerts"]) == 1
    assert data["alerts"][0]["severity"] == "INFO"


@pytest.mark.asyncio
async def test_duplicate_hostname_returns_409_and_rolls_back_atomically(
    client: AsyncClient, test_session_factory
):
    payload = {"hostname": "dist-sw-02", "ip_address": "10.20.2.20"}
    first = await client.post("/devices", json=payload)
    duplicate = await client.post("/devices", json=payload)

    assert first.status_code == 201
    assert duplicate.status_code == 409
    async with test_session_factory() as session:
        alert_count = (
            await session.execute(select(func.count(AlertEvent.id)))
        ).scalar_one()
    assert alert_count == 1


@pytest.mark.asyncio
async def test_update_status_appends_warning_alert_and_lists_devices(client: AsyncClient):
    created = (
        await client.post(
            "/devices",
            json={"hostname": "wan-gw-01", "ip_address": "172.16.0.1"},
        )
    ).json()

    response = await client.patch(
        f"/devices/{created['id']}/status?new_status=MAINTENANCE"
    )

    assert response.status_code == 200
    updated = response.json()
    assert updated["status"] == "MAINTENANCE"
    assert len(updated["alerts"]) == 2
    assert updated["alerts"][-1]["severity"] == "WARNING"

    list_response = await client.get("/devices")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1


@pytest.mark.asyncio
async def test_update_nonexistent_device_returns_404(client: AsyncClient):
    response = await client.patch("/devices/9999/status?new_status=OFFLINE")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_device_list_eagerly_includes_alerts(client: AsyncClient):
    await client.post(
        "/devices",
        json={"hostname": "edge-sw-01", "ip_address": "192.168.10.1"},
    )

    response = await client.get("/devices")

    assert response.status_code == 200
    assert response.json()[0]["alerts"][0]["message"] == "Device edge-sw-01 onboarded"