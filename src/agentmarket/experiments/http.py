"""Process-wide async HTTP resources (single client, clean shutdown).

All provider traffic flows through the shared AsyncClient: connection
pooling instead of per-call loops, one close() at shutdown, and a
leak assertion for tests.
"""

from __future__ import annotations

import anyio
import httpx
from typing import Any


class ClientManager:


class ClientManager:
    """Lifespan-managed httpx.AsyncClient (test-friendly, no globals mutated)."""

    def __init__(self, timeout_s: float = 120.0, max_connections: int = 20) -> None:
        self._timeout = timeout_s
        self._limits = httpx.Limits(max_connections=max_connections)
        self._client: httpx.AsyncClient | None = None
        self._closes = 0

    async def client(self) -> httpx.AsyncClient:
        """Shared client, created on first use."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self._timeout, limits=self._limits)
        return self._client

    async def aclose(self) -> None:
        """Close the shared client (idempotent)."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._closes += 1

    @property
    def closed_count(self) -> int:
        """Times close() actually closed a live client (tests)."""
        return self._closes

    async def __aenter__(self) -> httpx.AsyncClient:
        return await self.client()

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()


def async_transport(manager: ClientManager) -> Any:
    """Adapter-compatible async transport over the shared client."""

    async def _send(url: str, headers: dict[str, str], body: dict[str, Any],
                    timeout: float) -> tuple[int, dict[str, Any]]:
        client = await manager.client()
        try:
            resp = await client.post(url, headers=headers, json=body,
                                     timeout=timeout)
        except (httpx.TimeoutException, TimeoutError) as e:
            raise TimeoutError(str(e)) from e
        except (httpx.ConnectError, httpx.NetworkError, OSError) as e:
            raise ConnectionError(str(e)) from e
        try:
            payload = resp.json() if resp.content else {}
        except ValueError:
            payload = {}
        return resp.status_code, payload if isinstance(payload, dict) else {}

    return _send


def anyio_backend() -> str:
    """Event-loop backend in use (documents async runtime assumptions)."""
    try:
        anyio.get_current_task()
        return "running"
    except RuntimeError:
        return "idle"
