"""Tests for provider catalog, tier matrices, budget estimator."""

import subprocess
import sys
from pathlib import Path

import agentmarket.experiments.budget_estimate as be
import agentmarket.experiments.catalog as cat
from agentmarket.experiments.budget_estimate import estimate_campaign
from agentmarket.experiments.catalog import MATRICES, MODELS


def test_catalog_marks_unknowns():
    assert len(MODELS) >= 6
    required = (
        "provider",
        "model",
        "usd_per_input_k",
        "usd_per_output_k",
        "context_limit",
        "structured_outputs",
        "usage_reporting",
        "source",
        "retrieved",
    )
    for m in MODELS:
        assert all(k in m for k in required)


def test_matrices_cover_tiers_and_judge():
    assert set(MATRICES) == {"A", "B", "C"}
    for mx in MATRICES.values():
        assert set(mx["tiers"]) == {"tiny", "small", "mid", "large"}
        assert "judge" in mx and "rationale" in mx


def test_estimator_zero_network_and_deterministic():
    a = estimate_campaign("B")
    b = estimate_campaign("B")
    assert a == b
    assert a["campaign_expected_usd"] > 0
    assert a["campaign_worst_usd"] >= a["campaign_expected_usd"]
    assert a.get("assumptions")
    src = Path(be.__file__).read_text() + Path(cat.__file__).read_text()
    assert "socket" not in src and "requests" not in src and "urllib" not in src


def test_estimator_cli(tmp_path):
    r = subprocess.run(
        [
            sys.executable,
            "-m",
            "agentmarket.experiments.budget_estimate",
            "--matrix",
            "B",
            "--outdir",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "budget-estimate-B.json").is_file()
