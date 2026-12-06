"""Grading by rules, and the coarse kind of a wrong answer."""

from __future__ import annotations

from masterly.learning.grading import classify_error, grade_answer
from masterly.learning.mastery import compute_mastery
from masterly.learning.models import ErrorType


def test_choice_compares_labels_ignoring_case_and_spaces():
    assert grade_answer("A", "A", "choice") is True
    assert grade_answer("b", "B", "choice") is True
    assert grade_answer("A ", " A", "choice") is True
    assert grade_answer("C", "A", "choice") is False


def test_short_accepts_a_close_spelling_of_a_short_answer_only():
    assert grade_answer("photosynthesis", "photosynthesis", "short") is True
    assert grade_answer("photosynthesi", "photosynthesis", "short") is True
    assert grade_answer("quang hop", "quang hợp", "short") is True
    assert grade_answer("completely different", "photosynthesis", "short") is False
    long_expected = "a" * 31
    assert grade_answer(long_expected, long_expected, "short") is True
    assert grade_answer("something else entirely", long_expected, "short") is False


def test_short_does_not_accept_an_answer_that_merely_contains_it():
    user = "I do not know electromagnetic induction but maybe something else"
    assert grade_answer(user, "electromagnetic induction", "short") is False


def test_open_needs_most_keywords():
    expected = "cell membrane, nucleus, mitochondria"
    assert grade_answer(
        "The cell has a cell membrane and nucleus, with mitochondria for energy", expected, "open"
    )
    assert not grade_answer("I don't know anything about cells", expected, "open")
    assert grade_answer(
        "Quang hợp diễn ra ở lục lạp, cần ánh sáng", "lục lạp; ánh sáng; quang hợp", "open"
    )


def test_nothing_matches_an_empty_expected_answer_or_an_unknown_type():
    assert grade_answer("anything", "", "short") is False
    assert grade_answer("anything", "  ", "short") is False
    assert grade_answer("", "expected", "short") is False
    assert grade_answer("a", "a", "unknown") is False


def test_a_blank_answer_is_not_knowing_anything_else_a_wrong_use():
    assert classify_error("") is ErrorType.METACOGNITIVE
    assert classify_error("   \n\t  ") is ErrorType.METACOGNITIVE
    assert classify_error("the answer is 42") is ErrorType.APPLICATION_ERROR


def test_mastery_weighs_recent_answers_and_caps_few():
    assert compute_mastery([]) == 0.0
    assert compute_mastery([True]) == 0.5
    assert compute_mastery([True, True]) == 0.8
    assert compute_mastery([True, True, True]) == 1.0
    assert compute_mastery([False, True, True]) > compute_mastery([True, True, False])
    # Only the last five count.
    assert compute_mastery([False] * 10 + [True] * 5) == 1.0
