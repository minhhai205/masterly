"""Which concepts are due for review, and how far the learner is on a path."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from .store import REVIEWABLE, StudyConcept, StudyPart, StudyPath, end_of_day

# Concepts in one review of what is due.
REVIEW_SIZE = 10
DONE_PARTS = frozenset({"passed", "known"})


def due(path: StudyPath, now: datetime | None = None) -> list[StudyConcept]:
    """Every concept to review today, in learning order."""
    limit = end_of_day(now or datetime.now(UTC))
    return [
        concept
        for concept in path.concepts
        if concept.status in REVIEWABLE
        and concept.next_review_at is not None
        and concept.next_review_at < limit
    ]


def todays_review(path: StudyPath, now: datetime | None = None) -> list[StudyConcept]:
    """At most ``REVIEW_SIZE`` of them: those the next part builds on and those most
    likely forgotten. They are asked in learning order."""
    now = now or datetime.now(UTC)
    waiting = due(path, now)
    ahead = current_part(path)
    needed = {base for concept in ahead.concepts for base, _ in concept.requires} if ahead else set()

    def urgency(concept: StudyConcept) -> tuple[bool, float]:
        memory = concept.memory
        return concept.id not in needed, memory.recall(now) if memory else 0.0

    chosen = {concept.id for concept in sorted(waiting, key=urgency)[:REVIEW_SIZE]}
    return [concept for concept in waiting if concept.id in chosen]


def current_part(path: StudyPath) -> StudyPart | None:
    """The first part still to be gone through."""
    return next((part for part in path.parts if part.status in ("new", "learning")), None)


def progress(path: StudyPath, now: datetime | None = None) -> dict[str, Any]:
    """The path as its page shows it: each concept with where the learner stands on it."""
    now = now or datetime.now(UTC)
    waiting = {concept.id for concept in due(path, now)}
    concepts = {}
    for concept in path.concepts:
        memory = concept.memory
        concepts[concept.id] = {
            "status": concept.status,
            "mastery": round(concept.mastery, 4),
            "recall": round(memory.recall(now), 4) if memory and concept.status in REVIEWABLE else None,
            "next_review_at": concept.next_review_at.timestamp() if concept.next_review_at else None,
            "due": concept.id in waiting,
            "questions": sum(question.status == "done" for question in concept.questions),
        }
    part = current_part(path)
    scheduled = [
        concept.next_review_at
        for concept in path.concepts
        if concept.next_review_at is not None and concept.id not in waiting
    ]
    return {
        "concepts": concepts,
        "parts": {part.id: part.status for part in path.parts},
        "current_part": part.id if part else None,
        "due": len(waiting),
        "next_review_at": min(scheduled).timestamp() if scheduled else None,
        "reminders": path.review_reminders,
        "finished": bool(path.parts) and all(part.status in DONE_PARTS for part in path.parts),
    }


__all__ = ["DONE_PARTS", "REVIEW_SIZE", "current_part", "due", "progress", "todays_review"]
