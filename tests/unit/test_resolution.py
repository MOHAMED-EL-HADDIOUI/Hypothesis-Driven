"""Tests for catalog tiers/availability, resolution, judge separation."""

import pytest

from agentmarket.experiments.catalog import (
    BY_MODEL,
    MATRICES,
    MODELS,
    ModelUnavailableError,
    require_available,
)
from agentmarket.experiments.resolution import (
    ResolutionError,
    check_judge_separation,
    resolve_tier,
)


def test_tier_field_and_availability():
    assert len(MODELS) >= 6
    for m in MODELS:
        assert "tier_candidates" in m and "availability_status" in m
    assert BY_MODEL[("google", "gemini-3.1-pro")]["availability_status"] != "AVAILABLE"


def test_invalid_model_blocks():
    with pytest.raises(ModelUnavailableError):
        require_available("google", "gemini-nope-99")


def test_resolution_chain_exact():
    cfg = {
        "tiers": {"tiny": {"provider": "openai", "model": "gpt-4o-mini"}},
        "pricing": {
            "version": "v-test",
            "openai": {
                "gpt-4o-mini": {"v-test": {"usd_per_input_k": 0.15, "usd_per_output_k": 0.6}}
            },
        },
    }
    approved = {"tiny": True}
    r = resolve_tier("tiny", cfg, approved)
    assert (r.provider, r.model) == ("openai", "gpt-4o-mini")
    assert r.price["usd_per_input_k"] == 0.15
    with pytest.raises(ResolutionError):
        resolve_tier("large", cfg, approved)  # unmapped tier
    with pytest.raises(ResolutionError):
        resolve_tier("tiny", cfg, {})  # unapproved tier


def test_judge_separation_matrix_b():
    workers = {
        "tiny": ("openai", "gpt-4o-mini"),
        "small": ("anthropic", "claude-haiku-4.5"),
        "mid": ("anthropic", "claude-sonnet-5"),
        "large": ("openai", "gpt-4o"),
    }
    check_judge_separation(workers, ("anthropic", "claude-sonnet-4.5"))  # no worker uses it
    with pytest.raises(ValueError):
        check_judge_separation(workers, ("openai", "gpt-4o"))  # == large worker
    check_judge_separation(workers, ("openai", "gpt-4o"), allow_same=True)  # explicit opt-in


def test_all_matrices_separate_judge():
    for name, mx in MATRICES.items():
        workers = {t: (p, m) for t, (p, m) in mx["tiers"].items()}
        check_judge_separation(workers, mx["judge"])  # must not raise
        assert mx["judge"] not in set(workers.values()), name
