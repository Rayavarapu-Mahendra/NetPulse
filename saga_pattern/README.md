# NetPulse Saga Pattern Lab

This package is an isolated implementation of the Saga workbook. It does not
change the production API under `app/`. Provisioning uses a persisted
orchestrator; offline escalation uses an in-process event bus to demonstrate
choreography. Both use a local SQLAlchemy outbox and SQLite by default.

## Run the tests

From the repository root:

```bash
./.venv/bin/python -m pytest saga_pattern/tests -q
```

## Try the provisioning flow

```python
from saga_pattern.database import make_session_factory
from saga_pattern.orchestrator import TargetOnboardingSaga

engine, sessions = make_session_factory()
saga = TargetOnboardingSaga(sessions)
saga_id = saga.execute(
    device_id="RTR-101",
    name="Branch Router",
    ip_address="192.168.10.1",
)
print(saga_id, saga.get_status(saga_id))
engine.dispose()
```

Set `SAGA_DATABASE_URL` to a SQLAlchemy URL to use another database. The default
database is `./saga_pattern.db`. Step mutations, idempotency records, and outbox
rows share one local transaction. The outbox is persisted for a separate
publisher to consume; this package does not start a broker or background
publisher.

Compensations are semantic: targets are marked `DEPROVISIONED`, not deleted.
If compensation exhausts its retry budget, the saga enters
`COMPENSATION_FAILED`, writes a high-priority intervention event, and can be
resumed with `resume_failed_compensation(saga_id)` after the dependency recovers.

The choreography bus is deliberately in-process and synchronous for the lab.
Its event schemas carry event, correlation, and causation IDs; handlers persist
deduplication records with their local effects. Replace the bus with a durable
broker adapter before using this pattern across real services.