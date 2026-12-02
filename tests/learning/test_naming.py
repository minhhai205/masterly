"""A path's name is a label, not a restatement of the goal."""

from __future__ import annotations

import asyncio

import pytest

from masterly.learning import naming
from masterly.learning.naming import MAX_TITLE_CHARS, clean_name, provisional_name, suggest_path_name


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('  "Time-series neural networks."  ', "Time-series neural networks"),
        ("“Đạo hàm và tích phân”", "Đạo hàm và tích phân"),
        ("Here is a good name:\nRAG systems", ""),
        ("   ", ""),
    ],
)
def test_a_model_answer_is_reduced_to_the_name(raw, expected):
    assert clean_name(raw) == expected


def test_long_names_are_cut_on_a_word():
    fitted = clean_name("Everything about retrieval augmented generation and its evaluation")
    assert len(fitted) <= MAX_TITLE_CHARS and not fitted.endswith(" ")
    assert "Everything about retrieval augmented generation and its evaluation".startswith(fitted)


def test_the_fallback_is_the_opening_clause_of_the_goal():
    assert provisional_name("Học đạo hàm. Để thi cuối kỳ") == "Học đạo hàm"
    assert provisional_name("x" * 40).endswith("…")


def test_an_empty_goal_makes_no_call_and_a_failing_model_gives_no_name(monkeypatch):
    from contextlib import nullcontext

    from masterly.services import llm
    from masterly.services.model_selection import tasks

    calls = []

    async def failing(**kwargs):
        calls.append(kwargs)
        raise RuntimeError("provider down")

    monkeypatch.setattr(llm, "complete", failing)
    monkeypatch.setattr(tasks, "task_llm_scope", lambda _kind: nullcontext())
    assert asyncio.run(suggest_path_name("   ")) == "" and calls == []
    assert asyncio.run(suggest_path_name("Learn calculus")) == "" and len(calls) == 1

    async def answers(**kwargs):
        return "'Calculus.'"

    monkeypatch.setattr(llm, "complete", answers)
    assert asyncio.run(naming.suggest_path_name("Learn calculus")) == "Calculus"
