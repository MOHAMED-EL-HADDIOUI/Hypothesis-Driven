"""FastAPI routes per spec §7, wired to MarketLifecycle."""

from __future__ import annotations

import asyncio
import os
from decimal import Decimal
from typing import Any

from fastapi import Depends, FastAPI, WebSocket
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from agentmarket import obs
from agentmarket.api import state
from agentmarket.core.models import Bid, Task
from agentmarket.security.auth import KeyStore, Principal, require_self_or_roles
from agentmarket.security.deps import app_error_handler, get_principal, rate_limited, require_roles
from agentmarket.security.errors import AppError, RateLimitError

try:
    from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

    _HAS_PROM = True
except ImportError:
    _HAS_PROM = False
from agentmarket.security.ratelimit import default_limiter


class AgentIn(BaseModel):
    id: str
    skills: dict[str, float] = {}
    tier: str = "small"


class TaskIn(BaseModel):
    id: str
    skill: str
    budget: str = "100"
    poster_id: str = "poster"
    q_min: float = 0.7


class BidIn(BaseModel):
    agent_id: str
    price: str
    eta_s: float = 60.0


class ResultIn(BaseModel):
    result: dict[str, Any] = {}


class SettleIn(BaseModel):
    score: float


def _lc() -> Any:
    return state.lifecycle


def _visible_to(payload_type: str, payload: dict[str, Any], p: Principal) -> bool:
    """Agent principals never see rival bids or rival result bodies."""
    if p.has_role("operator", "researcher", "admin") or p.key_id == "anonymous-open-mode":
        return True
    if payload_type in ("bid_submitted", "result_submitted"):
        return payload.get("agent_id") == p.agent_id
    return True


def _ensure_poster(poster_id: str, budget: Decimal, ref_task: str | None = None) -> None:
    lc = _lc()
    if lc.ledger.get_balance(poster_id) < budget:
        lc.fund_poster(poster_id, budget, ref_task=ref_task)


