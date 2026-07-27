from __future__ import annotations

import datetime as dt

import httpx
import pytest

from tigrbl import TigrblApp, TigrblRouter
from tigrbl_cron import (
    ScheduledTask,
    build_app,
    build_router,
    clear_registry,
    execute_due_tasks,
    register_task,
)


@pytest.fixture
async def cron_stack():
    cron_router = build_router()
    cron_app = build_app(cron_router=cron_router)
    await cron_app.initialize()
    transport = httpx.ASGITransport(app=cron_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for resource in ("taskrun", "scheduledtask"):
            response = await client.request("DELETE", f"/cron/{resource}", json={})
            response.raise_for_status()
    clear_registry()
    try:
        yield cron_app, cron_router
    finally:
        clear_registry()


@pytest.fixture
async def cron_app(cron_stack):
    return cron_stack[0]


@pytest.fixture
async def cron_client(cron_app):
    transport = httpx.ASGITransport(app=cron_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def create_task(cron_client, **payload):
    response = await cron_client.post("/cron/scheduledtask", json=payload)
    response.raise_for_status()
    return response.json()


def aware(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value)
    return (
        parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=dt.timezone.utc)
    )


def test_router_is_primary_surface_and_app_mounts_it():
    cron_router = build_router()
    cron_app = build_app(cron_router=cron_router)

    assert isinstance(cron_router, TigrblRouter)
    assert isinstance(cron_app, TigrblApp)
    assert cron_app.engine is cron_router.engine
    assert cron_router.tables["ScheduledTask"] is ScheduledTask
    assert {"ScheduledTask", "TaskRun"}.issubset(cron_router.tables)


@pytest.mark.asyncio
async def test_delayed_task_runs_once(cron_app, cron_client):
    now = dt.datetime(2024, 1, 1, 12, 0, 30, tzinfo=dt.timezone.utc)

    @register_task("email.send")
    async def send_email(*, task, session, scheduled_for, now):
        return {"recipient": task.payload["recipient"], "sent_at": now.isoformat()}

    created = await create_task(
        cron_client,
        task_name="email.send",
        run_at=(now - dt.timedelta(seconds=5)).isoformat(),
        valid_from=(now - dt.timedelta(minutes=1)).isoformat(),
        payload={"recipient": "dev@example.com"},
    )

    records = await execute_due_tasks(cron_app, now=now)
    assert len(records) == 1
    assert records[0].status == "success"
    assert records[0].result_payload["recipient"] == "dev@example.com"
    assert await execute_due_tasks(cron_app, now=now + dt.timedelta(minutes=1)) == []

    stored = await cron_client.get(f"/cron/scheduledtask/{created['id']}")
    stored.raise_for_status()
    assert stored.json()["run_count"] == 1


@pytest.mark.asyncio
async def test_delayed_task_waits_until_run_at(cron_app, cron_client):
    now = dt.datetime(2024, 1, 1, 12, 10, 0, tzinfo=dt.timezone.utc)

    @register_task("report.build")
    async def build_report(**kwargs):
        return {"built": True}

    await create_task(
        cron_client,
        task_name="report.build",
        run_at=(now + dt.timedelta(minutes=5)).isoformat(),
        valid_from=now.isoformat(),
    )

    assert await execute_due_tasks(cron_app, now=now) == []
    assert (
        len(await execute_due_tasks(cron_app, now=now + dt.timedelta(minutes=5))) == 1
    )


@pytest.mark.asyncio
async def test_multiple_tasks_can_share_one_arbitrary_handler(cron_app, cron_client):
    now = dt.datetime(2024, 1, 1, 12, 20, 0, tzinfo=dt.timezone.utc)

    @register_task("webhook.deliver")
    async def deliver(*, task, **kwargs):
        return {"event": task.payload["event"]}

    for event in ("invoice.created", "invoice.paid", "invoice.refunded"):
        await create_task(
            cron_client,
            task_name="webhook.deliver",
            run_at=now.isoformat(),
            valid_from=(now - dt.timedelta(minutes=1)).isoformat(),
            payload={"event": event},
        )

    records = await execute_due_tasks(cron_app, now=now)
    assert len(records) == 3
    assert {record.result_payload["event"] for record in records} == {
        "invoice.created",
        "invoice.paid",
        "invoice.refunded",
    }


@pytest.mark.asyncio
async def test_recurring_task_is_unlimited_without_expiry(cron_app, cron_client):
    now = dt.datetime(2024, 1, 1, 13, 0, 30, tzinfo=dt.timezone.utc)

    @register_task("metrics.rollup")
    async def rollup(*, scheduled_for, **kwargs):
        return {"window": scheduled_for.isoformat()}

    created = await create_task(
        cron_client,
        task_name="metrics.rollup",
        cron_expression="* * * * *",
        valid_from=(now - dt.timedelta(minutes=2)).isoformat(),
    )

    first = await execute_due_tasks(cron_app, now=now)
    second = await execute_due_tasks(cron_app, now=now + dt.timedelta(minutes=1))

    assert [record.status for record in [*first, *second]] == ["success", "success"]
    assert second[0].scheduled_for > first[0].scheduled_for

    stored = await cron_client.get(f"/cron/scheduledtask/{created['id']}")
    stored.raise_for_status()
    assert stored.json()["run_count"] == 2
    assert stored.json()["valid_to"] is None


@pytest.mark.asyncio
async def test_expired_task_is_not_executed(cron_app, cron_client):
    now = dt.datetime(2024, 1, 1, 14, 0, 0, tzinfo=dt.timezone.utc)

    @register_task("expired.task")
    async def expired(**kwargs):
        return {"unexpected": True}

    created = await create_task(
        cron_client,
        task_name="expired.task",
        run_at=(now - dt.timedelta(minutes=2)).isoformat(),
        valid_from=(now - dt.timedelta(minutes=10)).isoformat(),
        valid_to=(now - dt.timedelta(minutes=1)).isoformat(),
    )

    assert await execute_due_tasks(cron_app, now=now) == []
    stored = await cron_client.get(f"/cron/scheduledtask/{created['id']}")
    stored.raise_for_status()
    assert stored.json()["run_count"] == 0
    assert stored.json()["last_run_at"] is None


@pytest.mark.asyncio
async def test_invalid_cron_expression_records_failure(cron_app, cron_client):
    now = dt.datetime(2024, 1, 1, 15, 0, 0, tzinfo=dt.timezone.utc)
    created = await create_task(
        cron_client,
        task_name="invalid.schedule",
        cron_expression="not-a-cron",
        valid_from=(now - dt.timedelta(minutes=1)).isoformat(),
    )

    records = await execute_due_tasks(cron_app, now=now)
    assert len(records) == 1
    assert records[0].status == "failed"
    assert "Invalid cron expression" in (records[0].error_message or "")

    stored = await cron_client.get(f"/cron/scheduledtask/{created['id']}")
    stored.raise_for_status()
    assert aware(stored.json()["last_run_at"]) == now
    assert stored.json()["run_count"] == 1


@pytest.mark.asyncio
async def test_missing_handler_records_skipped_run(cron_app, cron_client):
    now = dt.datetime(2024, 1, 1, 16, 0, 0, tzinfo=dt.timezone.utc)
    await create_task(
        cron_client,
        task_name="missing.handler",
        run_at=now.isoformat(),
        valid_from=(now - dt.timedelta(minutes=1)).isoformat(),
    )

    records = await execute_due_tasks(cron_app, now=now)
    assert len(records) == 1
    assert records[0].status == "skipped"
    assert "missing.handler" in (records[0].error_message or "")


@pytest.mark.asyncio
async def test_execute_respects_limit(cron_app, cron_client):
    now = dt.datetime(2024, 1, 1, 17, 0, 0, tzinfo=dt.timezone.utc)

    @register_task("limited.task")
    async def limited(**kwargs):
        return {"ok": True}

    for index in range(3):
        await create_task(
            cron_client,
            task_name="limited.task",
            run_at=now.isoformat(),
            valid_from=(now - dt.timedelta(minutes=1)).isoformat(),
            payload={"index": index},
        )

    assert len(await execute_due_tasks(cron_app, now=now, limit=1)) == 1
