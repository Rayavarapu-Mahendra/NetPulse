from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from saga_pattern.models import (
    AlertRule,
    ProbeReservation,
    SagaDeadLetter,
    SagaStepLog,
    SagaTarget,
)
from saga_pattern.orchestrator import TargetOnboardingSaga


def build_saga(
    sessions: sessionmaker[Session], failure_injector=None
) -> TargetOnboardingSaga:
    return TargetOnboardingSaga(
        sessions,
        failure_injector=failure_injector,
        sleep=lambda _delay: None,
        base_delay_seconds=0,
    )


def run_onboarding(saga: TargetOnboardingSaga) -> str:
    return saga.execute(
        device_id="RTR-101",
        name="Branch Router",
        ip_address="192.168.10.1",
        correlation_id="correlation-1",
    )


def test_happy_path_completes_and_activates_target(sessions: sessionmaker[Session]) -> None:
    saga = build_saga(sessions)
    saga_id = run_onboarding(saga)

    assert saga.get_status(saga_id) == "COMPLETED"
    with sessions() as session:
        target = session.get(SagaTarget, "RTR-101")
        assert target is not None and target.status == "ACTIVE"
        assert session.scalar(select(ProbeReservation)) is not None
        assert session.scalar(select(AlertRule)) is not None


def test_step_three_failure_compensates_in_reverse_order(
    sessions: sessionmaker[Session],
) -> None:
    def fail_alert_enable(step: str, direction: str, _attempt: int) -> None:
        if step == "enable_alert_rule" and direction == "FORWARD":
            raise RuntimeError("alert service unavailable")

    saga = build_saga(sessions, fail_alert_enable)
    saga_id = run_onboarding(saga)

    assert saga.get_status(saga_id) == "ROLLED_BACK"
    with sessions() as session:
        target = session.get(SagaTarget, "RTR-101")
        assert target is not None and target.status == "DEPROVISIONED"
        assert session.scalar(select(ProbeReservation)) is None
        assert session.scalar(select(AlertRule)) is None
        compensation_names = session.scalars(
            select(SagaStepLog.step_name)
            .where(
                SagaStepLog.saga_id == saga_id,
                SagaStepLog.direction == "COMPENSATE",
                SagaStepLog.status == "SUCCEEDED",
            )
            .order_by(SagaStepLog.id)
        ).all()
        assert compensation_names == ["release_probe_slot", "deactivate_node"]


def test_transient_compensation_failure_retries_then_rolls_back(
    sessions: sessionmaker[Session],
) -> None:
    release_failures = 0

    def inject(step: str, direction: str, attempt: int) -> None:
        nonlocal release_failures
        if step == "enable_alert_rule" and direction == "FORWARD":
            raise RuntimeError("force rollback")
        if step == "release_probe_slot" and direction == "COMPENSATE":
            release_failures += 1
            if release_failures <= 2:
                raise RuntimeError(f"transient lock on attempt {attempt}")

    saga = build_saga(sessions, inject)
    saga_id = run_onboarding(saga)

    assert saga.get_status(saga_id) == "ROLLED_BACK"
    assert release_failures == 3


def test_failed_compensation_can_be_recovered_from_dead_letter(
    sessions: sessionmaker[Session],
) -> None:
    def inject(step: str, direction: str, _attempt: int) -> None:
        if step == "enable_alert_rule" and direction == "FORWARD":
            raise RuntimeError("force rollback")
        if step == "release_probe_slot" and direction == "COMPENSATE":
            raise RuntimeError("persistent lock")

    saga = build_saga(sessions, inject)
    saga_id = run_onboarding(saga)
    assert saga.get_status(saga_id) == "COMPENSATION_FAILED"

    with sessions() as session:
        dead_letter = session.scalar(select(SagaDeadLetter))
        assert dead_letter is not None
        assert dead_letter.step_name == "release_probe_slot"
        assert "persistent lock" in dead_letter.exception_trace

    saga.failure_injector = None
    assert saga.resume_failed_compensation(saga_id) == "ROLLED_BACK"
    with sessions() as session:
        dead_letter = session.scalar(select(SagaDeadLetter))
        assert dead_letter is not None and dead_letter.resolved_at is not None