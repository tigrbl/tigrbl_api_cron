"""Execute due scheduled tasks and persist each outcome through Tigrbl."""

from __future__ import annotations

import dataclasses
import datetime as dt
import inspect
from collections.abc import Sequence
from contextlib import asynccontextmanager
from typing import Any, TYPE_CHECKING

from tigrbl.engine.resolver import acquire
from tigrbl.orm.mixins import tzutcnow

from .cron import CronExpressionError, latest_occurrence
from .registry import get_handler
from .tables import ScheduledTask, TaskRun

if TYPE_CHECKING:  # pragma: no cover
    from tigrbl import TigrblApp, TigrblRouter

_JSON_NATIVE = (list, str, int, float, bool, type(None))


@asynccontextmanager
async def _resolved_session(owner: "TigrblRouter | TigrblApp"):
    """Acquire the same Tigrbl provider used by the scheduled-task routes."""

    session, release = acquire(router=owner, model=ScheduledTask)
    try:
        yield session
    finally:
        release()


def _ensure_aware(value: dt.datetime | None) -> dt.datetime | None:
    """Interpret naive stored datetimes as UTC."""

    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value


def _normalize_payload(value: Any) -> dict[str, Any]:
    """Normalize handler results to the mapping stored by ``TaskRun``."""

    if isinstance(value, dict):
        return value
    if isinstance(value, _JSON_NATIVE):
        return {"value": value}
    if dataclasses.is_dataclass(value):
        return dataclasses.asdict(value)
    if hasattr(value, "model_dump") and callable(value.model_dump):
        try:
            dumped = value.model_dump()
            return dumped if isinstance(dumped, dict) else {"value": dumped}
        except Exception:  # pragma: no cover - best effort
            pass
    if hasattr(value, "dict") and callable(value.dict):
        try:
            dumped = value.dict()
            return dumped if isinstance(dumped, dict) else {"value": dumped}
        except Exception:  # pragma: no cover - best effort
            pass
    return {"value": repr(value)}


def _resolve_due_at(task: ScheduledTask, *, now: dt.datetime) -> dt.datetime | None:
    """Return the next execution represented by this scheduler sweep."""

    valid_from = _ensure_aware(task.valid_from)
    valid_to = _ensure_aware(task.valid_to)
    last_run = _ensure_aware(task.last_run_at)
    run_at = _ensure_aware(task.run_at)

    assert valid_from is not None  # ValidityWindow supplies a default.

    if now < valid_from or (valid_to is not None and now > valid_to):
        return None

    if run_at is not None:
        if last_run is not None or now < run_at or run_at < valid_from:
            return None
        if valid_to is not None and run_at > valid_to:
            return None
        return run_at

    if not task.cron_expression:
        raise CronExpressionError("cron_expression or run_at is required")

    candidate = latest_occurrence(
        task.cron_expression,
        start=last_run or valid_from,
        end=now,
        start_inclusive=last_run is None,
    )
    if candidate is None:
        return None

    if candidate < valid_from:
        return None
    if valid_to is not None and candidate > valid_to:
        return None
    return candidate


async def _invoke(
    handler,
    *,
    task: ScheduledTask,
    session: Any,
    scheduled_for: dt.datetime,
    now: dt.datetime,
) -> Any:
    result = handler(
        task=task,
        session=session,
        scheduled_for=scheduled_for,
        now=now,
    )
    if inspect.isawaitable(result):
        return await result
    return result


async def _record_run(
    *,
    session: Any,
    task: ScheduledTask,
    status: str,
    scheduled_for: dt.datetime,
    started_at: dt.datetime,
    payload: Any = None,
    error: str | None = None,
) -> TaskRun:
    run_payload = {
        "scheduled_task_id": task.id,
        "status": status,
        "scheduled_for": scheduled_for,
        "started_at": started_at,
        "finished_at": tzutcnow(),
    }
    if payload is not None:
        run_payload["result_payload"] = _normalize_payload(payload)
    if error is not None:
        run_payload["error_message"] = error

    record = await TaskRun.handlers.create.core({"payload": run_payload, "db": session})

    task.last_run_at = scheduled_for
    task.run_count = (task.run_count or 0) + 1
    task.last_status = status
    task.last_error = error
    await session.flush()
    return record


async def execute_due_tasks(
    owner: "TigrblRouter | TigrblApp",
    *,
    now: dt.datetime | None = None,
    limit: int | None = None,
) -> Sequence[TaskRun]:
    """Execute tasks due at ``now`` through a router or its containing app.

    Recurring schedules are open-ended when ``valid_to`` is absent. If several
    occurrences were missed, one run is emitted for the latest due occurrence
    in this sweep; subsequent sweeps continue from that timestamp.
    """

    current_time = _ensure_aware(now or tzutcnow())
    assert current_time is not None
    records: list[TaskRun] = []

    async with _resolved_session(owner) as session:
        tasks = await ScheduledTask.handlers.list.core(
            {
                "db": session,
                "payload": {
                    "filters": {"valid_from__lte": current_time},
                    "sort": [{"field": "created_at", "direction": "asc"}],
                },
            }
        )

        for task in tasks:
            if limit is not None and len(records) >= limit:
                break

            try:
                scheduled_for = _resolve_due_at(task, now=current_time)
            except CronExpressionError as exc:
                records.append(
                    await _record_run(
                        session=session,
                        task=task,
                        status="failed",
                        scheduled_for=current_time,
                        started_at=current_time,
                        error=f"Invalid cron expression: {exc}",
                    )
                )
                continue

            if scheduled_for is None:
                continue

            handler = get_handler(task.task_name)
            if handler is None:
                records.append(
                    await _record_run(
                        session=session,
                        task=task,
                        status="skipped",
                        scheduled_for=scheduled_for,
                        started_at=current_time,
                        error=f"No handler registered for '{task.task_name}'",
                    )
                )
                continue

            try:
                task.last_status = "running"
                task.last_error = None
                await session.flush()
                outcome = await _invoke(
                    handler,
                    task=task,
                    session=session,
                    scheduled_for=scheduled_for,
                    now=current_time,
                )
                record = await _record_run(
                    session=session,
                    task=task,
                    status="success",
                    scheduled_for=scheduled_for,
                    started_at=current_time,
                    payload=outcome,
                )
            except Exception as exc:  # pragma: no cover - handler-defined path
                record = await _record_run(
                    session=session,
                    task=task,
                    status="failed",
                    scheduled_for=scheduled_for,
                    started_at=current_time,
                    error=str(exc),
                )
            records.append(record)

        await session.commit()

    return records


__all__ = ["execute_due_tasks"]
