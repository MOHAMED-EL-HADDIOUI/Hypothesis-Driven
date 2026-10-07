"""Readiness-gate, live-original path, H5 config tests."""

import json
from pathlib import Path

from agentmarket.agents.adversarial import Colluder, OverClaimer
from agentmarket.experiments.live_run import main
from agentmarket.experiments.phase2_check import run_checks
from agentmarket.risk.collusion import detect_bid_correlation, detect_win_rotation


def test_phase2_check_reports_blocked_with_reasons():
    rep = run_checks(include_heavy=False)
    assert rep["verdict"] == "BLOCKED"
    assert "provider selection" in rep["blocked"]
    assert "USD budget sign-off" in rep["blocked"]
    assert "protocol freeze sign-off" in rep["blocked"]


def test_live_original_path_runs_fixture(tmp_path):
    rc = main(["--mode", "fixture", "--benchmark", "original-v1", "--tasks", "4",
               "--outdir", str(tmp_path)])
    assert rc == 0
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert m["benchmark_version"] == "original-v1"
    assert m["termination_reason"] == "complete"


def test_h5_config_activates_adversaries():
    assert OverClaimer().card.skills["sql"] == 0.99
    assert Colluder().decide_bid("t", my_turn=False) is None
    assert callable(detect_bid_correlation) and callable(detect_win_rotation)
    assert Path("experiments/H5_LIVE_PROTOCOL.md").is_file()
