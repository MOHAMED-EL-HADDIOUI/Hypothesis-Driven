"""Provider boundary: normalized LLM I/O (spec: one representation).

The experiment engine depends ONLY on ProviderAdapter/LLMResponse.
Provider SDKs live behind adapters; auction/analysis code never sees them.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class LLMResponse:
    """Normalized completion record (all fields always present)."""

    request_id: str
    provider: str
    model: str
    tier: str
    input_text: str
    output_text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    finish_reason: str = "stop"
    error_type: str | None = None
    retry_count: int = 0
    estimated_cost_usd: float = 0.0
    actual_cost_usd: float = 0.0
    timestamp: str = ""

    @property
    def total_tokens(self) -> int:
        """Total tokens (never unknown: -1 sentinel becomes 0 here)."""
        return max(0, self.input_tokens) + max(0, self.output_tokens)

    @classmethod
    def ok(cls, timestamp: str | None = None, **kwargs: Any) -> LLMResponse:
        """Successful completion."""
        return cls(timestamp=timestamp or datetime.now(UTC).isoformat(), **kwargs)

    @classmethod
    def failure(cls, error_type: str, timestamp: str | None = None, **kwargs: Any) -> LLMResponse:
        """Billable-or-not failure record (usage -1 = unknown)."""
        return cls(
            output_text="",
            input_tokens=kwargs.pop("input_tokens", -1),
            output_tokens=kwargs.pop("output_tokens", -1),
            latency_ms=kwargs.pop("latency_ms", 0.0),
            finish_reason="error",
            error_type=error_type,
            timestamp=timestamp or datetime.now(UTC).isoformat(),
            **kwargs,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serializable incl. derived total_tokens."""
        d = asdict(self)
        d["total_tokens"] = self.total_tokens
        return d


class ProviderAdapter(Protocol):
    """Interface every provider (and fixture) implements."""

    provider_name: str

    async def complete(self, prompt: str, request_id: str, **kwargs: Any) -> LLMResponse: ...

    def complete_sync(self, prompt: str, request_id: str, **kwargs: Any) -> LLMResponse:
        """Sync convenience (async default via asyncio)."""
        return asyncio.run(self.complete(prompt, request_id, **kwargs))


class FakeAdapter:
    """Deterministic fake covering every failure mode. Zero network, always."""

    provider_name = "fixture"

    def __init__(self, mode: str = "ok", model: str = "fixture-mini", tier: str = "tiny") -> None:
        if mode not in (
            "ok",
            "timeout",
            "rate_limit",
            "transient",
            "permanent",
            "malformed",
            "unknown_usage",
            "unknown_pricing",
        ):
            raise ValueError(f"unknown fake mode {mode}")
        self.mode = mode
        self.model = model
        self.tier = tier
        self.calls: list[str] = []

    async def complete(self, prompt: str, request_id: str, **kwargs: Any) -> LLMResponse:
        """Scripted response per mode (no I/O of any kind)."""
        self.calls.append(request_id)
        base: dict[str, Any] = {
            "request_id": request_id,
            "provider": "fixture",
            "model": self.model,
            "tier": self.tier,
            "input_text": prompt,
        }
        if self.mode == "ok":
            return LLMResponse.ok(
                output_text=f"fixture-result:{request_id}",
                input_tokens=10,
                output_tokens=5,
                latency_ms=1.0,
                **base,
            )
        if self.mode == "malformed":
            return LLMResponse.ok(
                output_text="\x00not-json{{{",
                input_tokens=10,
                output_tokens=5,
                latency_ms=1.0,
                finish_reason="malformed_content",
                **base,
            )
        if self.mode in ("timeout", "rate_limit", "transient"):
            return LLMResponse.failure(
                self.mode, input_tokens=10, output_tokens=0, latency_ms=50.0, **base
            )
        if self.mode == "permanent":
            return LLMResponse.failure(
                "permanent", input_tokens=10, output_tokens=0, latency_ms=5.0, **base
            )
        if self.mode == "unknown_usage":
            return LLMResponse.failure(
                "unknown_usage", input_tokens=-1, output_tokens=-1, latency_ms=5.0, **base
            )
        return LLMResponse.failure(
            "unknown_pricing", input_tokens=10, output_tokens=5, latency_ms=5.0, **base
        )

    def complete_sync(self, prompt: str, request_id: str, **kwargs: Any) -> LLMResponse:
        """Sync path without event-loop overhead."""
        return asyncio.run(self.complete(prompt, request_id, **kwargs))
