"""Tests for API wired to the real lifecycle (escrow/auction/settle)."""

from fastapi.testclient import TestClient

from agentmarket.api import state
from agentmarket.api.routes import create_app


def test_wired_escrow_auction_settle():
    state.reset()
    c = TestClient(create_app())
    assert c.post("/v1/agents", json={"id": "w1", "skills": {"sql": 0.9}}).status_code == 200
    assert (
        c.post(
            "/v1/tasks",
            json={"id": "wt1", "skill": "sql", "budget": "100", "poster_id": "wp1", "q_min": 0.5},
        ).status_code
        == 200
    )
    assert state.lifecycle.ledger.get_escrow_balance("wt1") > 0
    assert (
        c.post(
            "/v1/tasks/wt1/bids", json={"agent_id": "w1", "price": "40", "eta_s": 60}
        ).status_code
        == 200
    )
    r = c.post("/v1/tasks/wt1/clear", params={"seed": 1})
    assert r.status_code == 200 and r.json()["award"] is not None
    assert c.post("/v1/tasks/wt1/result", json={"result": {"rows": []}}).status_code == 200
    assert c.post("/v1/tasks/wt1/settle", json={"score": 0.9}).status_code == 200
    assert c.get("/v1/tasks/wt1").json()["state"] == "settled"
    assert state.lifecycle.ledger.get_escrow_balance("wt1") == 0
