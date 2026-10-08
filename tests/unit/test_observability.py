"""Observability: request IDs, metrics endpoint, secret-free logs."""

import json

from fastapi.testclient import TestClient
from structlog.testing import capture_logs

from agentmarket import obs
from agentmarket.api import state
from agentmarket.api.routes import create_app


def test_request_id_echoed_and_metrics_exposed():
    state.reset()
    client = TestClient(create_app())
    r = client.get("/healthz", headers={"x-request-id": "corr-1"})
    assert r.status_code == 200
    assert r.headers["x-request-id"] == "corr-1"
    client.post("/v1/tasks", json={"id": "t1", "skill": "sql", "budget": "50",
                                   "poster_id": "p", "q_min": 0.5})
    body = client.get("/metrics")
    assert body.status_code == 200
    assert "tasks_created_total" in body.text
    state.reset()


def test_secret_fields_scrubbed_from_logs():
    import structlog

    assert any(getattr(p, "__name__", "") == "_drop_secrets"
               for p in structlog.get_config()["processors"])
    event = {"event": "key created", "api_key": "amk-secret-value",
             "nested": {"token": "tok-1"}, "task_id": "t1"}
    rendered = structlog.processors.JSONRenderer()(
        None, None, obs._drop_secrets(None, "info", dict(event)))
    blob = rendered.decode() if isinstance(rendered, bytes) else rendered
    assert "amk-secret-value" not in blob
    assert "tok-1" not in blob
    assert '"task_id": "t1"' in blob  # non-secret context preserved
    assert obs.redact({"authorization": "Bearer x", "ok": 1}) == {
        "authorization": "***", "ok": 1}


def test_tracing_span_is_safe_without_sdk():
    with obs.tracing_span("auction", task_id="t1"):
        pass
    with obs.timed(obs.request_latency, {"route": "/x"}):
        pass
