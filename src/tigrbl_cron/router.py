"""Router construction helpers for the cron scheduler."""

from __future__ import annotations

from collections.abc import Sequence

from tigrbl import TigrblRouter
from tigrbl.factories.engine import EngineCfg, engine, mem

from .tables import ScheduledTask, TaskRun


def build_router(
    *,
    engine_cfg: EngineCfg | None = None,
    prefix: str = "/cron",
    operation_tables: Sequence[type] = (),
) -> TigrblRouter:
    """Create a router that owns the scheduling tables and engine binding."""

    cron_router = TigrblRouter(engine=engine(engine_cfg or mem()), prefix=prefix)
    cron_router.include_tables([ScheduledTask, TaskRun, *operation_tables])
    return cron_router


router = build_router()


__all__ = ["build_router", "router"]
