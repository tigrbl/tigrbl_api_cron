"""Deployable ASGI application for the cron router."""

from __future__ import annotations

from collections.abc import Sequence

from tigrbl import TigrblApp, TigrblRouter

from .router import build_router, router
from .webhook import TaskWebhook


def build_app(
    *,
    cron_router: TigrblRouter | None = None,
    task_webhooks: Sequence[TaskWebhook] = (),
) -> TigrblApp:
    """Mount a cron router in a deployable :class:`TigrblApp`."""

    cron_app = TigrblApp(
        routers=[cron_router or build_router()],
        title="Tigrbl Cron",
        version="0.3.0.dev0",
    )
    for webhook in task_webhooks:
        webhook.mount(cron_app)
    return cron_app


app = build_app(cron_router=router)


__all__ = ["app", "build_app"]
