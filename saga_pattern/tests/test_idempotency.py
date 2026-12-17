from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from saga_pattern.models import IdempotencyRecord, OutboxEvent, ProbeReservation
from saga_pattern.steps import OnboardingSteps


def test_duplicate_probe_assignment_writes_one_reservation_and_event(
    sessions: sessionmaker[Session],
) -> None:
    steps = OnboardingSteps(sessions)
    saga_id = "saga-idempotent"
    payload = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "ip_address": "192.168.10.1",
    }
    steps.register_node(saga_id, payload)
    first = steps.assign_probe_slot(saga_id, payload)
    second = steps.assign_probe_slot(saga_id, payload)

    assert first == second
    with sessions() as session:
        assert session.scalar(select(func.count(ProbeReservation.id))) == 1
        assert session.scalar(
            select(func.count(OutboxEvent.event_id)).where(
                OutboxEvent.event_type == "ProbeSlotAssigned"
            )
        ) == 1
        record = session.get(
            IdempotencyRecord, f"{saga_id}:assign_probe_slot:FORWARD"
        )
        assert record is not None and record.status == "SUCCEEDED"


def test_compensating_unexecuted_step_is_a_cached_no_op(
    sessions: sessionmaker[Session],
) -> None:
    steps = OnboardingSteps(sessions)
    payload = {"device_id": "RTR-404", "ip_address": "192.168.10.4"}

    first = steps.release_probe_slot("saga-no-slot", payload)
    second = steps.release_probe_slot("saga-no-slot", payload)

    assert first == {"status": "NO_OP_COMPENSATED"}
    assert second == first
    with sessions() as session:
        assert session.scalar(select(ProbeReservation)) is None
        assert session.scalar(
            select(func.count(OutboxEvent.event_id)).where(
                OutboxEvent.event_type == "StepCompensated"
            )
        ) == 1