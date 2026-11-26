# NetPulse

NetPulse is a small, in-memory device-monitoring API. It does not ping devices or persist data; devices and alerts disappear when the process restarts.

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

The routes validate HTTP input and translate service errors into HTTP responses. The service enforces device rules and detects online-to-offline transitions. The repository owns device and alert storage; the event creates the UTC-stamped offline alert through the repository. These modules form one deployable modular monolith, not separate services. A future database repository can implement the same methods and be injected into `DeviceService`, leaving its business rules unchanged.