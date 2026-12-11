"""arbiter.py — the done-gate (krugate/arbiter.py). See budget.py for the clamp.

Two published facts drive this design:
  * Budget clamp is the cheapest knob: Yu (2026) measured a 20-minute clamp
    cutting cost to one third with score unchanged (0.257 -> 0.259), while
    10 minutes cost score (0.227). "The budget is not 'time to think
    harder'. It is 'no time to repeat'."
  * Verification rounds on coupled constraints OSCILLATE instead of
    converging (fix a clash -> coverage falls; fix coverage -> clashes
    return). So verification is capped at MAX_VERIFY_ROUNDS = 2, and the
    arbiter keeps the best artifact BY COUNT OF DETERMINISTIC GATES PASSED,
    not by the model's own opinion of its work.

The arbiter never asks the model "is this good?". Generic self-check was
measured at -0.03 (Yu) and flat-to-negative everywhere else. The only
votes that count are the deterministic checkers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .budget import DEFAULT_MAX_VERIFY_ROUNDS, Budget


@dataclass
class GateSnapshot:
    """One verification pass: how many deterministic gates passed."""
    round_no: int
    gates_passed: int
    gates_total: int
    problems: list = field(default_factory=list)
    artifact_label: str = ""

    @property
    def score(self) -> float:
        return self.gates_passed / self.gates_total if self.gates_total else 0.0


@dataclass
class Arbiter:
    max_verify_rounds: int = DEFAULT_MAX_VERIFY_ROUNDS
    best: GateSnapshot | None = None
    rounds_done: int = 0
    history: list = field(default_factory=list)

    def record(self, snap: GateSnapshot) -> None:
        self.history.append(snap)
        self.rounds_done += 1
        if self.best is None or snap.score > self.best.score:
            self.best = snap

    def decide(self, budget: Budget) -> str:
        """'done' | 'verify' | 'force-close'. Never 'ask the model'."""
        if self.best is not None and self.best.score >= 1.0:
            return "done"
        if self.rounds_done >= self.max_verify_rounds:
            return "force-close"
        if budget.exhausted():
            return "force-close"
        return "verify"

    def final_label(self) -> str:
        if self.best is None:
            return "no verification pass ran — artifact is unvetted"
        return (f"best artifact: {self.best.artifact_label or 'round ' + str(self.best.round_no)} "
                f"({self.best.gates_passed}/{self.best.gates_total} gates)")
