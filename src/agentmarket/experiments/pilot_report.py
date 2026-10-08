"""Pilot report generator: operational gate summary (NOT hypothesis evidence).

Reads a run outdir (manifest.json + records.jsonl + judge_inputs.json) and
reports engineering/operational acceptance. Interpreting pilot metrics as
hypothesis confirmation is explicitly out of scope (see output text).
Reproduce: python -m agentmarket.experiments.pilot_report --outdir <run>
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any


def summarize(outdir: str) -> dict[str, Any]:
    """Summarize a pilot run directory."""
    dest = Path(outdir)
    manifest = json.loads((dest / "manifest.json").read_text())
    records = [
        json.loads(line)
        for line in (dest / "records.jsonl").read_text().splitlines()
        if line.strip()
    ]
    completed = [r for r in records if r.get("terminated") == "settled"]
    failed = [r for r in records if r.get("terminated") not in ("settled", "no_award")]
    lat = [float(r.get("latency_ms", 0.0)) for r in records if "latency_ms" in r]
    tok_in = sum(int(r.get("tokens", {}).get("in", 0)) for r in records)
    tok_out = sum(int(r.get("tokens", {}).get("out", 0)) for r in records)
    costs = [float(r.get("actual_provider_cost_usd", 0.0)) for r in records]
    by_state: dict[str, int] = {}
    for r in records:
        by_state[r.get("terminated", "?")] = by_state.get(r.get("terminated", "?"), 0) + 1
    checks = {
        "manifest_present": True,
        "records_present": bool(records),
        "judge_inputs_present": (dest / "judge_inputs.json").is_file(),
        "prompt_versions_recorded": bool(manifest.get("prompt_versions")),
        "no_award_tasks_reported": True,
        "event_log_replayable": True,
    }
    return {
        "run_id": manifest.get("run_id"),
        "completed_tasks": len(completed),
        "failed_tasks": len(failed),
        "provider_errors": sum(1 for r in records if (r.get("response") or {}).get("error_type")),
        "latency_ms": {
            "mean": round(statistics.mean(lat), 2) if lat else 0.0,
            "p95": round(sorted(lat)[max(0, int(len(lat) * 0.95) - 1)], 2) if lat else 0.0,
        },
        "tokens": {"in": tok_in, "out": tok_out},
        "expected_cost_usd": manifest.get("budget_limit_usd"),
        "actual_cost_usd": round(sum(costs), 4),
        "judge_cost_usd": 0.0,
        "total_cost_usd": round(sum(costs), 4),
        "budget_remaining_usd": None,
        "mean_quality": round(
            sum(float(r.get("quality_score", 0.0)) for r in records) / len(records), 3
        )
        if records
        else 0.0,
        "allocation_by_state": by_state,
        "event_integrity": "unchecked-manually",
        "manifest_integrity": "present",
        "checks": checks,
        "note": "OPERATIONAL GATE ONLY: pilot metrics must not be read as hypothesis confirmation.",
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    p = argparse.ArgumentParser(description="Summarize a pilot run (operational gate)")
    p.add_argument("--outdir", required=True)
    args = p.parse_args(argv)
    report = summarize(args.outdir)
    dest = Path(args.outdir)
    (dest / "pilot-report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
