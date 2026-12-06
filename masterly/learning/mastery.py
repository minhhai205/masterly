"""Mastery of a point checked by questions, from its graded answers.

A recency-weighted accuracy, capped while there are few answers, so one or two
lucky answers cannot master a point.
"""

from __future__ import annotations

# Weights of the latest answers, oldest first: recovering after early mistakes counts.
_RECENCY_WEIGHTS: tuple[float, ...] = (0.5, 0.7, 0.85, 0.95, 1.0)

# The most mastery one or two answers can show.
_CONFIDENCE_CAP: dict[int, float] = {1: 0.5, 2: 0.8}


def compute_mastery(correctness: list[bool]) -> float:
    """0..1 from the answers of one point, oldest first."""
    if not correctness:
        return 0.0
    recent = correctness[-len(_RECENCY_WEIGHTS) :]
    weights = _RECENCY_WEIGHTS[-len(recent) :]
    score = sum(w * (1.0 if c else 0.0) for c, w in zip(recent, weights, strict=True)) / sum(
        weights
    )
    return min(score, _CONFIDENCE_CAP.get(len(recent), 1.0))


__all__ = ["compute_mastery"]
