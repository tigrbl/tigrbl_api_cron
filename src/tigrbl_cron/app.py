"""Deployable ASGI application for the cron router."""

from __future__ import annotations

from tigrbl import TigrblApp, TigrblRouter

from .router import build_router, router


def build_app(*, cron_router: TigrblRouter | None = None) -> TigrblApp:
    """Mount a cron router in a deployable :class:`TigrblApp`."""

    return TigrblApp(
        routers=[cron_router or build_router()],
        title="Tigrbl Cron",
        version="0.2.0",
    )


app = build_app(cron_router=router)


__all__ = ["app", "build_app"]
