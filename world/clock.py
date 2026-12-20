"""int64 simulation clock with rational tick (Plan 49 §6, U10 provisional default)."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

INT64_MAX = 2 ** 63 - 1


class ClockError(ValueError):
    pass


@dataclass
class Clock:
    tick_seconds: Fraction          # exact rational seconds per tick
    max_ticks: int                  # declared max_sim_time in ticks
    tick: int = 0
    overflow_margin: int = 2 ** 32  # declared head-room below INT64_MAX

    def __post_init__(self) -> None:
        if not isinstance(self.tick_seconds, Fraction) or self.tick_seconds <= 0:
            raise ClockError("tick_seconds must be a positive Fraction")
        if not (0 < self.max_ticks <= INT64_MAX - self.overflow_margin):
            raise ClockError("max_ticks outside int64 range with overflow margin")

    def advance(self) -> int:
        if self.tick + 1 > self.max_ticks:
            raise ClockError("max_sim_time reached")
        self.tick += 1
        return self.tick

    def seconds(self, tick: int | None = None) -> Fraction:
        return (self.tick if tick is None else tick) * self.tick_seconds

    def ticks_for_seconds(self, seconds: Fraction) -> int:
        """Exact conversion; refuses to round silently."""
        q = Fraction(seconds) / self.tick_seconds
        if q.denominator != 1:
            raise ClockError(f"{seconds} s is not an integer number of ticks")
        return int(q)

    def to_dict(self) -> dict:
        return {"tick_seconds": self.tick_seconds, "max_ticks": self.max_ticks,
                "tick": self.tick, "overflow_margin": self.overflow_margin}
