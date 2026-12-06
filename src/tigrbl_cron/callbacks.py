"""Bridge scheduled tasks to the Tigrbl callback worker."""

from __future__ import annotations

from tigrbl import CallbackSpec, run_callback_attempts
from tigrbl_concrete.callbacks import lower_callback

from .registry import register_task
from .tables import ScheduledTask


def register_callback_task(task_name: str, spec: CallbackSpec) -> None:
    """Register a code-defined callback and queue each due delivery durably."""
    if spec.delivery != "worker" or spec.durability not in {
        "attempts",
        "attempts_and_results",
    }:
        raise ValueError("Scheduled callbacks require worker delivery and durable attempts")

    stage = lower_callback(spec, ScheduledTask, "PRE_COMMIT")

    @register_task(task_name)
    async def queue_callback(*, task, session, scheduled_for, now):
        async with session.begin_nested():
            await stage(
                {
                    "db": session,
                    "task": task,
                    "payload": task.payload,
                    "scheduled_for": scheduled_for,
                    "now": now,
                    "op": "ScheduledTask.execute",
                }
            )
        return {"queued": True, "event": spec.event}


__all__ = ["register_callback_task", "run_callback_attempts"]
