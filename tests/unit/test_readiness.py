"""Readiness-gate, live-original path, H5 config tests."""

import json
from pathlib import Path

from agentmarket.agents.adversarial import Colluder, OverClaimer
from agentmarket.experiments.approval import load_approval
from agentmarket.experiments.live_run import main
from agentmarket.experiments.phase2_check import run_checks
from agentmarket.risk.collusion import detect_bid_correlation, detect_win_rotation


def test_phase2_check_reports_approved_gates():
    rep = run_checks(include_heavy=False)
    assert rep["technical_ok"] is True
    assert rep["scientific_signoff"] is True
    assert rep["live_execution_allowed"] is True
    assert rep["pilot_allowed"] is True
    assert rep["main_experiment_allowed"] is False  # no real pilot acceptance yet
    assert rep["verdict"] == "PILOT_READY"
    assert rep["blocked"] == []


def test_live_original_path_runs_fixture(tmp_path):
    rc = main(
        [
            "--mode",
            "fixture",
            "--benchmark",
            "original-v1",
            "--tasks",
            "4",
            "--outdir",
            str(tmp_path),
        ]
    )
    assert rc == 0
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert m["benchmark_version"] == "original-v1"
    assert m["termination_reason"] == "complete"


def test_h5_config_activates_adversaries():
    assert OverClaimer().card.skills["sql"] == 0.99
    assert Colluder().decide_bid("t", my_turn=False) is None
    assert callable(detect_bid_correlation) and callable(detect_win_rotation)
    assert Path("experiments/H5_LIVE_PROTOCOL.md").is_file()


def test_real_manifest_approved_with_log():
    m = load_approval()
    assert m["status"] == "APPROVED"
    assert all(
        (m[f] or {}).get("approved", False)
        for f in (
            "provider",
            "models",
            "tier_mapping",
            "budget",
            "protocol",
            "publication",
            "license",
        )
    )
    assert m["signoff_log"] and str(m["signoff_log"][0]["date"]) == "2026-10-07"
