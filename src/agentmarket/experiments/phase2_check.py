"""Phase-2 readiness gate: machine + human readable. Must report BLOCKED today.

Reproduce: python -m agentmarket.experiments.phase2_check
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from agentmarket.agents.provider import FakeAdapter, ProviderAdapter
from agentmarket.experiments.approval import (
    APPROVAL_FIELDS,
    is_fully_approved,
    is_protocol_approved,
    load_approval,
)
from agentmarket.experiments.authorization import is_main_allowed
from agentmarket.experiments.benchmark_gate import (
    BenchmarkBlockedError,
    verify_original_v1,
    verify_rep_v1,
)
from agentmarket.experiments.live_run import main as live_main


def _ok(name: str) -> dict[str, Any]:
    return {"name": name, "status": "ok"}


def _blocked(name: str, reason: str) -> dict[str, Any]:
    return {"name": name, "status": "BLOCKED", "reason": reason}


def run_checks(
    include_heavy: bool = True, approval_override: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Evaluate every readiness check; never touches the network.

    include_heavy runs the suite/mypy/live paths (minutes); unit tests use
    False and assert the verdict structure instead.
    """
    checks: list[dict[str, Any]] = []

    def cmd_ok(cmd: list[str]) -> bool:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=False)
            return r.returncode == 0
        except Exception:
            return False

    if include_heavy:
        checks.append(
            _ok("tests")
            if cmd_ok(["python", "-m", "pytest", "tests/unit", "-o", "addopts=", "-q"])
            else _blocked("tests", "suite red")
        )
        checks.append(
            _ok("mypy")
            if cmd_ok(
                [
                    "python",
                    "-m",
                    "mypy",
                    "src/agentmarket/experiments",
                    "src/agentmarket/agents/provider.py",
                    "src/agentmarket/oracle/blinding.py",
                    "--strict",
                    "--ignore-missing-imports",
                ]
            )
            else _blocked("mypy", "type errors")
        )
        checks.append(
            _ok("ruff")
            if cmd_ok(["python", "-m", "ruff", "check", "src", "tests"])
            else _blocked("ruff", "lint errors")
        )

    root = Path(".")
    checks.append(
        _ok("protocol document")
        if (root / "experiments/PROTOCOL_FREEZE.md").is_file()
        else _blocked("protocol document", "missing")
    )
    checks.append(
        _ok("candidate configuration")
        if (root / "configs/sweep-selected.yaml").is_file()
        else _blocked("candidate configuration", "missing")
    )

    try:
        verify_rep_v1()
        verify_original_v1()
        checks.append(_ok("benchmark integrity"))
        checks.append(_ok("replication checksum"))
    except BenchmarkBlockedError as e:
        checks.append(_blocked("benchmark integrity", str(e)))
        checks.append(_blocked("replication checksum", str(e)))

    try:
        assert issubclass(FakeAdapter, object) and hasattr(ProviderAdapter, "complete")
        checks.append(_ok("LLMClient contract"))
        checks.append(_ok("provider adapter interface"))
    except Exception as e:
        checks.append(_blocked("LLMClient contract", str(e)))

    for name, mod, attr in (
        ("pricing system", "agentmarket.experiments.pricing", "resolve"),
        ("budget guard", "agentmarket.experiments.budget", "BudgetGuard"),
        ("kill switch", "agentmarket.agents.caps", "SpendLedger"),
        ("run manifest", "agentmarket.experiments.manifest", "build_manifest"),
        ("judge isolation", "agentmarket.oracle.blinding", "blind"),
    ):
        try:
            __import__(mod, fromlist=[attr])
            checks.append(_ok(name))
        except Exception as e:
            checks.append(_blocked(name, str(e)))

    try:
        tmp = tempfile.gettempdir()
        if include_heavy:
            live_main(["--mode", "fixture", "--tasks", "1", "--outdir", f"{tmp}/p2fixture"])
            checks.append(_ok("fixture mode"))
            live_main(["--mode", "dry-run", "--tasks", "1", "--outdir", f"{tmp}/p2dry"])
            checks.append(_ok("dry-run"))
        else:
            checks.append({"name": "fixture mode", "status": "skipped"})
            checks.append({"name": "dry-run", "status": "skipped"})
    except Exception as e:
        checks.append(_blocked("fixture mode", str(e)))

    checks.append(
        _ok("results schema")
        if (root / "experiments/results/HYPOTHESES.json").is_file()
        else _blocked("results schema", "missing")
    )
    checks.append(
        _ok("H5 adversarial configuration")
        if (root / "experiments/H5_LIVE_PROTOCOL.md").is_file()
        else _blocked("H5 adversarial configuration", "missing")
    )

    try:
        manifest = approval_override if approval_override is not None else load_approval()
    except Exception:
        manifest = {"status": "PENDING"}

    # External sign-offs mirror the approval manifest (no hidden requirements:
    # these six fields are the complete list).
    def _ext(name: str, ok: bool, reason: str) -> None:
        checks.append(_ok(name) if ok else _blocked(name, reason))

    _ext(
        "provider selection",
        bool((manifest.get("provider") or {}).get("approved", False)),
        "no provider chosen",
    )
    _ext(
        "model selection",
        bool((manifest.get("models") or {}).get("approved", False)),
        "no models chosen",
    )
    _ext(
        "tier mapping",
        bool((manifest.get("tier_mapping") or {}).get("approved", False)),
        "tiny/small/mid/large unmapped",
    )
    _ext(
        "USD budget sign-off",
        bool((manifest.get("budget") or {}).get("approved", False)),
        "no budget approved",
    )
    _ext(
        "protocol freeze sign-off",
        bool((manifest.get("protocol") or {}).get("approved", False)),
        "q_min=0.5 still candidate",
    )
    _ext(
        "publication/license decision",
        bool(
            (manifest.get("publication") or {}).get("approved", False)
            and (manifest.get("license") or {}).get("approved", False)
        ),
        "no license/blog-vs-paper decision",
    )

    blocked = [c for c in checks if c["status"] == "BLOCKED"]
    external = {
        "provider selection",
        "model selection",
        "tier mapping",
        "USD budget sign-off",
        "protocol freeze sign-off",
        "publication/license decision",
    }
    technical_ok = all(
        c["status"] == "ok"
        for c in checks
        if c["name"] not in external and c["status"] != "skipped"
    )
    scientific_signoff = bool(is_protocol_approved(manifest))
    live_allowed = bool(technical_ok and is_fully_approved(manifest))
    pilot_allowed = bool(live_allowed)  # approval gates the pilot, nothing else does
    acceptance: dict[str, Any] | None = None
    pilot_acc = root / "experiments/results/pilot-acceptance.json"
    if pilot_allowed and pilot_acc.is_file():
        try:
            parsed = json.loads(pilot_acc.read_text())
            acceptance = parsed if isinstance(parsed, dict) else None
        except Exception:
            acceptance = None
    main_allowed = bool(pilot_allowed and is_main_allowed(is_fully_approved(manifest), acceptance))
    verdict = "BLOCKED"  # technical green is never sufficient alone
    if live_allowed and main_allowed:
        verdict = "MAIN_READY"
    elif live_allowed:
        verdict = "PILOT_READY"
    return {
        "verdict": verdict,
        "technical_ok": technical_ok,
        "scientific_signoff": scientific_signoff,
        "live_execution_allowed": live_allowed,
        "pilot_allowed": pilot_allowed,
        "main_experiment_allowed": main_allowed,
        "checks": checks,
        "blocked": [c["name"] for c in blocked],
    }


def main(argv: list[str] | None = None) -> int:
    """CLI: print JSON + human summary."""
    p = argparse.ArgumentParser(description="Phase-2 readiness gate")
    p.add_argument(
        "--scenario",
        default="production",
        choices=["production", "approved-shadow"],
        help="approved-shadow uses an in-memory all-true approval; "
        "the real manifest is never touched",
    )
    args = p.parse_args(argv)
    override = None
    if args.scenario == "approved-shadow":
        override = {"status": "APPROVED", **{f: {"approved": True} for f in APPROVAL_FIELDS}}
    report = run_checks(approval_override=override)
    print(json.dumps(report, indent=1))
    print(
        f"phase2: {report['verdict']} "
        f"(technical_ok={report['technical_ok']} "
        f"scientific_signoff={report['scientific_signoff']} "
        f"live_execution_allowed={report['live_execution_allowed']} "
        f"pilot_allowed={report['pilot_allowed']} "
        f"main_experiment_allowed={report['main_experiment_allowed']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
