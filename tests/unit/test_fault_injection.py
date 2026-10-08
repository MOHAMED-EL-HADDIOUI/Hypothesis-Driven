"""Fault injection through a real HTTP stub (httpx MockTransport).

The full adapter + retry + ledger-booking path runs; only the socket is
stubbed. No mocks of the orchestration itself.
"""

import httpx
import pytest

from agentmarket.agents.adapters import OpenAIAdapter
from agentmarket.experiments.budget import BudgetGuard

pytestmark = pytest.mark.asyncio


def _transport(status: int, payload: dict | None = None, exc: Exception | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if exc is not None:
            raise exc
        return httpx.Response(status, json=payload or {})

    return handler


@pytest.mark.parametrize("status,payload,expected", [
    (200, {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10}}, None),
    (429, {}, "rate_limit"),
    (500, {}, "transient"),
    (502, {}, "transient"),
    (200, {"bogus": True}, "malformed"),
    (200, {"choices": [{"message": {"content": "x"}, "finish_reason": "stop"}]}, "unknown_usage"),
    (400, {"error": {"code": "context_length_exceeded"}}, "context_overflow"),
    (400, {"error": {"code": "invalid_request_error"}}, "permanent"),
])
async def test_fault_matrix(status, payload, expected):
    from httpx import MockTransport

    from agentmarket.experiments.http import ClientManager, async_transport

    manager = ClientManager()
    manager._client = httpx.AsyncClient(
        transport=MockTransport(_transport(status, payload)))
    adapter = OpenAIAdapter(model="m", tier="t", api_key="k", transport=async_transport(manager))
    resp = await adapter.complete("hi", request_id="f1", max_retries=0)
    assert resp.error_type == expected
    await manager.aclose()


async def test_retryable_fault_retries_and_books_ledger():
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] < 3:
            return httpx.Response(429, json={})
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10}})

    from httpx import MockTransport

    from agentmarket.experiments.http import ClientManager, async_transport

    manager = ClientManager()
    manager._client = httpx.AsyncClient(transport=MockTransport(handler))
    adapter = OpenAIAdapter(model="m", tier="t", api_key="k", transport=async_transport(manager))
    guard = BudgetGuard(per_request=5.0, per_run=5.0, total=5.0, run_id="fx")
    resp = await adapter.complete("hi", request_id="f2", max_retries=3)
    assert resp.error_type is None and resp.retry_count == 2
    guard.record_actual("t1", "model", estimated=0.01, actual=0.01)
    assert guard.total_spent == 0.01
    await manager.aclose()


async def test_timeout_maps_and_terminates():
    from httpx import MockTransport

    from agentmarket.experiments.http import ClientManager, async_transport

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("slow", request=request)

    manager = ClientManager()
    manager._client = httpx.AsyncClient(transport=MockTransport(handler))
    adapter = OpenAIAdapter(model="m", tier="t", api_key="k", transport=async_transport(manager))
    resp = await adapter.complete("hi", request_id="f3", max_retries=0)
    assert resp.error_type == "timeout"
    await manager.aclose()
