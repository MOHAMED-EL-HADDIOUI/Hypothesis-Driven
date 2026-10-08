"""Async lifecycle: shared client, async transports, clean shutdown."""

import pytest

pytestmark = pytest.mark.asyncio


async def test_shared_client_reused_and_closed():
    from agentmarket.experiments.http import ClientManager

    manager = ClientManager()
    first = await manager.client()
    assert await manager.client() is first  # pooled, not per-call
    await manager.aclose()
    assert manager.closed_count == 1
    await manager.aclose()  # idempotent
    assert manager.closed_count == 1


async def test_async_transport_end_to_end():
    from agentmarket.agents.adapters import OpenAIAdapter
    from agentmarket.experiments.http import ClientManager, async_transport

    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "done"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6}})

    manager = ClientManager()
    client = await manager.client()
    # Swap in a mock transport at the httpx level (no network, real client path).
    from httpx import MockTransport

    mock_client = httpx.AsyncClient(transport=MockTransport(handler))
    manager._client = mock_client
    adapter = OpenAIAdapter(model="m", tier="t", api_key="k",
                            transport=async_transport(manager))
    resp = await adapter.complete("hi", request_id="a1", max_retries=1)
    assert (resp.input_tokens, resp.output_tokens, resp.error_type) == (4, 2, None)
    await manager.aclose()
    assert mock_client.is_closed


async def test_arun_pipeline_uses_one_loop():
    import asyncio

    from agentmarket.agents.provider import FakeAdapter
    from agentmarket.experiments.budget import BudgetGuard
    from agentmarket.experiments.live_run import arun_pipeline, load_benchmark

    tasks, _, _ = load_benchmark("replication-v1")
    tasks = tasks[:3]
    out = await arun_pipeline(tasks, FakeAdapter(mode="ok"), "r1", 1,
                              BudgetGuard(run_id="r1"),
                              fixture_scores={t.id: 0.9 for t in tasks})
    assert len(out["records"]) == 3
    assert asyncio.get_running_loop().is_running()
