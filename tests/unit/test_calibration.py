"""Tests for calibration honesty (no labels => no claims)."""

import json

import pytest

from agentmarket.oracle.calibration import calibrate, load_dataset, status


def test_calibration_computes_on_real_labels(tmp_path):
    rows = [
        {
            "task_id": f"t{i}",
            "skill": "sql",
            "judge_score": 0.9 if i % 2 == 0 else 0.1,
            "human_score": 0.9 if i % 2 == 0 else 0.1,
            "judge_model": "m",
            "judge_prompt_version": "JUDGE-v1",
        }
        for i in range(10)
    ]
    path = tmp_path / "labels.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows))
    samples = load_dataset(str(path))
    report = calibrate(samples, "test-v1")
    assert report.kappa == 1.0 and report.calibrated is True
    assert report.sample_count == 10


def test_calibration_refuses_without_labels():
    with pytest.raises(ValueError):
        calibrate([], "empty")
    with pytest.raises(ValueError):
        load_dataset("/nonexistent-labels.jsonl")


def test_status_never_claims_calibration():
    st = status()
    assert st["calibrated"] is False
    assert st["kappa"] == "NOT CLAIMED"
    assert st["human_labelled_dataset"] == "UNAVAILABLE"
