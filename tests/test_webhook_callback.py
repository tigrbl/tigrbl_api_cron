import datetime as dt

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from tigrbl import CallbackSpec, HTTPException, WebhookSpec
from tigrbl.factories.engine import sqlitef
from tigrbl_concrete.callback_attempt import CallbackAttempt

from tigrbl_cron import (
    build_app,
    build_router,
    execute_due_tasks,
    register_callback_task,
    run_callback_attempts,
    unregister_task,
)


@pytest.mark.asyncio
async def test_webhook_schedules_native_callback_delivery(tmp_path):
    database = tmp_path / "cron.db"
    now = dt.datetime.now(dt.timezone.utc)
    engine = create_engine(f"sqlite:///{database.as_posix()}")
    CallbackAttempt.__table__.create(engine)
    sessions = sessionmaker(engine)
    sink = []
    fail_intent = False

    def authenticate(request):
        if request.headers.get("authorization") != "Bearer test":
            raise HTTPException(status_code=401, detail="Unauthorized")

    async def receive(ctx):
        response = await ctx["app"].rpc_call(
            "ScheduledTask",
            "create",
            {
                "task_name": "deliver",
                "run_at": now.isoformat(),
                "valid_from": now.isoformat(),
                "payload": ctx["payload"],
            },
        )
        return {"scheduled": bool(response)}

    async def send(endpoint, body, headers, timeout):
        sink.append((endpoint, body))
        return {"status_code": 202}

    def record_intent(**kwargs):
        if fail_intent:
            raise RuntimeError("intent could not be recorded")

    hook = WebhookSpec(
        path="/hook",
        provider="fixture",
        event_type="received",
        handler=receive,
        security_deps=(authenticate,),
    )
    register_callback_task(
        "deliver",
        CallbackSpec(
            ops="execute",
            event="received",
            destination="https://example.test/callback",
            payload=lambda ctx: ctx["payload"],
            delivery="worker",
            durability="attempts_and_results",
            session_factory=sessions,
            record_intent=record_intent,
        ),
    )
    try:
        app = build_app(
            cron_router=build_router(engine_cfg=sqlitef(str(database), async_=True)),
            webhooks=(hook,),
        )
        await app.initialize()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://test"
        ) as client:
            refused = await client.post("/hook", json={"value": 42})
            assert refused.status_code == 401
            accepted = await client.post(
                "/hook", json={"value": 42}, headers={"Authorization": "Bearer test"}
            )
            assert accepted.status_code == 202, accepted.text
            assert accepted.json() == {"scheduled": True}

        assert await run_callback_attempts(sessions, send=send) == 0
        runs = await execute_due_tasks(app, now=now)
        assert len(runs) == 1
        assert await execute_due_tasks(app, now=now) == []
        assert runs[0].result_payload == {"queued": True, "event": "received"}
        assert await run_callback_attempts(sessions, send=send) == 1
        assert await run_callback_attempts(sessions, send=send) == 0
        assert len(sink) == 1
        assert sink[0][0] == "https://example.test/callback"
        assert b'"value":42' in sink[0][1]

        fail_intent = True
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://test"
        ) as client:
            accepted = await client.post(
                "/hook", json={"value": 43}, headers={"Authorization": "Bearer test"}
            )
            assert accepted.status_code == 202, accepted.text
        failed_runs = await execute_due_tasks(app, now=now)
        assert len(failed_runs) == 1 and failed_runs[0].status == "failed"
        assert await run_callback_attempts(sessions, send=send) == 0
        assert len(sink) == 1
    finally:
        unregister_task("deliver")
        engine.dispose()
