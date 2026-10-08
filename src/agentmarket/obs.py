"""Structured logging (structlog JSON) + Prometheus metrics + OTel tracing.

All logs are JSON with correlation IDs; secrets are never logged (the
redaction helper is applied to any free-form field at the boundary).
Metrics use prometheus_client when importable, else a no-op registry so the
package imports without observability extras.
"""

from __future__ import annotations

import contextlib
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from typing import TYPE_CHECKING, Any

import structlog

if TYPE_CHECKING:
    from structlog.typing import EventDict, WrappedLogger

try:
    from opentelemetry import trace as _otel_trace_mod

    _otel_trace: Any = _otel_trace_mod
except ImportError:
    _otel_trace = None

_configured = False


def configure_logging(level: str = "INFO") -> None:
    """Configure structlog JSON output once per process."""
    global _configured  # noqa: PLW0603 - process-wide logging config
    if _configured:
        return
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            _drop_secrets,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40}.get(level.upper(), 20)
        ),
        cache_logger_on_first_use=True,
    )
    _configured = True


def get_logger(**context: Any):  # type: ignore[no-untyped-def]
    """Bound logger with context (run_id, task_id, ...)."""
    configure_logging()
    return structlog.get_logger().bind(**context)


_SECRET_KEYS = frozenset(
    {
        "password",
        "api_key",
        "apikey",
        "token",
        "secret",
        "authorization",
        "x_api_key",
        "credentials",
        "private_key",
    }
)


def redact(obj: Any) -> Any:
    """Deep-scrub secret-bearing fields (applied to every log record)."""
    if isinstance(obj, dict):
        return {
            k: ("***" if str(k).lower().replace("-", "_") in _SECRET_KEYS else redact(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


def _drop_secrets(logger: WrappedLogger, method: str, event_dict: EventDict) -> EventDict:
    """structlog processor: scrub secrets before rendering."""
    cleaned: EventDict = redact(event_dict)
    return cleaned


def new_correlation_id() -> str:
    """Fresh correlation ID for tracing a request across layers."""
    return uuid.uuid4().hex[:16]


try:
    from prometheus_client import Counter, Histogram

    _PROM = True
except ImportError:  # pragma: no cover - degraded mode without the extra
    _PROM = False

    class _Noop:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __call__(self, *args: Any, **kwargs: Any) -> _Noop:
            return self

        def inc(self, *args: Any, **kwargs: Any) -> None:
            pass

        def observe(self, *args: Any, **kwargs: Any) -> None:
            pass

        def labels(self, *args: Any, **kwargs: Any) -> _Noop:
            return self

    Counter = _Noop  # type: ignore[assignment,misc]
    Histogram = _Noop  # type: ignore[assignment,misc]


tasks_created_total = Counter("tasks_created_total", "Tasks posted")
bids_submitted_total = Counter("bids_submitted_total", "Bids submitted")
auctions_total = Counter("auctions_total", "Auctions cleared")
auctions_failed_total = Counter("auctions_failed_total", "Auctions with no award")
settlements_total = Counter("settlements_total", "Settlements", ["outcome"])
judge_runs_total = Counter("judge_runs_total", "Judge evaluations", ["tier"])
judge_disagreements_total = Counter("judge_disagreements_total", "Tier-3 flags")
provider_errors_total = Counter("provider_errors_total", "Provider failures", ["kind"])
budget_exhaustions_total = Counter("budget_exhaustions_total", "Budget trips")
rate_limit_hits_total = Counter("rate_limit_hits_total", "Rate-limit denials")
estimated_cost_total = Counter("estimated_cost_total", "Estimated USD cents")
actual_cost_total = Counter("actual_cost_total", "Actual USD cents")
request_latency = Histogram("request_latency_seconds", "HTTP latency", ["route"])
provider_latency = Histogram("provider_latency_seconds", "Provider latency", ["provider"])
judge_latency = Histogram("judge_latency_seconds", "Judge latency")


def tracing_span(name: str, **attrs: Any) -> Any:
    """OTel span when the SDK is present, else a no-op context manager."""
    if _otel_trace is None:
        return nullcontext()
    tracer = _otel_trace.get_tracer("agentmarket")
    span = tracer.start_span(name)
    for key, value in attrs.items():
        span.set_attribute(key, str(value))
    return span


def timed(metric: Any, labels: dict[str, str] | None = None) -> Any:
    """Context manager recording elapsed seconds into a histogram."""

    @contextmanager
    def _ctx() -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            with contextlib.suppress(Exception):
                (metric.labels(**(labels or {})) if labels else metric).observe(
                    time.perf_counter() - start
                )

    return _ctx()
