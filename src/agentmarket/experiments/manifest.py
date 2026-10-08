"""Immutable run manifest (auto-generated, never manual)."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from typing import Any


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10, check=False
        )
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def build_manifest(
    run_id: str,
    protocol_version: str,
    config_hash: str,
    benchmark_version: str,
    benchmark_checksum: str,
    task_ids: list[str],
    seed: int,
    provider: str,
    models: dict[str, Any],
    pricing_version: str,
    judge_version: str,
    budget_limit_usd: float,
    actual_spend_usd: float,
    termination_reason: str,
    software_version: str,
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Assemble the manifest dict (caller writes it next to results)."""
    return {
        "run_id": run_id,
        "protocol_version": protocol_version,
        "git_commit": _git_commit(),
        "config_hash": config_hash,
        "benchmark_version": benchmark_version,
        "benchmark_checksum": benchmark_checksum,
        "task_ids": list(task_ids),
        "seed": seed,
        "provider": provider,
        "models": dict(models),
        "pricing_version": pricing_version,
        "judge_version": judge_version,
        "budget_limit_usd": budget_limit_usd,
        "actual_spend_usd": actual_spend_usd,
        "termination_reason": termination_reason,
        "software_version": software_version,
        "timestamp": timestamp or datetime.now(UTC).isoformat(),
    }


def config_hash_of(obj: Any) -> str:
    """Stable hash of a config dict."""
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]
