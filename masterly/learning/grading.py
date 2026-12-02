"""Grading an answer against the stored expected answer, by rules only."""

from __future__ import annotations

from difflib import SequenceMatcher
import re

from masterly.learning.models import ErrorType


def grade_answer(user_answer: str, expected_answer: str, question_type: str = "short") -> bool:
    """Whether *user_answer* is right.

    ``choice`` compares labels; ``short`` accepts a close spelling of a short
    answer; ``open`` needs most of the comma-separated keywords of the expected
    answer. An empty expected answer is never matched.
    """
    user = user_answer.strip().lower()
    expected = expected_answer.strip().lower()

    if not expected:
        return False

    if question_type == "choice":
        user_norm = user.replace(" ", "")
        expected_norm = expected.replace(" ", "")
        return user_norm == expected_norm

    if question_type == "short":
        if user == expected:
            return True
        if len(expected) <= 30:
            return SequenceMatcher(None, user, expected).ratio() >= 0.85
        return False

    if question_type == "open":
        keywords = [k.strip() for k in re.split(r"[,;，；。\n]+", expected) if k.strip()]
        if not keywords:
            return False
        matched = sum(1 for kw in keywords if kw in user)
        return matched / len(keywords) >= 0.6

    return False


def classify_error(user_answer: str) -> ErrorType:
    """A blank answer means the learner did not know; anything else, a wrong use."""
    return ErrorType.METACOGNITIVE if not user_answer.strip() else ErrorType.APPLICATION_ERROR


__all__ = ["classify_error", "grade_answer"]
