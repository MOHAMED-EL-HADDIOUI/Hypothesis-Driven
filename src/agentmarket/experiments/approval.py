"""Approval-manifest gating: recommendation vs authorization boundary."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

APPROVAL_FIELDS = (
    "provider",
    "models",
    "tier_mapping",
    "budget",
    "protocol",
    "publication",
    "license",
)


class NotApprovedError(Exception):
    """Live execution refused: approval manifest incomplete."""


def load_approval(path: str = "experiments/phase2_approval.yaml") -> dict[str, Any]:
    """Load the approval manifest (PENDING by default)."""
    data: dict[str, Any] = yaml.safe_load(Path(path).read_text())
    return data


def is_fully_approved(manifest: dict[str, Any]) -> bool:
    """True only if status is APPROVED and every field is approved."""
    if manifest.get("status") != "APPROVED":
        return False
    return all((manifest.get(f) or {}).get("approved", False) for f in APPROVAL_FIELDS)


def is_protocol_approved(manifest: dict[str, Any]) -> bool:
    """Scientific sign-off tracks the protocol field specifically."""
    return bool((manifest.get("protocol") or {}).get("approved", False))


def require_approval(manifest: dict[str, Any]) -> None:
    """Raise unless fully approved (live runner calls this)."""
    missing = [f for f in APPROVAL_FIELDS if not (manifest.get(f) or {}).get("approved", False)]
    if manifest.get("status") != "APPROVED" or missing:
        raise NotApprovedError(f"live execution denied: pending {missing or ['status']}")
