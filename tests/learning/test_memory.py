"""When a concept is due again."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from masterly.learning.memory import Memory, first_memory, reviewed

NOW = datetime(2026, 12, 27, 9, tzinfo=UTC)


def test_the_first_review_comes_sooner_after_a_struggle():
    easy, hard = first_memory(NOW, struggled=False), first_memory(NOW, struggled=True)
    assert easy.stability == pytest.approx(2.31, abs=0.01)
    assert hard.stability < easy.stability and hard.due < easy.due
    # Recall goes by whole days.
    assert 0.9 <= easy.recall(easy.due) < 0.92


def test_a_review_stretches_the_interval_and_forgetting_shortens_it():
    memory = first_memory(NOW, struggled=False)
    good = reviewed(memory, "good", memory.due)
    hard = reviewed(memory, "hard", memory.due)
    again = reviewed(memory, "again", memory.due)
    assert again.stability < memory.stability < hard.stability < good.stability


def test_a_memory_that_lasts_is_not_scheduled():
    assert Memory(59.0, 5.0, NOW).due == NOW + timedelta(days=59)
    assert Memory(60.0, 5.0, NOW).due is None
