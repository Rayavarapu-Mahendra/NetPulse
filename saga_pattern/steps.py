from collections.abc import Callable
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from saga_pattern.models import (
    AlertRule,
    IdempotencyRecord,
    OutboxEvent,
    ProbeReservation,
    SagaTarget,
)


class SagaStepError(RuntimeError):
    pass


class OnboardingSteps:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self.sessions = sessions

    def register_node(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        def operation(session: Session) -> dict[str, Any]:
            if session.get(SagaTarget, payload["device_id"]) is not None:
                raise SagaStepError(f"Target {payload['device_id']} already exists")
            session.add(
                SagaTarget(
                    device_id=payload["device_id"],
                    name=payload["name"],
                    ip_address=payload["ip_address"],
                    status="PROVISIONING",
                )
            )
            return {"device_id": payload["device_id"], "status": "PROVISIONING"}

        return self._run(saga_id, "register_node", "FORWARD", operation)

    def assign_probe_slot(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        def operation(session: Session) -> dict[str, Any]:
            target = session.get(SagaTarget, payload["device_id"])
            if target is None:
                raise SagaStepError("Target must be registered before probe allocation")
            existing = session.scalar(
                select(ProbeReservation).where(
                    ProbeReservation.device_id == payload["device_id"]
                )
            )
            if existing is not None:
                if existing.saga_id == saga_id:
                    return {"reservation_id": existing.id, "status": "RESERVED"}
                raise SagaStepError("Target already has a probe reservation")
            reservation = ProbeReservation(
                saga_id=saga_id,
                device_id=payload["device_id"],
                target_ip=payload["ip_address"],
            )
            session.add(reservation)
            session.flush()
            return {"reservation_id": reservation.id, "status": "RESERVED"}

        return self._run(saga_id, "assign_probe_slot", "FORWARD", operation)

    def enable_alert_rule(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        def operation(session: Session) -> dict[str, Any]:
            target = session.get(SagaTarget, payload["device_id"])
            if target is None:
                raise SagaStepError("Target must be registered before enabling alerts")
            if session.scalar(
                select(ProbeReservation).where(
                    ProbeReservation.device_id == payload["device_id"]
                )
            ) is None:
                raise SagaStepError("Target must have a probe reservation")
            session.add(
                AlertRule(device_id=payload["device_id"], offline_threshold_seconds=60)
            )
            target.status = "ACTIVE"
            return {"device_id": payload["device_id"], "status": "ACTIVE"}

        return self._run(saga_id, "enable_alert_rule", "FORWARD", operation)

    def disable_alert_rule(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        def operation(session: Session) -> dict[str, Any]:
            rule = session.scalar(
                select(AlertRule).where(AlertRule.device_id == payload["device_id"])
            )
            target = session.get(SagaTarget, payload["device_id"])
            if rule is None:
                return {"status": "NO_OP_COMPENSATED"}
            session.delete(rule)
            if target is not None:
                target.status = "PROVISIONING"
            return {"device_id": payload["device_id"], "status": "DISABLED"}

        return self._run(saga_id, "enable_alert_rule", "COMPENSATE", operation)

    def release_probe_slot(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        def operation(session: Session) -> dict[str, Any]:
            reservation = session.scalar(
                select(ProbeReservation).where(
                    ProbeReservation.saga_id == saga_id,
                    ProbeReservation.device_id == payload["device_id"],
                )
            )
            if reservation is None:
                return {"status": "NO_OP_COMPENSATED"}
            session.delete(reservation)
            return {"device_id": payload["device_id"], "status": "RELEASED"}

        return self._run(saga_id, "assign_probe_slot", "COMPENSATE", operation)

    def deactivate_node(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        def operation(session: Session) -> dict[str, Any]:
            target = session.get(SagaTarget, payload["device_id"])
            if target is None:
                return {"status": "NO_OP_COMPENSATED"}
            target.status = "DEPROVISIONED"
            return {"device_id": payload["device_id"], "status": "DEPROVISIONED"}

        return self._run(saga_id, "register_node", "COMPENSATE", operation)

    def _run(
        self,
        saga_id: str,
        step_name: str,
        direction: str,
        operation: Callable[[Session], dict[str, Any]],
    ) -> dict[str, Any]:
        key = f"{saga_id}:{step_name}:{direction}"
        try:
            with self.sessions.begin() as session:
                previous = session.get(IdempotencyRecord, key)
                if previous is not None and previous.status == "SUCCEEDED":
                    return previous.result_json
                result = operation(session)
                event_type = (
                    self._forward_event_type(step_name)
                    if direction == "FORWARD"
                    else "StepCompensated"
                )
                session.add(
                    IdempotencyRecord(
                        idempotency_key=key,
                        status="SUCCEEDED",
                        result_json=result,
                    )
                )
                session.add(
                    OutboxEvent(
                        event_id=str(uuid4()),
                        aggregate_id=saga_id,
                        event_type=event_type,
                        payload_json={
                            "saga_id": saga_id,
                            "step_name": step_name,
                            "direction": direction,
                            "result": result,
                        },
                    )
                )
                return result
        except IntegrityError as error:
            with self.sessions() as session:
                previous = session.get(IdempotencyRecord, key)
                if previous is not None and previous.status == "SUCCEEDED":
                    return previous.result_json
            raise SagaStepError(f"Concurrent or conflicting execution of {key}") from error

    @staticmethod
    def _forward_event_type(step_name: str) -> str:
        return {
            "register_node": "NodeRegistered",
            "assign_probe_slot": "ProbeSlotAssigned",
            "enable_alert_rule": "AlertRuleEnabled",
        }[step_name]