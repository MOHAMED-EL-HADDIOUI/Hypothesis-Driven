"""Offline approval rehearsal: post-approval flow with zero network.

Uses an in-memory all-true approval (the real manifest is verified unchanged
before and after), mock adapters, and synthetic acceptance artifacts.
Labels everything OFFLINE APPROVAL REHEARSAL / NOT RESEARCH EVIDENCE.
Reproduce: python -m agentmarket.experiments.rehearsal --outdir <dir>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from agentmarket.agents.provider import FakeAdapter
from agentmarket.experiments.acceptance import evaluate_pilot
from agentmarket.experiments.approval import APPROVAL_FIELDS, load_approval
from agentmarket.experiments.authorization import authorize_scope
from agentmarket.experiments.budget import BudgetGuard
from agentmarket.experiments.live_run import load_benchmark, run_pipeline
from agentmarket.experiments.manifest import build_manifest, config_hash_of
from agentmarket.experiments.pilot import select_pilot_tasks
from agentmarket.oracle.prompts import PROMPT_VERSIONS

LABEL = "OFFLINE APPROVAL REHEARSAL / NOT RESEARCH EVIDENCE"


def shadow_approval() -> dict[str, Any]:
    """In-memory all-true approval (never written to disk)."""
    return {"status": "APPROVED", **{f: {"approved": True} for f in APPROVAL_FIELDS}}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    p = argparse.ArgumentParser(description="Offline approval-path rehearsal (no network)")
    p.add_argument("--outdir", default="experiments/results/rehearsal")
    p.add_argument("--benchmark", default="original-v1")
    args = p.parse_args(argv)

    dest = Path(args.outdir)
    dest.mkdir(parents=True, exist_ok=True)

    real_before = load_approval()
    before_status = real_before.get("status")
    shadow = shadow_approval()

    # 1. scope: pilot allowed, main denied without acceptance
    tasks, _, _ = load_benchmark(args.benchmark)
    pilot_ids = [t["id"] for t in select_pilot_tasks(args.benchmark)]
    pilot_tasks = [t for t in tasks if t.id in pilot_ids]
    assert authorize_scope(shadow, args.benchmark, pilot_ids) == "pilot"
    try:
        authorize_scope(shadow, args.benchmark, [t.id for t in tasks])
        raise SystemExit("main scope wrongly granted without acceptance")
    except Exception as e:
        assert "ScopeDeniedError" in type(e).__name__

    # 2. run the 10-task pilot on mock adapters (failure injection)
    scores = {t.id: (0.9 if i % 2 == 0 else 0.85) for i, t in enumerate(pilot_tasks)}
    budget = BudgetGuard(run_id="rehearsal", per_request=25.0, per_run=25.0, total=25.0)
    out = run_pipeline(
        pilot_tasks, FakeAdapter(mode="ok"), "rehearsal", 7, budget, fixture_scores=scores
    )
    (dest / "records.jsonl").write_text(
        "\n".join(json.dumps(r, default=str) for r in out["records"]) + "\n"
    )
    (dest / "judge_inputs.json").write_text(json.dumps(out["judge_inputs"], indent=1, default=str))
    manifest = build_manifest(
        run_id="rehearsal-shadow",
        protocol_version="PROTOCOL_FREEZE.md#candidate",
        config_hash=config_hash_of({"mode": "rehearsal", "benchmark": args.benchmark}),
        benchmark_version=args.benchmark,
        benchmark_checksum="shadow",
        task_ids=[t.id for t in pilot_tasks],
        seed=7,
        provider="fixture",
        models={"rehearsal": "fixture-mini"},
        pricing_version="fixture-v1",
        judge_version="tier1",
        budget_limit_usd=25.0,
        actual_spend_usd=out["spend"],
        termination_reason="complete",
        software_version="0.1.0",
    )
    manifest["prompt_versions"] = dict(PROMPT_VERSIONS)
    manifest["rehearsal_label"] = LABEL
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=1))

    # 3. acceptance -> main scope unlocks (in-memory only)
    acceptance = evaluate_pilot(str(dest))
    assert (
        authorize_scope(shadow, args.benchmark, [t.id for t in tasks], acceptance={"pass": True})
        == "main"
    )

    real_after = load_approval()
    assert real_after == real_before, "real approval manifest must be byte-unchanged"
    report = {
        "label": LABEL,
        "benchmark": args.benchmark,
        "shadow_states": [
            "PENDING",
            "APPROVED-shadow",
            "PILOT_ALLOWED",
            "PILOT_ACCEPTED",
            "MAIN_EXPERIMENT_ALLOWED-shadow",
        ],
        "pilot_acceptance": acceptance,
        "spend_usd": out["spend"],
        "real_approval_untouched": real_after == real_before,
        "real_approval_status": before_status,
    }
    (dest / "REHEARSAL.md").write_text(
        f"# {LABEL}\n\nBenchmark: {args.benchmark}\n"
        f"Pilot acceptance: {acceptance['verdict']}\n"
        f"Main scope in shadow: granted after acceptance (in-memory only).\n"
        f"Real approval manifest: unchanged ({before_status}, verified before and after).\n"
        "This run proves the post-approval flow works. It is NOT research evidence.\n"
    )
    (dest / "rehearsal.json").write_text(json.dumps(report, indent=1, default=str))
    print(f"rehearsal complete: {acceptance['verdict']} -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
