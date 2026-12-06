"""Deployable ASGI application for the cron router."""

from __future__ import annotations

from collections.abc import Iterable

from tigrbl import TigrblApp, TigrblRouter, WebhookSpec

from .router import build_router, router


def build_app(
    *,
    cron_router: TigrblRouter | None = None,
    webhooks: Iterable[WebhookSpec] = (),
) -> TigrblApp:
    """Mount a cron router in a deployable :class:`TigrblApp`."""

    cron_app = TigrblApp(
        routers=[cron_router or build_router()],
        title="Tigrbl Cron",
        version="0.2.0",
    )
    for webhook in webhooks:
        cron_app.include_webhook(webhook)
    return cron_app


app = build_app(cron_router=router)


__all__ = ["app", "build_app"]
