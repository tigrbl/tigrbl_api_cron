"""Router construction helpers for the cron scheduler."""

from __future__ import annotations

from collections.abc import Iterable

from tigrbl import TigrblRouter, WebhookSpec
from tigrbl.factories.engine import EngineCfg, engine, mem

from .tables import ScheduledTask, TaskRun


def build_router(
    *,
    engine_cfg: EngineCfg | None = None,
    prefix: str = "/cron",
    webhooks: Iterable[WebhookSpec] = (),
) -> TigrblRouter:
    """Create a router that owns the scheduling tables and engine binding."""

    cron_router = TigrblRouter(engine=engine(engine_cfg or mem()), prefix=prefix)
    cron_router.include_tables([ScheduledTask, TaskRun])
    for webhook in webhooks:
        cron_router.include_webhook(webhook)
    return cron_router


router = build_router()


__all__ = ["build_router", "router"]
