"""Real provider adapters (OpenAI, Anthropic) behind ProviderAdapter.

Zero-network by default: every adapter requires an explicit transport
callable; without one it raises instead of connecting. The experiment
engine never imports SDK objects — only LLMResponse/ProviderAdapter.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from agentmarket.agents.provider import LLMResponse, ProviderAdapter

# Transport: (url, headers, json-body, timeout_s) -> (http_status, parsed_json)
Transport = Callable[[str, dict[str, str], dict[str, Any], float], tuple[int, dict[str, Any]]]

RETRYABLE = frozenset({"timeout", "rate_limit", "transient"})


class NoTransportError(Exception):
    """Adapter invoked without a transport: refuses to connect."""


class CredentialError(Exception):
    """Missing/unusable credential (value never included)."""


def is_retryable(error_type: str | None) -> bool:
    """Retry only safely-retryable classes."""
    return error_type in RETRYABLE


def classify_status(status: int, payload: dict[str, Any]) -> str:
    """Map HTTP status + provider error body to a stable error class."""
    err = payload.get("error", {}) if isinstance(payload.get("error"), dict) else {}
    code = str(err.get("code", "") or err.get("type", ""))
    if status == 429:
        return "rate_limit"
    if status in (500, 502, 503, 529):
        return "transient"
    if status == 408 or status == 425:
        return "timeout"
    if "context" in code and ("length" in code or "window" in code or "long" in code):
        return "context_overflow"
    if "context_length_exceeded" in code:
        return "context_overflow"
    if status == 400:
        return "permanent"
    if status in (401, 403):
        return "permanent"
    return "transient" if status >= 500 else "permanent"


def redact_api_keys(obj: Any) -> Any:
    """Deep-scrub credential material (keys, tokens, bearer strings)."""
    if isinstance(obj, dict):
        return {k: ("***" if _looks_secret(k) else redact_api_keys(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_api_keys(v) for v in obj]
    if isinstance(obj, str):
        return re.sub(r"sk-[A-Za-z0-9-_]+", "***", re.sub(r"Bearer\s+\S+", "Bearer ***", obj))
    return obj


def _looks_secret(key: str) -> bool:
    k = key.lower().replace("-", "_")
    return (
        k in ("api_key", "apikey", "x_api_key")
        or "token" in k
        or "secret" in k
        or k == "authorization"
    )


class _BaseAdapter:
    """Shared transport invocation, timing, and failure normalization."""

    provider_name = "unknown"

    def __init__(
        self,
        model: str,
        tier: str,
        api_key: str | None = None,
        transport: Transport | None = None,
        timeout_s: float = 120.0,
    ) -> None:
        self.model = model
        self.tier = tier
        self._api_key = api_key or ""
        self._transport = transport
        self.timeout_s = timeout_s

    def _headers(self) -> dict[str, str]:
        raise NotImplementedError

    def _url(self) -> str:
        raise NotImplementedError

    def _body(self, prompt: str) -> dict[str, Any]:
        raise NotImplementedError

    def _parse_ok(self, payload: dict[str, Any]) -> tuple[str, int, int, str]:
        raise NotImplementedError

    async def _acall_once(self, prompt: str, request_id: str) -> LLMResponse:
        base: dict[str, Any] = {
            "request_id": request_id,
            "provider": self.provider_name,
            "model": self.model,
            "tier": self.tier,
            "input_text": prompt,
        }
        if self._transport is None:
            raise NoTransportError(
                f"{self.provider_name}: no transport configured; refusing network"
            )
        start = time.perf_counter()
        try:
            outcome = self._transport(
                self._url(), self._headers(), self._body(prompt), self.timeout_s
            )
            if inspect.isawaitable(outcome):
                outcome = await outcome
            status, payload = outcome
        except TimeoutError as e:
            raise _TransportError("timeout", redact_api_keys(str(e))) from e
        except ConnectionError as e:
            raise _TransportError("transient", redact_api_keys(str(e))) from e
        except OSError as e:
            raise _TransportError("transient", redact_api_keys(str(e))) from e
        latency_ms = (time.perf_counter() - start) * 1000.0
        if status != 200:
            return LLMResponse.failure(
                classify_status(status, payload), latency_ms=latency_ms, **base
            )
        try:
            text, n_in, n_out, finish = self._parse_ok(payload)
        except (KeyError, IndexError, TypeError, ValueError):
            return LLMResponse.failure("malformed", latency_ms=latency_ms, **base)
        except LookupError:
            return LLMResponse.failure("unknown_usage", latency_ms=latency_ms, **base)
        if not isinstance(n_in, int) or not isinstance(n_out, int):
            return LLMResponse.failure("unknown_usage", latency_ms=latency_ms, **base)
        return LLMResponse.ok(
            output_text=text,
            input_tokens=n_in,
            output_tokens=n_out,
            latency_ms=latency_ms,
            finish_reason=finish,
            **base,
        )

    async def complete(self, prompt: str, request_id: str, **kwargs: Any) -> LLMResponse:
        """Single attempt (retry orchestration lives in the caller)."""
        max_retries = int(kwargs.get("max_retries", 0))
        attempt, last = 0, None
        while True:
            try:
                resp = await self._acall_once(prompt, request_id)
            except _TransportError as e:
                resp = LLMResponse.failure(
                    e.kind,
                    **{
                        "request_id": request_id,
                        "provider": self.provider_name,
                        "model": self.model,
                        "tier": self.tier,
                        "input_text": prompt,
                    },
                )
            if (
                resp.error_type is None
                or not is_retryable(resp.error_type)
                or attempt >= max_retries
            ):
                return replace(resp, retry_count=attempt)
            attempt += 1
            last = resp
        return last  # pragma: no cover

    def complete_sync(self, prompt: str, request_id: str, **kwargs: Any) -> LLMResponse:
        """Sync convenience."""
        return asyncio.run(self.complete(prompt, request_id, **kwargs))


class _TransportError(Exception):
    """Transport-level failure carrying a stable error kind."""

    def __init__(self, kind: str, detail: str = "") -> None:
        super().__init__(detail)
        self.kind = kind


class OpenAIAdapter(_BaseAdapter, ProviderAdapter):
    """OpenAI Chat Completions adapter (temperature 0, JSON-friendly)."""

    provider_name = "openai"
    base_url = "https://api.openai.com/v1"

    def _headers(self) -> dict[str, str]:
        if not self._api_key:
            raise CredentialError("openai: missing API key (set OPENAI_API_KEY)")
        return {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

    def _url(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _body(self, prompt: str) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
        }

    def _parse_ok(self, payload: dict[str, Any]) -> tuple[str, int, int, str]:
        choice = payload["choices"][0]
        usage = payload.get("usage", {})
        if "prompt_tokens" not in usage or "completion_tokens" not in usage:
            raise LookupError("usage missing")
        return (
            str(choice["message"]["content"]),
            int(usage["prompt_tokens"]),
            int(usage["completion_tokens"]),
            str(choice.get("finish_reason", "stop")),
        )


class AnthropicAdapter(_BaseAdapter, ProviderAdapter):
    """Anthropic Messages adapter (temperature 0)."""

    provider_name = "anthropic"
    base_url = "https://api.anthropic.com"

    def _headers(self) -> dict[str, str]:
        if not self._api_key:
            raise CredentialError("anthropic: missing API key (set ANTHROPIC_API_KEY)")
        return {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

    def _url(self) -> str:
        return f"{self.base_url}/v1/messages"

    def _body(self, prompt: str) -> dict[str, Any]:
        return {
            "model": self.model,
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
        }

    def _parse_ok(self, payload: dict[str, Any]) -> tuple[str, int, int, str]:
        text = str(payload["content"][0]["text"])
        usage = payload.get("usage", {})
        if "input_tokens" not in usage or "output_tokens" not in usage:
            raise LookupError("usage missing")
        return (
            text,
            int(usage["input_tokens"]),
            int(usage["output_tokens"]),
            str(payload.get("stop_reason", "end_turn")),
        )


def api_key_from_env(provider: str) -> str:
    """Credential resolution: environment ONLY (never YAML/source/logs)."""
    var = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "google": "GOOGLE_API_KEY",
    }.get(provider)
    if var is None:
        raise CredentialError(f"unknown provider {provider}")
    value = os.environ.get(var, "")
    if not value:
        raise CredentialError(f"missing credential: {var} is not set")
    return value


def urllib_transport() -> Transport:
    """Stdlib HTTPS transport (constructed ONLY on the live path).

    Raises TimeoutError / ConnectionError / OSError on failure so the
    adapter normalizes them; HTTP error bodies are parsed as JSON when
    possible, otherwise classified by status code.
    """

    def send(
        url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
    ) -> tuple[int, dict[str, Any]]:
        data = json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                try:
                    payload = json.loads(raw) if raw else {}
                except ValueError:
                    payload = {}
                return resp.status, payload if isinstance(payload, dict) else {}
        except urllib.error.HTTPError as e:
            try:
                payload = json.loads(e.read().decode("utf-8", errors="replace") or "{}")
            except ValueError:
                payload = {}
            return e.code, payload if isinstance(payload, dict) else {}
        except TimeoutError:
            raise
        except (ConnectionError, OSError):
            raise

    return send


def build_adapter(
    provider: str, model: str, tier: str, api_key: str, timeout_s: float = 120.0
) -> ProviderAdapter:
    """Construct the real adapter for a provider (live path only).

    Google has no REST adapter in this build: requesting one raises instead
    of substituting another model.
    """
    transport = urllib_transport()
    if provider == "openai":
        return OpenAIAdapter(
            model=model, tier=tier, api_key=api_key, transport=transport, timeout_s=timeout_s
        )
    if provider == "anthropic":
        return AnthropicAdapter(
            model=model, tier=tier, api_key=api_key, transport=transport, timeout_s=timeout_s
        )
    raise CredentialError(f"no adapter registered for provider {provider}: refusing substitution")
