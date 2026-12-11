"""budget.py — the time/token budget clamp (krugate/budget.py).

The cheapest knob in the published PLE literature: Yu (2026) measured a
20-minute clamp cutting cost to one third with score unchanged
(0.257 -> 0.259), while 10 minutes cost score (0.227). "The budget is not
'time to think harder'. It is 'no time to repeat'."
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

# Defaults from Yu (2026), 7-task subset — re-tune on our own dev runs.
DEFAULT_TIME_BUDGET_S = 20 * 60      # 20-minute clamp
DEFAULT_MAX_VERIFY_ROUNDS = 2
DEFAULT_ROUGH_DRAFT_FRACTION = 0.25  # deliverable draft exists by 25% of budget


@dataclass
class Budget:
    total_s: float = DEFAULT_TIME_BUDGET_S
    started_at: float = field(default_factory=time.monotonic)
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    def elapsed(self) -> float:
        return time.monotonic() - self.started_at

    def remaining(self) -> float:
        return max(0.0, self.total_s - self.elapsed())

    def exhausted(self) -> bool:
        return self.remaining() <= 0

    def draft_due(self) -> bool:
        """True once 25% of the budget is spent — the rough deliverable
        must exist by now (anti 'stopping early / artifact hilang')."""
        return self.elapsed() >= DEFAULT_ROUGH_DRAFT_FRACTION * self.total_s
