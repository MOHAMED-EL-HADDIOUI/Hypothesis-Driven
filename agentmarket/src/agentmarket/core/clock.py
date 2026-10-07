"""Time abstraction for simulation and live modes."""

from abc import ABC, abstractmethod
from datetime import UTC, datetime
from time import sleep as real_sleep
from time import time as real_time


class Clock(ABC):
    """Abstract clock for timekeeping."""

    @abstractmethod
    def now(self) -> datetime:
        """Return current time."""
        ...

    @abstractmethod
    def time(self) -> float:
        """Return current time as Unix timestamp."""
        ...

    @abstractmethod
    def sleep(self, seconds: float) -> None:
        """Sleep for specified seconds (no-op in simulation)."""
        ...


class RealClock(Clock):
    """Real-time clock for live mode."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    def time(self) -> float:
        return real_time()

    def sleep(self, seconds: float) -> None:
        real_sleep(seconds)


class SimulationClock(Clock):
    """Virtual clock for simulation mode.

    Time advances only when explicitly advanced.
    """

    def __init__(self, start_time: float | None = None) -> None:
        if start_time is None:
            start_time = real_time()
        self._time = start_time

    def now(self) -> datetime:
        return datetime.fromtimestamp(self._time, tz=UTC)

    def time(self) -> float:
        return self._time

    def sleep(self, seconds: float) -> None:
        """In simulation, sleep just advances the clock immediately."""
        self.advance(seconds)

    def advance(self, seconds: float) -> None:
        """Advance the simulation clock."""
        self._time += seconds

    def set_time(self, timestamp: float) -> None:
        """Set the clock to a specific time."""
        self._time = timestamp
