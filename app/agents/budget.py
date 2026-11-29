"""ADR-055 (5): the bounds of a pipeline, from typed settings. Checked BEFORE each step, so a step
that started always finishes (validated or refused as usual) and the next one is not run."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class Budget:
    max_steps: int
    max_seconds: float
    clock: Callable[[], float] = time.monotonic
    steps: int = 0
    started: float = field(default=-1.0)

    def __post_init__(self) -> None:
        if self.started < 0:
            self.started = self.clock()

    def exhausted(self) -> str | None:
        """Why no further step may start (a status key), or None."""
        if self.steps >= self.max_steps:
            return "budget_steps"
        if self.clock() - self.started >= self.max_seconds:
            return "budget_time"
        return None

    def take(self) -> None:
        self.steps += 1
