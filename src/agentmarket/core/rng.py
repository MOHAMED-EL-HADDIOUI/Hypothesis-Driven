"""Seeded random number generator for reproducibility."""

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class SeededRNG:
    """Seeded random number generator.

    All randomness in the system flows through this class.
    Ensures reproducible experiments.
    """

    seed: int = field(default=42)
    _rng: np.random.Generator = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._rng = np.random.default_rng(self.seed)

    def random(self) -> float:
        """Random float in [0.0, 1.0)."""
        return self._rng.random()

    def randint(self, low: int, high: int | None = None) -> int:
        """Random integer in [low, high) or [0, low) if high is None."""
        return int(self._rng.integers(low, high))

    def choice(self, seq: list[Any]) -> Any:
        """Random element from sequence."""
        if not seq:
            msg = "Cannot choose from empty sequence"
            raise ValueError(msg)
        return self._rng.choice(seq)

    def shuffle(self, seq: list[Any]) -> None:
        """Shuffle sequence in place."""
        self._rng.shuffle(seq)

    def sample(self, population: list[Any], k: int) -> list[Any]:
        """Sample k elements without replacement."""
        if k > len(population):
            msg = f"Sample size {k} larger than population {len(population)}"
            raise ValueError(msg)
        return list(self._rng.choice(population, size=k, replace=False))

    def gauss(self, mu: float = 0.0, sigma: float = 1.0) -> float:
        """Gaussian random variate."""
        return self._rng.normal(mu, sigma)

    def exponential(self, scale: float = 1.0) -> float:
        """Exponential random variate."""
        return self._rng.exponential(scale)

    def beta(self, a: float, b: float) -> float:
        """Beta distribution random variate."""
        return self._rng.beta(a, b)

    def spawn(self, child_seed: int | None = None) -> "SeededRNG":
        """Create a new RNG with derived seed."""
        if child_seed is None:
            child_seed = self.randint(0, 2**32)
        return SeededRNG(seed=self.seed ^ child_seed)

    def set_seed(self, seed: int) -> None:
        """Reset with new seed (use sparingly, breaks reproducibility)."""
        self.seed = seed
        self._rng = np.random.default_rng(seed)
