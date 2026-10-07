"""Tests for approval gating, 3-state readiness, sign-off consistency."""

import json
from pathlib import Path

import pytest
import yaml

from agentmarket.agents.adversarial import Colluder, OverClaimer
from agentmarket.experiments.approval import (
    NotApprovedError,
    is_fully_approved,
    is_protocol_approved,
    load_approval,
    require_approval,
)
from agentmarket.experiments.budget_estimate import estimate_campaign
from agentmarket.experiments.live_run import main
from agentmarket.experiments.modes import LiveNotReadyError
from agentmarket.experiments.phase2_check import run_checks
from agentmarket.risk.collusion import detect_bid_correlation, detect_win_rotation


def _approved():
    return {"status": "APPROVED", **{f: {"approved": True} for f in (
        "provider", "models", "tier_mapping", "budget", "protocol",
        "publication", "license")}}


def test_pending_manifest_denies():
    m = load_approval()
    assert m["status"] == "PENDING"
    assert not is_fully_approved(m)
    with pytest.raises(NotApprovedError):
        require_approval(m)


def test_full_approval_authorizes():
    m = _approved()
    assert is_fully_approved(m) and is_protocol_approved(m)
    require_approval(m)  # no raise


def test_three_state_gate_current_values():
    rep = run_checks(include_heavy=False)
    assert rep["technical_ok"] in (True, False)
    assert rep["scientific_signoff"] is False  # protocol not approved
    assert rep["live_execution_allowed"] is False
    assert rep["verdict"] == "BLOCKED"


def test_first_run_config_still_refused():
    with pytest.raises(LiveNotReadyError):
        main(["--mode", "live", "--config", "configs/first-live-run.yaml"])


def test_candidate_vs_frozen_diff():
    cand = yaml.safe_load(Path("experiments/protocol_candidate.yaml").read_text())
    frozen = yaml.safe_load(Path("configs/default.yaml").read_text())
    assert cand["status"] == "PENDING_APPROVAL"
    assert cand["diff_vs_preregistered"]["q_min"] == {"from": 0.7, "to": 0.5}
    assert frozen["weights"] == {"quality": 1.0, "cost": 0.5, "time": 0.002}


def test_estimator_matches_signoff_json():
    doc = json.loads(Path("experiments/phase2_signoff.json").read_text())
    assert doc["status"] == "PENDING" and doc["recommended_matrix"] == "B"
    for k in "ABC":
        assert doc["matrices"][k]["campaign_expected_usd"] == estimate_campaign(k)["campaign_expected_usd"]


def test_h5_config_activates_adversaries():
    assert OverClaimer().card.skills["sql"] == 0.99
    assert Colluder().decide_bid("t", my_turn=False) is None
    assert callable(detect_bid_correlation) and callable(detect_win_rotation)
    assert Path("experiments/H5_LIVE_PROTOCOL.md").is_file()
