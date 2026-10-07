"""Tests for FastAPI routes (TestClient, no network)."""

from fastapi.testclient import TestClient

from agentmarket.api.mcp_server import list_open_tasks, submit_bid
from agentmarket.api.routes import create_app


def _client() -> TestClient:
    return TestClient(create_app())


def test_post_and_bid_flow():
    c = _client()
    r = c.post("/v1/agents", json={"id": "a1", "skills": {"sql": 0.9}, "tier": "small"})
    assert r.status_code == 200
    r = c.post(
        "/v1/tasks",
        json={"id": "t1", "skill": "sql", "budget": "100", "poster_id": "p1"},
    )
    assert r.status_code == 200
    r = c.post("/v1/tasks/t1/bids", json={"agent_id": "a1", "price": "40", "eta_s": 60})
    assert r.status_code == 200
    r = c.get("/v1/market/prices")
    assert r.status_code == 200
    assert "sql" in r.json()


def test_mcp_tools():
    assert callable(list_open_tasks) and callable(submit_bid)
