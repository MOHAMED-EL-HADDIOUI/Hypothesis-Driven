"""Security tests: authn/z, identity binding, MCP/WS enforcement."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from agentmarket.api import mcp_server, state
from agentmarket.api.routes import create_app
from agentmarket.core.models import Award
from agentmarket.security.auth import KeyStore, Principal
from agentmarket.security.errors import AuthenticationError, AuthorizationError


def _secured():
    state.reset()
    store = KeyStore()
    _, op = store.create(["operator"])
    _, ro = store.create(["readonly"])
    _, ag1 = store.create(["agent"], agent_id="a1")
    _, ag2 = store.create(["agent"], agent_id="a2")
    client = TestClient(create_app(auth_store=store))
    return client, {"op": op, "ro": ro, "a1": ag1, "a2": ag2}


def _h(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def test_anonymous_rejected():
    client, _ = _secured()
    assert client.post("/v1/tasks", json={"id": "t", "skill": "sql"}).status_code == 401
    assert client.get("/v1/tasks").status_code == 401


def test_invalid_key_rejected():
    client, _ = _secured()
    assert client.get("/v1/tasks", headers=_h("amk_bogus")).status_code == 401


def test_insufficient_role_forbidden():
    client, keys = _secured()
    assert client.post("/v1/tasks", json={"id": "t", "skill": "sql"},
                       headers=_h(keys["ro"])).status_code == 403


def test_agent_cannot_spoof_another_agent():
    client, keys = _secured()
    client.post("/v1/agents", json={"id": "a1", "skills": {"sql": 0.9}},
                headers=_h(keys["op"]))
    r = client.post("/v1/tasks/t1/bids", json={"agent_id": "a2", "price": "10", "eta_s": 5},
                    headers=_h(keys["a1"]))
    assert r.status_code == 403
    assert r.json()["error"] == "forbidden"


def test_agent_can_bid_as_self():
    client, keys = _secured()
    client.post("/v1/agents", json={"id": "a1", "skills": {"sql": 0.9}},
                headers=_h(keys["op"]))
    client.post("/v1/tasks", json={"id": "t1", "skill": "sql", "budget": "100",
                                   "poster_id": "p", "q_min": 0.5}, headers=_h(keys["op"]))
    r = client.post("/v1/tasks/t1/bids", json={"agent_id": "a1", "price": "10", "eta_s": 5},
                    headers=_h(keys["a1"]))
    assert r.status_code == 200


def test_expired_and_revoked_keys_rejected():
    client, _keys = _secured()
    store = client.app.state.key_store
    _, exp = store.create(["readonly"], ttl_days=-1)
    assert client.get("/v1/tasks", headers=_h(exp)).status_code == 401
    _, tmp = store.create(["readonly"])
    assert client.get("/v1/tasks", headers=_h(tmp)).status_code == 200
    assert store.revoke(store.verify(tmp).key_id) is True
    assert client.get("/v1/tasks", headers=_h(tmp)).status_code == 401


def test_mcp_identity_enforced():
    with pytest.raises(AuthenticationError):
        mcp_server.submit_bid("t", "10", 5.0, principal=None)
    with pytest.raises(AuthenticationError):
        mcp_server.get_my_stats(None)
    state.reset()
    lc = state.lifecycle
    lc.register_agent("winner", {"sql": 0.9})
    lc.awards["t9"] = Award(task_id="t9", agent_id="winner", pay=Decimal("10"),
                            stake=Decimal("1"))
    intruder = Principal(key_id="k", roles=frozenset({"agent"}), agent_id="intruder")
    with pytest.raises(AuthorizationError):
        mcp_server.submit_result("t9", {"x": 1}, principal=intruder)
    owner = Principal(key_id="k2", roles=frozenset({"agent"}), agent_id="winner")
    assert mcp_server.get_my_stats(owner)["agent_id"] == "winner"
    state.reset()


def test_ws_rejects_bad_token():
    client, _keys = _secured()
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/v1/stream?token=bogus"):
        pass
    state.reset()
