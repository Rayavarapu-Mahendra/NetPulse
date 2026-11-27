# NetPulse

NetPulse is a FastAPI device-monitoring API that supports isolated in-memory storage or persistent MySQL storage. In-memory data resets on restart; MySQL data persists after migrations.

## Run

From the project root, create and activate a virtual environment, select its Python interpreter in VS Code, and install the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for Swagger UI or http://127.0.0.1:8000/openapi.json for the generated API schema. FastAPI generates that schema from the route definitions and Pydantic models. The health endpoint returns `{"status":"ok"}`.

## Try an alert

In Swagger, use `POST /devices` with:

```json
{
  "device_id": "RTR-101",
  "name": "Branch Router",
  "device_type": "router",
  "ip_address": "192.168.10.1",
  "status": "online"
}
```

Expect 201. Use `PATCH /devices/{device_id}/status` with `RTR-101` and `{"status":"offline"}` twice; each returns 200. `GET /alerts` contains exactly one alert. Registering the same ID again returns 409. Restart the server for a clean run, or choose another ID.

## Tests and architecture

```bash
python -m pytest -q
```

The routes validate HTTP input and translate service errors into HTTP responses. The service enforces device rules and detects online-to-offline transitions. The repository owns device and alert storage; the event creates the UTC-stamped offline alert through the repository. These modules form one deployable modular monolith, not separate services.

## MySQL and Alembic

Copy `.env.example` to `.env`, provide MySQL credentials, create `netpulse_db`, and set `NETPULSE_STORAGE=mysql`. Install dependencies and apply migrations:

```bash
python -m pip install -r requirements.txt
alembic upgrade head
alembic current
```

The included initial migration creates `devices` and `alerts`; `0002_add_device_location.py` demonstrates schema evolution. Apply or reverse the evolution with:

```bash
alembic upgrade head
alembic downgrade -1
alembic upgrade head
```

The migration environment reads `DATABASE_URL` from `.env` and discovers ORM metadata from `app/db/models.py`. `MySqlDeviceRepository` implements the same repository methods as the in-memory repository, so `DeviceService` and event behavior remain unchanged.