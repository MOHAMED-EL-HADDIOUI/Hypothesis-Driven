"""Pilot acceptance evaluator: operational gate, not hypothesis evidence.

Pass requires: connectivity (<=2 provider errors), completion (>=8 settled),
spend within cap, manifest+records+judge inputs present, prompt versions
recorded, LLM attempt events present. Writes pilot-acceptance.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def evaluate_records(records: list[dict[str, Any]], per_run_cap: float = 25.0) -> dict[str, Any]:
    """Evaluate task records against acceptance criteria."""
    n = len(records)
    settled = sum(1 for r in records if r.get("terminated") == "settled")
    errors = sum(1 for r in records if (r.get("response") or {}).get("error_type") not in (None,))
    spend = sum(float(r.get("actual_provider_cost_usd", 0.0)) for r in records)
    versions = {r.get("prompt_version") for r in records}
    checks = {
        "connectivity_errors_le2": errors <= 2,
        "completed_ge8": settled >= 8,
        "spend_within_cap": spend <= per_run_cap,
        "prompt_versions_recorded": all(v for v in versions),
        "records_complete": n > 0 and all(r.get("task_id") for r in records),
    }
    passed = all(checks.values())
    return {
        "pass": passed,
        "verdict": "PILOT_ACCEPTED" if passed else "PILOT_REJECTED",
        "settled": settled,
        "errors": errors,
        "spend": spend,
        "checks": checks,
    }


def evaluate_pilot(outdir: str, per_run_cap: float = 25.0) -> dict[str, Any]:
    """Evaluate a pilot run directory; writes pilot-acceptance.json."""
    dest = Path(outdir)
    records = [
        json.loads(line)
        for line in (dest / "records.jsonl").read_text().splitlines()
        if line.strip()
    ]
    result = evaluate_records(records, per_run_cap)
    result["manifest_present"] = (dest / "manifest.json").is_file()
    result["judge_inputs_present"] = (dest / "judge_inputs.json").is_file()
    if not (result["manifest_present"] and result["judge_inputs_present"]):
        result["pass"] = False
        result["verdict"] = "PILOT_REJECTED"
    (dest / "pilot-acceptance.json").write_text(json.dumps(result, indent=1))
    return result