def create_app(lifespan: Any | None = None, auth_store: KeyStore | None = None) -> FastAPI:
    """Build the app.

    auth_store=None means authentication DISABLED (local dev/tests only).
    Production entry points must pass a store; with an empty store every
    request is rejected until an operator provisions keys.
    """
    app = FastAPI(title="AgentMarket", lifespan=lifespan)
    app.state.key_store = auth_store
    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]

    @app.middleware("http")
    async def _body_limit(request: Any, call_next: Any) -> Any:
        """Reject oversized bodies before routing (abuse control)."""
        try:
            declared = int(request.headers.get("content-length", "0") or 0)
        except ValueError:
            declared = 0
        if declared > int(os.environ.get("MAX_BODY_BYTES", "1048576")):
            return JSONResponse(status_code=413, content={"error": "payload_too_large"})
        return await call_next(request)

    @app.middleware("http")
    async def _observe(request: Any, call_next: Any) -> Any:
        """Correlation ID, latency histogram, structured access log."""
        correlation = request.headers.get("x-request-id", "") or obs.new_correlation_id()
        route = request.url.path
        with obs.timed(obs.request_latency, {"route": route}):
            response = await call_next(request)
        response.headers["x-request-id"] = correlation
        obs.get_logger(
            event="http", route=route, status=response.status_code, correlation_id=correlation
        ).info("request")
        return response

    @app.post("/v1/agents")
    def register(
        a: AgentIn, _p: Principal = Depends(require_roles("operator", "researcher", "admin"))
    ) -> dict[str, object]:
        lc = _lc()
        if a.id not in lc.agent_status:
            lc.register_agent(a.id, a.skills, a.tier)
        return {"ok": True, "id": a.id}

    @app.post("/v1/tasks")
    def post_task(
        t: TaskIn,
        _p: Principal = Depends(require_roles("operator", "researcher", "admin")),
        _r: None = Depends(rate_limited("tasks")),
    ) -> dict[str, object]:
        lc = _lc()
        budget = Decimal(t.budget)
        _ensure_poster(t.poster_id, budget, ref_task=t.id)
        task = Task(id=t.id, skill=t.skill, budget=budget, q_min=t.q_min, poster_id=t.poster_id)
        asyncio.run(lc.post_task(task))
        asyncio.run(lc.open_auction(t.id))
        return {"ok": True, "id": t.id}

    @app.get("/v1/tasks")
    def list_tasks(skill: str = "", _p: Principal = Depends(get_principal)) -> dict[str, object]:
        lc = _lc()
        items = [
            {"id": tid, "skill": t.skill, "state": t.state.value}
            for tid, t in lc.tasks.items()
            if (not skill or t.skill == skill)
        ]
        return {"tasks": items}

    @app.get("/v1/tasks/{tid}")
    def get_task(tid: str, _p: Principal = Depends(get_principal)) -> dict[str, Any]:
        lc = _lc()
        t = lc.tasks.get(tid)
        if t is None:
            return {}
        award = lc.awards.get(tid)
        return {
            "id": tid,
            "state": t.state.value,
            "award": (
                {"agent_id": award.agent_id, "pay": str(award.pay), "stake": str(award.stake)}
                if award
                else None
            ),
            "result": lc.results.get(tid),
        }

    @app.post("/v1/tasks/{tid}/bids")
    def submit_bid(
        tid: str,
        b: BidIn,
        p: Principal = Depends(get_principal),
        _r: None = Depends(rate_limited("bids")),
    ) -> dict[str, object]:
        lc = _lc()
        require_self_or_roles(p, b.agent_id, "operator", "admin")
        if b.agent_id not in lc.agent_status:
            skill = lc.tasks[tid].skill if tid in lc.tasks else "sql"
            lc.register_agent(b.agent_id, {skill: 0.7})
        asyncio.run(
            lc.submit_bid(
                Bid(task_id=tid, agent_id=b.agent_id, price=Decimal(b.price), eta_s=b.eta_s)
            )
        )
        return {"ok": True}

    @app.post("/v1/tasks/{tid}/clear")
    def clear(
        tid: str, seed: int = 0, _p: Principal = Depends(require_roles("operator", "admin"))
    ) -> dict[str, Any]:
        lc = _lc()
        award = asyncio.run(lc.clear_auction(tid, seed=seed))
        if award is None:
            return {"award": None}
        return {
            "award": {"agent_id": award.agent_id, "pay": str(award.pay), "stake": str(award.stake)}
        }

    @app.post("/v1/tasks/{tid}/result")
    def submit_result(
        tid: str,
        r: ResultIn,
        p: Principal = Depends(get_principal),
        _rl: None = Depends(rate_limited("results")),
    ) -> dict[str, object]:
        lc = _lc()
        award = lc.awards.get(tid)
        if award is not None:
            require_self_or_roles(p, award.agent_id, "operator", "admin")
        asyncio.run(lc.submit_result(tid, r.result))
        return {"ok": True}

    @app.post("/v1/tasks/{tid}/settle")
    def settle(
        tid: str, s: SettleIn, _p: Principal = Depends(require_roles("operator", "admin"))
    ) -> dict[str, object]:
        lc = _lc()
        asyncio.run(lc.evaluate_and_settle(tid, s.score))
        return {"ok": True, "state": lc.tasks[tid].state.value}

    @app.get("/v1/market/prices")
    def prices(_p: Principal = Depends(get_principal)) -> dict[str, float]:
        return dict(_lc().skill_prices)

    @app.get("/v1/agents/{aid}")
    def get_agent(aid: str, _p: Principal = Depends(get_principal)) -> dict[str, Any]:
        lc = _lc()
        reps = lc.reputation.get_all_for_agent(aid)
        awards = sum(1 for a in lc.awards.values() if a.agent_id == aid)
        return {
            "id": aid,
            "status": lc.agent_status.get(aid, "unknown"),
            "balance": str(lc.ledger.get_balance(aid)),
            "reputation": {s: r.mean for s, r in reps.items()},
            "wins": awards,
        }

    @app.get("/v1/ledger/accounts/{aid}")
    def get_account(aid: str, _p: Principal = Depends(get_principal)) -> dict[str, object]:
        lc = _lc()
        return {"id": aid, "balance": str(lc.ledger.get_balance(aid))}

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """Liveness: process is alive (no dependency checks)."""
        return {"status": "ok"}

    @app.get("/metrics")
    def metrics() -> Any:
        """Prometheus exposition (degraded message without the extra)."""
        if not _HAS_PROM:
            return {"metrics": "prometheus_client not installed"}
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/readyz")
    def readyz() -> dict[str, object]:
        """Readiness: verifies the configured database when durable."""
        database = state.db()
        if database is None:
            return {"ready": True, "mode": "memory"}
        try:

            async def _probe() -> None:
                assert database is not None
                async with database.session():
                    pass

            asyncio.run(_probe())
            return {"ready": True, "mode": "durable"}
        except Exception as exc:
            return {"ready": False, "mode": "durable", "error": str(exc)}

    @app.websocket("/v1/stream")
    async def stream(ws: WebSocket) -> None:
        store = getattr(ws.app.state, "key_store", None)
        principal: Principal
        if store is None:
            principal = Principal(key_id="anonymous-open-mode", roles=frozenset({"admin"}))
        else:
            token = ws.query_params.get("token", "")
            found = store.verify(token)
            if found is None:
                await ws.close(code=4401)
                return
            principal = found
        try:
            default_limiter.check(f"{principal.key_id}:ws")
        except RateLimitError:
            await ws.close(code=4429)
            return
        await ws.accept()
        for e in _lc().log.replay():
            if _visible_to(e.type.value, e.payload, principal):
                await ws.send_json(e.to_dict())
        queue: asyncio.Queue[Any] = asyncio.Queue()
        _lc().log.subscribe(queue.put_nowait)
        try:
            while True:
                event = await queue.get()
                if _visible_to(event.type.value, event.payload, principal):
                    await ws.send_json(event.to_dict())
        except Exception:
            pass
        finally:
            await ws.close()

    return app
