"""Authenticated webhook ingress for named cron tasks."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from tigrbl import HTTPException, Request, TigrblApp, webhook_ctx
from tigrbl.orm.mixins import tzutcnow

from .registry import get_handler
from .tables import ScheduledTask


@dataclass(frozen=True, slots=True)
class TaskWebhook:
    """Bind an authenticated ingress endpoint to an installed task handler."""

    path: str
    provider: str
    event_type: str
    task_name: str
    authenticate: Callable[[Request], Any]

    def mount(self, app: TigrblApp) -> None:
        @webhook_ctx(
            path=self.path,
            provider=self.provider,
            event_type=self.event_type,
            security_deps=(self.authenticate,),
        )
        async def enqueue(ctx):
            if get_handler(self.task_name) is None:
                raise HTTPException(status_code=503, detail="Task handler unavailable")
            event = ctx["payload"]
            if not isinstance(event, dict):
                raise HTTPException(status_code=422, detail="Expected a JSON object")
            now = tzutcnow()
            scheduled = await app.rpc_call(
                ScheduledTask,
                "create",
                dict(task_name=self.task_name, run_at=now, valid_from=now, payload=event),
            )
            return {"task_id": str(scheduled["id"])}

        app.include_webhook(enqueue)
