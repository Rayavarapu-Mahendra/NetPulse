import random
import time
import traceback
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from saga_pattern.models import (
    OutboxEvent,
    SagaDeadLetter,
    SagaExecution,
    SagaStepLog,
)
from saga_pattern.steps import OnboardingSteps


class TargetOnboardingSaga:
    forward_steps = ("register_node", "assign_probe_slot", "enable_alert_rule")
    compensation_steps = {
        "register_node": "deactivate_node",
        "assign_probe_slot": "release_probe_slot",
        "enable_alert_rule": "disable_alert_rule",
    }

    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        steps: OnboardingSteps | None = None,
        max_compensation_attempts: int = 3,
        base_delay_seconds: float = 0.1,
        sleep: Callable[[float], None] = time.sleep,
        failure_injector: Callable[[str, str, int], None] | None = None,
    ) -> None:
        self.sessions = sessions
        self.steps = steps or OnboardingSteps(sessions)
        self.max_compensation_attempts = max_compensation_attempts
        self.base_delay_seconds = base_delay_seconds
        self.sleep = sleep
        self.failure_injector = failure_injector

    def execute(
        self,
        *,
        device_id: str,
        name: str,
        ip_address: str,
        correlation_id: str | None = None,
    ) -> str:
        saga_id = str(uuid4())
        payload = {"device_id": device_id, "name": name, "ip_address": ip_address}
        with self.sessions.begin() as session:
            session.add(
                SagaExecution(
                    saga_id=saga_id,
                    correlation_id=correlation_id or str(uuid4()),
                    workflow_type="TARGET_ONBOARDING",
                    status="PENDING",
                    current_step_index=0,
                    payload_json=payload,
                )
            )
        self._set_status(saga_id, "RUNNING")

        for index, step_name in enumerate(self.forward_steps):
            log_id = self._start_log(saga_id, step_name, "FORWARD", 1)
            try:
                self._inject(step_name, "FORWARD", 1)
                getattr(self.steps, step_name)(saga_id, payload)
                self._finish_log(log_id, "SUCCEEDED")
                with self.sessions.begin() as session:
                    saga = session.get(SagaExecution, saga_id)
                    assert saga is not None
                    saga.current_step_index = index + 1
            except Exception as error:
                self._finish_log(log_id, "FAILED", str(error))
                self._set_error(saga_id, str(error))
                self._compensate(saga_id, payload)
                return saga_id

        self._set_status(saga_id, "COMPLETED")
        return saga_id

    def get_status(self, saga_id: str) -> str:
        with self.sessions() as session:
            saga = session.get(SagaExecution, saga_id)
            if saga is None:
                raise KeyError(saga_id)
            return saga.status

    def resume_failed_compensation(self, saga_id: str) -> str:
        with self.sessions() as session:
            saga = session.get(SagaExecution, saga_id)
            if saga is None:
                raise KeyError(saga_id)
            if saga.status != "COMPENSATION_FAILED":
                return saga.status
            payload = dict(saga.payload_json)
        self._set_status(saga_id, "COMPENSATING")
        self._compensate(saga_id, payload)
        return self.get_status(saga_id)

    def _compensate(self, saga_id: str, payload: dict[str, Any]) -> None:
        with self.sessions() as session:
            completed = session.scalars(
                select(SagaStepLog.step_name)
                .where(
                    SagaStepLog.saga_id == saga_id,
                    SagaStepLog.direction == "FORWARD",
                    SagaStepLog.status == "SUCCEEDED",
                )
                .order_by(SagaStepLog.id)
            ).all()
            compensated = set(
                session.scalars(
                    select(SagaStepLog.step_name).where(
                        SagaStepLog.saga_id == saga_id,
                        SagaStepLog.direction == "COMPENSATE",
                        SagaStepLog.status.in_(["SUCCEEDED", "NO_OP_COMPENSATED"]),
                    )
                ).all()
            )
        self._set_status(saga_id, "COMPENSATING")

        for forward_name in reversed(completed):
            if forward_name in compensated:
                continue
            compensation_name = self.compensation_steps[forward_name]
            succeeded = False
            last_error = ""
            last_trace = ""
            for attempt in range(1, self.max_compensation_attempts + 1):
                log_id = self._start_log(
                    saga_id, compensation_name, "COMPENSATE", attempt
                )
                try:
                    self._inject(compensation_name, "COMPENSATE", attempt)
                    result = getattr(self.steps, compensation_name)(saga_id, payload)
                    status = (
                        "NO_OP_COMPENSATED"
                        if result.get("status") == "NO_OP_COMPENSATED"
                        else "SUCCEEDED"
                    )
                    self._finish_log(log_id, status)
                    succeeded = True
                    break
                except Exception as error:
                    last_error = str(error)
                    last_trace = traceback.format_exc()
                    self._finish_log(log_id, "FAILED", last_error)
                    if attempt < self.max_compensation_attempts:
                        delay = self.base_delay_seconds * (2 ** (attempt - 1))
                        self.sleep(delay + random.uniform(0, self.base_delay_seconds))
            if not succeeded:
                self._dead_letter(saga_id, compensation_name, last_error, last_trace)
                return

        self._set_status(saga_id, "ROLLED_BACK")
        with self.sessions.begin() as session:
            unresolved = session.scalars(
                select(SagaDeadLetter).where(
                    SagaDeadLetter.saga_id == saga_id,
                    SagaDeadLetter.resolved_at.is_(None),
                )
            ).all()
            for record in unresolved:
                record.resolved_at = datetime.now(timezone.utc)

    def _dead_letter(
        self, saga_id: str, step_name: str, error: str, exception_trace: str
    ) -> None:
        with self.sessions.begin() as session:
            saga = session.get(SagaExecution, saga_id)
            assert saga is not None
            saga.status = "COMPENSATION_FAILED"
            saga.error_reason = error
            saga.updated_at = datetime.now(timezone.utc)
            latest_log = session.scalar(
                select(SagaStepLog)
                .where(
                    SagaStepLog.saga_id == saga_id,
                    SagaStepLog.step_name == step_name,
                    SagaStepLog.direction == "COMPENSATE",
                )
                .order_by(SagaStepLog.id.desc())
            )
            session.add(
                SagaDeadLetter(
                    saga_id=saga_id,
                    step_name=step_name,
                    failed_step_index=saga.current_step_index,
                    attempts=self.max_compensation_attempts,
                    exception_trace=f"{error}\n{exception_trace}",
                    payload_json=dict(saga.payload_json),
                )
            )
            session.add(
                OutboxEvent(
                    event_id=str(uuid4()),
                    aggregate_id=saga_id,
                    event_type="SagaInterventionRequired",
                    payload_json={
                        "saga_id": saga_id,
                        "failed_step": step_name,
                        "last_log_id": latest_log.id if latest_log else None,
                    },
                    priority="HIGH",
                )
            )

    def _start_log(self, saga_id: str, step_name: str, direction: str, attempt: int) -> int:
        with self.sessions.begin() as session:
            log = SagaStepLog(
                saga_id=saga_id,
                step_name=step_name,
                direction=direction,
                status="RUNNING",
                attempt=attempt,
            )
            session.add(log)
            session.flush()
            return log.id

    def _finish_log(self, log_id: int, status: str, error: str | None = None) -> None:
        with self.sessions.begin() as session:
            log = session.get(SagaStepLog, log_id)
            assert log is not None
            log.status = status
            log.error_reason = error
            log.finished_at = datetime.now(timezone.utc)

    def _set_status(self, saga_id: str, status: str) -> None:
        with self.sessions.begin() as session:
            saga = session.get(SagaExecution, saga_id)
            assert saga is not None
            saga.status = status
            saga.updated_at = datetime.now(timezone.utc)

    def _set_error(self, saga_id: str, error: str) -> None:
        with self.sessions.begin() as session:
            saga = session.get(SagaExecution, saga_id)
            assert saga is not None
            saga.error_reason = error
            saga.updated_at = datetime.now(timezone.utc)

    def _inject(self, step_name: str, direction: str, attempt: int) -> None:
        if self.failure_injector is not None:
            self.failure_injector(step_name, direction, attempt)