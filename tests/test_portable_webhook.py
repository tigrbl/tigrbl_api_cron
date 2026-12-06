import hmac

import httpx
import pytest

from tigrbl import HTTPException, Request, TableBase, callback_ctx, op_ctx
from tigrbl_cron import TaskWebhook, build_app, build_router, execute_due_tasks, register_task, unregister_task


@pytest.mark.asyncio
async def test_authenticated_webhook_schedules_an_operation_callback():
    sent = []

    async def send(endpoint, body, headers, timeout):
        sent.append((endpoint, body))
        return {"status_code": 202}

    class WebhookOperation(TableBase):
        @op_ctx(alias="notify", target="custom", arity="collection", persist="skip")
        def notify(cls, ctx):
            return {"accepted": True}

        @callback_ctx(ops="notify", event="completed", destination="https://callback.invalid/events", send=send)
        def callback(cls, ctx):
            return ctx["result"]

    def authenticate(request: Request):
        if not hmac.compare_digest(request.headers.get("x-test-token", ""), "test-token"):
            raise HTTPException(status_code=401, detail="Unauthorized")
        return True

    app = build_app(
        cron_router=build_router(operation_tables=[WebhookOperation]),
        task_webhooks=[TaskWebhook("/webhooks/tasks", "demo", "created", "webhook.test", authenticate)],
    )

    @register_task("webhook.test")
    async def handler(*, task, **kwargs):
        assert task.payload == {"event": "created"}
        return await app.rpc_call(WebhookOperation, "notify", {})

    try:
        await app.initialize()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            invalid = await client.post("/webhooks/tasks", json={"event": "created"})
            assert invalid.status_code == 401
            accepted = await client.post(
                "/webhooks/tasks", json={"event": "created"}, headers={"x-test-token": "test-token"}
            )
            assert accepted.status_code == 202, accepted.text
            assert accepted.json()["task_id"]
        results = await execute_due_tasks(app)
        assert len(results) == 1
        assert results[0].status == "success", results[0].error_message
        assert len(sent) == 1
        assert sent[0][0] == "https://callback.invalid/events"
    finally:
        unregister_task("webhook.test")
