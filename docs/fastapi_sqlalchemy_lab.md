# FastAPI + MySQL + SQLAlchemy 2.0 | Cheatsheet & Hands-On Lab

NetPulse Engineering Training Series | Python 3.12+ & Async SQLAlchemy

This standalone lab demonstrates async SQLAlchemy 2.0 with FastAPI, MySQL, and SQLite. It is separate from the main NetPulse API, which continues to use its existing storage backends and schema.

## SQLAlchemy 2.0 Quick Reference

| Mode | Driver | SQLAlchemy URL |
| --- | --- | --- |
| Async (default) | aiomysql | `mysql+aiomysql://netpulse_user:netpulse_pass@localhost:3306/netpulse_db?charset=utf8mb4` |
| Async | asyncmy | `mysql+asyncmy://netpulse_user:netpulse_pass@localhost:3306/netpulse_db?charset=utf8mb4` |
| Sync (threadpool) | PyMySQL | `mysql+pymysql://netpulse_user:netpulse_pass@localhost:3306/netpulse_db?charset=utf8mb4` |

SQLAlchemy 2.0 uses explicit `select()`, `update()`, and `delete()` statements, typed `Mapped[]` declarations, and explicit transaction boundaries. The runnable app is in [`fastapi_sqlalchemy_lab.py`](../fastapi_sqlalchemy_lab.py).

## Core SQLAlchemy 2.0 CRUD & Transaction Snippets (Async)

```python
# 1. CREATE + FLUSH: assigns the primary key inside the active transaction.
async with db.begin():
    node = DeviceNode(hostname="core-rtr-01", ip_address="10.10.1.1")
    db.add(node)
    await db.flush()
    db.add(AlertEvent(device_id=node.id, severity="INFO", message="Onboarded"))

# 2. READ ONE: by primary key or filter.
node = await db.get(DeviceNode, node_id)
node = (await db.execute(
    select(DeviceNode).where(DeviceNode.hostname == "core-rtr-01")
)).scalar_one_or_none()

# 3. READ MANY: eager-load relationships to avoid N+1 queries and async lazy-load errors.
stmt = (
    select(DeviceNode)
    .options(selectinload(DeviceNode.alerts))
    .where(DeviceNode.status == "ACTIVE")
    .order_by(DeviceNode.id.desc())
    .offset(0)
    .limit(50)
)
nodes = (await db.execute(stmt)).scalars().all()

# 4. ATOMIC UPDATE + DELETE: commit both mutations together.
await db.execute(
    update(DeviceNode)
    .where(DeviceNode.id == node_id)
    .values(status="MAINTENANCE")
)
await db.execute(delete(DeviceNode).where(DeviceNode.id == node_id))
await db.commit()
```

The `async with db.begin()` block commits automatically when it exits successfully. The final example uses the session's implicit transaction and calls `await db.commit()` explicitly.

## Setup

Install the project's dependencies, including the async drivers and test stack:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell, create and activate the environment with:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

`cryptography` is included for MySQL 8 authentication methods such as `caching_sha2_password`.

### Start MySQL with Docker

```bash
docker run -d \
  --name netpulse-mysql \
  -e MYSQL_ROOT_PASSWORD=rootpass \
  -e MYSQL_DATABASE=netpulse_db \
  -e MYSQL_USER=netpulse_user \
  -e MYSQL_PASSWORD=netpulse_pass \
  -p 3306:3306 \
  mysql:8.0 --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci

docker exec -it netpulse-mysql mysqladmin ping -h localhost -u root -prootpass
```

Alternatively, provision an existing local MySQL server:

```bash
mysql -u root -p -e "
  CREATE DATABASE IF NOT EXISTS netpulse_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
  CREATE USER IF NOT EXISTS 'netpulse_user'@'localhost' IDENTIFIED BY 'netpulse_pass';
  GRANT ALL PRIVILEGES ON netpulse_db.* TO 'netpulse_user'@'localhost';
  FLUSH PRIVILEGES;
"
```

Set the connection URL and start the lab. Without `DATABASE_URL`, the app uses local async SQLite and creates its tables at startup.

```bash
export DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_db?charset=utf8mb4"
uvicorn fastapi_sqlalchemy_lab:app --host 0.0.0.0 --port 8000 --reload
```

Verify the MySQL connection independently before launching the server:

```bash
python -c 'import asyncio, os; from sqlalchemy import text; from sqlalchemy.ext.asyncio import create_async_engine
async def check():
  engine = create_async_engine(os.environ["DATABASE_URL"])
  async with engine.connect() as connection:
    print("MySQL Connected ->", (await connection.execute(text("SELECT VERSION()"))).scalar())
  await engine.dispose()
asyncio.run(check())'
```

PowerShell:

```powershell
$env:DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_db?charset=utf8mb4"
uvicorn fastapi_sqlalchemy_lab:app --host 0.0.0.0 --port 8000 --reload
```

## API Walkthrough

- `POST /devices` creates a device and its initial INFO alert in one transaction. Duplicate hostnames return `409 Conflict`.
- `GET /devices` returns devices with alerts loaded using `selectinload`.
- `PATCH /devices/{device_id}/status?new_status=MAINTENANCE` updates the status and appends a WARNING alert atomically. Missing devices return `404 Not Found`.

```bash
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{"hostname":"edge-sw-01","ip_address":"192.168.10.1"}'

# Repeat the POST to verify duplicate-hostname handling (409).
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{"hostname":"edge-sw-01","ip_address":"192.168.10.1"}'

curl -X PATCH "http://127.0.0.1:8000/devices/1/status?new_status=MAINTENANCE"
curl http://127.0.0.1:8000/devices
```

## Integration Tests

The tests use isolated SQLite by default and create a fresh async session for every request. To run against a dedicated MySQL test database instead, set `TEST_DATABASE_URL`.

```bash
python -m pytest test_fastapi_sqlalchemy.py -v
```

```bash
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS netpulse_test_db CHARACTER SET utf8mb4;"
export TEST_DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_test_db?charset=utf8mb4"
python -m pytest test_fastapi_sqlalchemy.py -v
```

The tests cover device creation and its initial alert, duplicate rollback, status updates and audit alerts, eager-loaded listing, and missing-device responses.

## Troubleshooting and Experiments

| Symptom | Cause | Resolution |
| --- | --- | --- |
| `MissingGreenlet` while serializing | A relationship or expired ORM value triggered async lazy loading. | Keep `expire_on_commit=False` and eager-load relationships with `selectinload`. |
| MySQL server has gone away | An idle pooled connection was closed by MySQL. | Use `pool_pre_ping=True` and a suitable `pool_recycle` interval. |
| `cryptography` is required | MySQL authentication needs the cryptography package. | Install dependencies from `requirements.txt` in the active environment. |
| MySQL rejects a `VARCHAR` definition | The string column has no explicit length. | Specify lengths such as `String(128)` or `String(512)`. |

1. Change `expire_on_commit=False` to `True` and observe how accessing ORM values after commit behaves.
2. Remove `selectinload(DeviceNode.alerts)` from the list endpoint and observe the impact of serializing nested alerts in async mode.