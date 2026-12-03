# NetPulse

NetPulse is a FastAPI device-monitoring API that supports isolated in-memory storage, MySQL, or MongoDB. In-memory data resets on restart; database-backed data persists across restarts.

## Run

From the project root, create and activate a virtual environment, select its Python interpreter in VS Code, and install the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for Swagger UI or http://127.0.0.1:8000/openapi.json for the generated API schema. FastAPI generates that schema from the route definitions and Pydantic models. The health endpoint returns `{"status":"ok"}`.
# NetPulse

NetPulse is a network-device monitoring capstone: a FastAPI API and React + Vite dashboard with in-memory, MySQL, and MongoDB storage options. It records an alert for an online-to-offline transition; it does not ping real devices.

## Backend

From the project root, create and activate a virtual environment, then install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Set `NETPULSE_STORAGE` to `memory`, `mysql`, or `mongodb`. It defaults to `memory`, which does not require a database. Copy `.env.example` to `.env` and configure the selected database before choosing a persistent backend. Start the API with:

```bash
uvicorn app.main:app --reload
```

Swagger UI is at http://127.0.0.1:8000/docs. FastAPI generates `/openapi.json` from the route definitions and Pydantic request/response models.

## MySQL and Alembic

Create the `netpulse_db` database, configure MySQL credentials in `.env`, and set `NETPULSE_STORAGE=mysql`. Apply and inspect migrations:

```bash
alembic upgrade head
alembic current
```

The initial migration creates devices and alerts. The next migration adds the optional `location` field; reverse or reapply it with `alembic downgrade -1` and `alembic upgrade head`.

## MongoDB

Configure `MONGODB_URI` and `MONGODB_DB_NAME` in `.env`, then set `NETPULSE_STORAGE=mongodb`. Startup creates the configured collections and ensures a unique `device_id` index plus alert lookup indexes. Verify them with:

```bash
python -c "from app.config import DEVICES_COLLECTION; from app.db.mongo import get_mongo_db; from app.db.collections import ensure_indexes; db = get_mongo_db(); ensure_indexes(db); print(db.list_collection_names(), db[DEVICES_COLLECTION].index_information())"
```

## Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The dashboard runs at http://localhost:5173 and reads `VITE_API_BASE_URL` from `frontend/.env` (see `frontend/.env.example`). FastAPI allows the Vite origin through CORS.

## Tests and architecture

Run the backend tests with `python -m pytest -q` from the project root. Service tests use fresh in-memory repositories; Mongo serialization, index declarations, and duplicate handling are tested without a running database. MySQL and MongoDB persistence require their respective local services.

Routes translate HTTP requests and service errors. The service owns business rules and offline-transition detection. Repositories own storage operations, and events write UTC-stamped alerts through the repository. The frontend keeps HTTP calls centralized in `frontend/src/api/` and follows the API models in `app/models.py`.

## Async SQLAlchemy Lab

The standalone async FastAPI and SQLAlchemy 2.0 workbook uses its own SQLite/MySQL schema and does not change the main API. See [`docs/fastapi_sqlalchemy_lab.md`](docs/fastapi_sqlalchemy_lab.md) for setup, MySQL provisioning, API exercises, and test instructions. Run its integration suite with `python -m pytest test_fastapi_sqlalchemy.py -v`.