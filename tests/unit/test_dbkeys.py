"""Tests for persistent API keys (SQLite file, survives re-open)."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from agentmarket.api import state
from agentmarket.api.routes import create_app
from agentmarket.security.dbkeys import DbKeyStore
from agentmarket.store.db import Database

pytestmark = pytest.mark.asyncio


async def _db_store(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{tmp_path}/keys.db")
    await db.init()
    return db, DbKeyStore(db)


async def test_db_keys_round_trip_and_revoke(tmp_path):
    db, store = await _db_store(tmp_path)
    key_id, raw = await store.acreate(["agent"], agent_id="a9")
    assert raw.startswith("amk_")
    assert key_id != raw  # raw key never equals the stored id
    principal = await store.averify(raw)
    assert principal is not None and principal.agent_id == "a9"
    assert await store.averify("amk_bogus") is None
    assert await store.arevoke(key_id) is True
    assert await store.averify(raw) is None
    await db.close()


async def test_db_keys_survive_reopen(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path}/keys.db"
    db1 = Database(url)
    await db1.init()
    _, raw = await DbKeyStore(db1).acreate(["readonly"])
    await db1.close()
    db2 = Database(url)
    assert await DbKeyStore(db2).averify(raw) is not None
    await db2.close()


async def test_db_keys_reject_bad_roles_and_unbound_agents(tmp_path):
    db, store = await _db_store(tmp_path)
    with pytest.raises(ValueError):
        await store.acreate(["superuser"])
    with pytest.raises(ValueError):
        await store.acreate(["agent"])
    await db.close()


def test_app_accepts_db_backed_store(tmp_path):
    async def _setup():
        db = Database(f"sqlite+aiosqlite:///{tmp_path}/app.db")
        await db.init()
        return db

    db = asyncio.run(_setup())
    state.reset()
    store = DbKeyStore(db)
    _, raw = asyncio.run(store.acreate(["operator"]))
    client = TestClient(create_app(auth_store=store))
    assert client.get("/v1/tasks", headers={"X-API-Key": raw}).status_code == 200
    assert client.get("/v1/tasks").status_code == 401
    asyncio.run(db.close())
    state.reset()
