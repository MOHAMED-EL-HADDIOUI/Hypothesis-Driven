"""Live preflight: verify everything BEFORE any provider request.

Prints the canonical human report; raises LiveNotReadyError in strict mode
unless every row passes. Never reveals secrets (presence only).
"""

from __future__ import annotations

import os
from typing import Any

from agentmarket.experiments.approval import is_fully_approved
from agentmarket.experiments.benchmark_gate import (
    BenchmarkBlockedError,
    verify_original_v1,
    verify_rep_v1,
)
from agentmarket.experiments.modes import LiveNotReadyError
from agentmarket.oracle.prompts import PROMPT_VERSIONS


def _cred_status(cfg: dict[str, Any]) -> str:
    if cfg.get("mode") != "live":
        return "NOT CHECKED / NOT USED"

    provider = ((cfg.get("provider") or {}).get("name")) or ""
    var = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "google": "GOOGLE_API_KEY",
    }.get(provider, "")
    if not var:
        return "BLOCKED (unknown provider)"
    return "PRESENT (value redacted)" if os.environ.get(var) else "BLOCKED (missing)"


def preflight(
    cfg: dict[str, Any], approval: dict[str, Any], strict: bool = False
) -> dict[str, Any]:
    """Evaluate preflight rows; raise in strict mode unless all pass."""
    bench = ((cfg.get("experiment") or {}).get("benchmark")) or cfg.get("benchmark")
    try:
        if bench == "replication-v1":
            verify_rep_v1()
        elif bench == "original-v1":
            verify_original_v1()
        bench_row: str = "PASS" if bench else "BLOCKED"
    except BenchmarkBlockedError:
        bench_row = "BLOCKED"
    pricing = cfg.get("pricing", {}) or {}
    pricing_row = "PASS" if pricing.get("version") else "BLOCKED"
    models = cfg.get("models", {}) or {}
    judge = cfg.get("judge") or models.get("judge")
    judge_row = "PASS" if judge else "BLOCKED"
    rows = [
        (
            "Protocol:",
            "BLOCKED"
            if not (approval.get("protocol") or {}).get("approved", False)
            else "APPROVED",
        ),
        (
            "Provider:",
            "BLOCKED"
            if not (approval.get("provider") or {}).get("approved", False)
            else "APPROVED",
        ),
        (
            "Models:",
            "BLOCKED" if not (approval.get("models") or {}).get("approved", False) else "APPROVED",
        ),
        (
            "Budget:",
            "BLOCKED" if not (approval.get("budget") or {}).get("approved", False) else "APPROVED",
        ),
        ("Benchmark:", bench_row),
        ("Pricing:", pricing_row),
        ("Judge:", judge_row),
        ("Credentials:", _cred_status(cfg)),
        ("Confirmation:", "BLOCKED" if not cfg.get("confirm_live_spend", False) else "CONFIRMED"),
    ]
    denied = any(
        v not in ("PASS", "APPROVED", "CONFIRMED", "PRESENT (value redacted)") for _, v in rows
    )
    if not is_fully_approved(approval):
        denied = True
    human = (
        "LIVE PREFLIGHT\n---------------\n"
        + "\n".join(f"{name:<15} {val}" for name, val in rows)
        + "\n\nRESULT: "
        + ("LIVE EXECUTION DENIED" if denied else "LIVE EXECUTION ALLOWED")
    )
    report = {
        "rows": dict(rows),
        "result": "LIVE EXECUTION DENIED" if denied else "LIVE EXECUTION ALLOWED",
        "human": human,
        "prompt_versions": dict(PROMPT_VERSIONS),
    }
    if strict and denied:
        raise LiveNotReadyError(human)
    return report
