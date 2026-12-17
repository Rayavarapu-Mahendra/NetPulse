from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from saga_pattern.models import Incident, OutboxEvent, ProcessedEvent


class EventEnvelope(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    correlation_id: str
    causation_id: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProbeMarkedOffline(EventEnvelope):
    event_type: Literal["ProbeMarkedOffline"] = "ProbeMarkedOffline"
    device_id: str


class IncidentOpened(EventEnvelope):
    event_type: Literal["IncidentOpened"] = "IncidentOpened"
    incident_id: str
    device_id: str


class EscalationNotified(EventEnvelope):
    event_type: Literal["EscalationNotified"] = "EscalationNotified"
    incident_id: str
    device_id: str


class EscalationFailed(EventEnvelope):
    event_type: Literal["EscalationFailed"] = "EscalationFailed"
    incident_id: str
    device_id: str
    reason: str


class InProcessEventBus:
    def __init__(self) -> None:
        self._handlers: dict[type[EventEnvelope], list[Callable[[Any], None]]] = defaultdict(list)
        self.events: list[EventEnvelope] = []

    def subscribe(
        self, event_type: type[EventEnvelope], handler: Callable[[Any], None]
    ) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, event: EventEnvelope) -> None:
        self.events.append(event)
        for handler in self._handlers[type(event)]:
            handler(event)


class IncidentService:
    def __init__(self, sessions: sessionmaker[Session], bus: InProcessEventBus) -> None:
        self.sessions = sessions
        self.bus = bus
        bus.subscribe(ProbeMarkedOffline, self._on_probe_offline)
        bus.subscribe(EscalationFailed, self._on_escalation_failed)

    def _on_probe_offline(self, event: ProbeMarkedOffline) -> None:
        incident_id = str(uuid4())
        opened = IncidentOpened(
            correlation_id=event.correlation_id,
            causation_id=event.event_id,
            incident_id=incident_id,
            device_id=event.device_id,
        )
        with self.sessions.begin() as session:
            if self._already_processed(session, event.event_id):
                return
            session.add(Incident(incident_id=incident_id, device_id=event.device_id, status="OPEN"))
            session.add(ProcessedEvent(event_id=event.event_id))
            self._write_outbox(session, opened)
        self.bus.publish(opened)

    def _on_escalation_failed(self, event: EscalationFailed) -> None:
        with self.sessions.begin() as session:
            if self._already_processed(session, event.event_id):
                return
            incident = session.get(Incident, event.incident_id)
            if incident is not None:
                incident.status = "ESCALATION_UNDELIVERED"
            session.add(ProcessedEvent(event_id=event.event_id))

    @staticmethod
    def _already_processed(session: Session, event_id: str) -> bool:
        return session.get(ProcessedEvent, event_id) is not None

    @staticmethod
    def _write_outbox(session: Session, event: EventEnvelope) -> None:
        data = event.model_dump(mode="json")
        session.add(
            OutboxEvent(
                event_id=event.event_id,
                aggregate_id=data.get("incident_id", data.get("device_id", "")),
                event_type=data["event_type"],
                payload_json=data,
            )
        )


class NotificationService:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        bus: InProcessEventBus,
        *,
        should_fail: Callable[[IncidentOpened, int], bool] | None = None,
        max_attempts: int = 3,
    ) -> None:
        self.sessions = sessions
        self.bus = bus
        self.should_fail = should_fail or (lambda _event, _attempt: False)
        self.max_attempts = max_attempts
        bus.subscribe(IncidentOpened, self._on_incident_opened)

    def _on_incident_opened(self, event: IncidentOpened) -> None:
        with self.sessions() as session:
            if session.get(ProcessedEvent, event.event_id) is not None:
                return

        failed = False
        for attempt in range(1, self.max_attempts + 1):
            if not self.should_fail(event, attempt):
                break
            failed = True

        if failed:
            result: EventEnvelope = EscalationFailed(
                correlation_id=event.correlation_id,
                causation_id=event.event_id,
                incident_id=event.incident_id,
                device_id=event.device_id,
                reason=f"Notification failed after {self.max_attempts} attempts",
            )
        else:
            result = EscalationNotified(
                correlation_id=event.correlation_id,
                causation_id=event.event_id,
                incident_id=event.incident_id,
                device_id=event.device_id,
            )

        with self.sessions.begin() as session:
            if session.get(ProcessedEvent, event.event_id) is not None:
                return
            session.add(ProcessedEvent(event_id=event.event_id))
            IncidentService._write_outbox(session, result)
        self.bus.publish(result)