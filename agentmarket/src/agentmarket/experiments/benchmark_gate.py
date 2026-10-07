"""Benchmark integrity gate: checksum verify, RUN BLOCKED on mismatch."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path


class BenchmarkBlockedError(Exception):
    """Benchmark modified or missing: run refused (no silent incomparability)."""


def _check_tasks(root: Path) -> None:
    tasks = root / "tasks.jsonl"
    sums = root / "checksums.sha256"
    if not tasks.is_file() or not sums.is_file():
        raise BenchmarkBlockedError(f"missing benchmark files in {root}")
    digest = sha256(tasks.read_bytes()).hexdigest()
    recorded = sums.read_text().split()[0]
    if digest != recorded:
        raise BenchmarkBlockedError(f"checksum mismatch in {root}: data changed")


def verify_rep_v1(root: str = "benchmarks/replication/v1") -> None:
    """Verify frozen replication set."""
    _check_tasks(Path(root))


def verify_original_v1(root: str = "benchmarks/original/v1") -> None:
    """Verify frozen original set (materialized, checksummed at freeze time)."""
    _check_tasks(Path(root))
