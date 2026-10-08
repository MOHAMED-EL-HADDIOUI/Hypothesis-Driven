"""Tier-2 calibration: dataset interface, agreement pipeline, honest status.

Architecture: implemented. Human-labelled dataset: UNAVAILABLE.
Kappa: NOT CLAIMED. This module computes agreement ONLY from supplied
labels and refuses to fabricate them.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agentmarket.oracle.judge import calibration_kappa


@dataclass(frozen=True)
class CalibrationSample:
    """One human-labelled evaluation item."""

    task_id: str
    skill: str
    judge_score: float
    human_score: float
    judge_model: str
    judge_prompt_version: str


@dataclass(frozen=True)
class CalibrationReport:
    """Agreement outcome (never asserts calibration without labels)."""

    judge_model: str
    judge_prompt_version: str
    dataset_version: str
    sample_count: int
    kappa: float | None
    calibrated: bool


def load_dataset(path: str) -> list[CalibrationSample]:
    """Load a human-labelled JSONL dataset (raises if absent/malformed)."""
    try:
        lines = Path(path).read_text().splitlines()
    except OSError as e:
        raise ValueError(f"cannot read calibration dataset: {path}") from e
    rows = [json.loads(line) for line in lines if line.strip()]
    samples = []
    for row in rows:
        for key in ("task_id", "skill", "judge_score", "human_score"):
            if key not in row:
                raise ValueError(f"calibration row missing {key}: {row}")
        samples.append(
            CalibrationSample(
                task_id=str(row["task_id"]),
                skill=str(row["skill"]),
                judge_score=float(row["judge_score"]),
                human_score=float(row["human_score"]),
                judge_model=str(row.get("judge_model", "?")),
                judge_prompt_version=str(row.get("judge_prompt_version", "?")),
            )
        )
    if not samples:
        raise ValueError(f"empty calibration dataset: {path}")
    return samples


def _bin(score: float) -> int:
    return 0 if score < 0.5 else 1


def calibrate(
    samples: list[CalibrationSample], dataset_version: str, kappa_threshold: float = 0.7
) -> CalibrationReport:
    """Compute agreement; calibrated ONLY if kappa meets threshold on labels."""
    if not samples:
        raise ValueError("no calibration samples: kappa NOT CLAIMED")
    first = samples[0]
    kappa = calibration_kappa(
        [_bin(s.human_score) for s in samples], [_bin(s.judge_score) for s in samples]
    )
    return CalibrationReport(
        judge_model=first.judge_model,
        judge_prompt_version=first.judge_prompt_version,
        dataset_version=dataset_version,
        sample_count=len(samples),
        kappa=kappa,
        calibrated=bool(kappa >= kappa_threshold),
    )


def status() -> dict[str, Any]:
    """Honest calibration status for gates and reports."""
    return {
        "architecture": "implemented",
        "dataset_interface": "implemented",
        "scoring_pipeline": "implemented",
        "agreement_computation": "implemented",
        "human_labelled_dataset": "UNAVAILABLE",
        "kappa": "NOT CLAIMED",
        "calibrated": False,
    }
