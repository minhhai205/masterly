"""When to go over a concept again: FSRS-6 with its default parameters.

A memory has a strength (the days until recall falls to 90%) and a difficulty.
Only days matter here: practice within a day is the study loop's business, so the
library's same-day steps and its random spread of due dates are off.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from fsrs import Card, Rating, Scheduler, State

# From this strength on a concept is no longer scheduled.
LASTING_DAYS = 60.0

_SCHEDULER = Scheduler(
    learning_steps=(), relearning_steps=(), enable_fuzzing=False, desired_retention=0.9
)
_RATINGS = {"good": Rating.Good, "hard": Rating.Hard, "again": Rating.Again}


@dataclass(frozen=True)
class Memory:
    stability: float
    difficulty: float
    last_review: datetime

    @property
    def due(self) -> datetime | None:
        """When to review it; None once it lasts."""
        if self.stability >= LASTING_DAYS:
            return None
        return self.last_review + timedelta(days=self.stability)

    def recall(self, now: datetime) -> float:
        """The chance that it is still remembered."""
        return _SCHEDULER.get_card_retrievability(self._card(), now)

    def _card(self) -> Card:
        return Card(
            card_id=1,
            state=State.Review,
            stability=self.stability,
            difficulty=self.difficulty,
            due=self.last_review,
            last_review=self.last_review,
        )


def _memory(card: Card, now: datetime) -> Memory:
    return Memory(float(card.stability or 0.1), float(card.difficulty or 5.0), now)


def first_memory(now: datetime, *, struggled: bool) -> Memory:
    """A concept just passed; one that was a struggle is reviewed sooner."""
    rating = Rating.Hard if struggled else Rating.Good
    card, _ = _SCHEDULER.review_card(Card(card_id=1), rating, now)
    return _memory(card, now)


def reviewed(memory: Memory, rating: str, now: datetime) -> Memory:
    """The memory after a review rated "good", "hard" or "again"."""
    card, _ = _SCHEDULER.review_card(memory._card(), _RATINGS[rating], now)
    return _memory(card, now)


__all__ = ["LASTING_DAYS", "Memory", "first_memory", "reviewed"]
