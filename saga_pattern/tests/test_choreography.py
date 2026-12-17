from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from saga_pattern.choreography import (
    EscalationFailed,
    IncidentOpened,
    IncidentService,
    InProcessEventBus,
    NotificationService,
    ProbeMarkedOffline,
)
from saga_pattern.models import Incident, ProcessedEvent


def test_notification_failure_is_compensated_and_duplicate_is_ignored(
    sessions: sessionmaker[Session],
) -> None:
    bus = InProcessEventBus()
    IncidentService(sessions, bus)
    NotificationService(
        sessions,
        bus,
        should_fail=lambda _event, _attempt: True,
        max_attempts=3,
    )
    offline = ProbeMarkedOffline(
        correlation_id="correlation-42",
        device_id="RTR-101",
    )

    bus.publish(offline)

    opened = next(event for event in bus.events if isinstance(event, IncidentOpened))
    failed = next(event for event in bus.events if isinstance(event, EscalationFailed))
    assert all(event.correlation_id == "correlation-42" for event in bus.events)
    assert opened.causation_id == offline.event_id
    assert failed.causation_id == opened.event_id

    bus.publish(failed)
    with sessions() as session:
        incidents = session.scalars(select(Incident)).all()
        assert len(incidents) == 1
        assert incidents[0].status == "ESCALATION_UNDELIVERED"
        assert session.scalar(
            select(ProcessedEvent).where(ProcessedEvent.event_id == failed.event_id)
        ) is not None