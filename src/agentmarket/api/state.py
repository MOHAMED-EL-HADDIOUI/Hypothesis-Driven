"""Shared API state: one lifecycle singleton per process."""

from __future__ import annotations

from agentmarket.market.lifecycle import MarketLifecycle

lifecycle = MarketLifecycle()


def reset() -> None:
    """Reset singleton (tests only)."""
    global lifecycle  # noqa: PLW0603 - singleton reset for tests
    lifecycle = MarketLifecycle()
