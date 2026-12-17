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

## Docker Compose

Docker Compose runs the API, React dashboard, and MongoDB with persistent storage. From the project root:

```bash
docker compose up --build -d
```

Open http://localhost:8080. The API is also available at http://localhost:8000/docs. Check startup with `docker compose ps` and `docker compose logs -f`. Stop the stack with `docker compose down`; the MongoDB volume remains. Use `docker compose down -v` only when you also want to delete its stored data.

## Kubernetes

Build the images, start a local cluster, and load the images into Minikube:

```bash
docker compose build
minikube start --driver=docker
minikube image load netpulse-backend:v1
minikube image load netpulse-frontend:v1
kubectl apply -f k8s/
kubectl get pods -n netpulse -w
minikube service netpulse-frontend -n netpulse
```

The manifests deploy the actual NetPulse API, dashboard, and MongoDB; this repository does not include a Cisco SNMP poller or PostgreSQL backend. Remove the Kubernetes deployment with `kubectl delete namespace netpulse`.

## Prometheus and Grafana

The API exposes Prometheus HTTP request counts, grouped status codes, and latency histograms at `/metrics`. Start the full local stack with:

```bash
docker compose up --build -d
```

Open Prometheus at http://localhost:9090 and Grafana at http://localhost:3000. Grafana is provisioned with the Prometheus data source and a NetPulse dashboard. The lab login is `admin` / `netpulse-lab`; set `GRAFANA_ADMIN_PASSWORD` in the environment before starting the stack to override it. These monitoring ports bind to localhost.

Useful PromQL queries:

```promql
sum by (handler, status) (rate(http_requests_total{job="netpulse-backend"}[5m]))
histogram_quantile(0.95, sum by (le, handler) (rate(http_request_duration_seconds_bucket{job="netpulse-backend"}[5m])))
up{job="netpulse-backend"}
sum(rate(http_requests_total{job="netpulse-backend", status="5xx"}[5m]))
```

Compose enables the lab-only `/simulate-error` endpoint for fault drills. Trigger a 500 with `curl http://localhost:8000/simulate-error`, then inspect its rate in Grafana and Prometheus alerts. The endpoint returns 404 by default and is disabled in Kubernetes.

For Kubernetes, install kube-prometheus-stack and apply the scrape and alert resources after deploying NetPulse:

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
kubectl create namespace monitoring
export GRAFANA_ADMIN_PASSWORD='choose-a-strong-lab-password'
helm install netpulse-mon prometheus-community/kube-prometheus-stack -n monitoring -f monitoring/values.yaml --set-string grafana.adminPassword="$GRAFANA_ADMIN_PASSWORD"
kubectl apply -f k8s/06-servicemonitor.yaml
kubectl apply -f k8s/07-alert-rules.yaml
kubectl -n monitoring port-forward svc/netpulse-mon-kube-prometheus-stack-prometheus 9090:9090
```

In another terminal, open Grafana with `kubectl -n monitoring port-forward svc/netpulse-mon-grafana 3000:80`. The ServiceMonitor and PrometheusRule select the `netpulse-mon` Helm release. Remove the stack with `helm uninstall netpulse-mon -n monitoring` and `kubectl delete namespace monitoring`.

## Tests and architecture

Run the backend tests with `python -m pytest -q` from the project root. Service tests use fresh in-memory repositories; Mongo serialization, index declarations, and duplicate handling are tested without a running database. MySQL and MongoDB persistence require their respective local services.

Routes translate HTTP requests and service errors. The service owns business rules and offline-transition detection. Repositories own storage operations, and events write UTC-stamped alerts through the repository. The frontend keeps HTTP calls centralized in `frontend/src/api/` and follows the API models in `app/models.py`.

## Async SQLAlchemy Lab

The standalone async FastAPI and SQLAlchemy 2.0 workbook uses its own SQLite/MySQL schema and does not change the main API. See [`docs/fastapi_sqlalchemy_lab.md`](docs/fastapi_sqlalchemy_lab.md) for setup, MySQL provisioning, API exercises, and test instructions. Run its integration suite with `python -m pytest test_fastapi_sqlalchemy.py -v`.