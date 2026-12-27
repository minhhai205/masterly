"""A concept as building a path works on it, and how the model is shown a list of them."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import uuid


@dataclass
class Found:
    """A concept taught by the path's documents, put together from every place that does."""

    name: str
    # [{"text", "quote", "page", "source"}], "source" being a document concept's id.
    ideas: list[dict[str, Any]]
    # The document concepts it comes from.
    sources: list[str] = field(default_factory=list)
    # Every name it goes by in the documents.
    names: list[str] = field(default_factory=list)
    # document id -> (section, place in it) where the document first teaches it.
    places: dict[str, tuple[int, ...]] = field(default_factory=dict)
    # The sections that teach it.
    sections: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))


def listed(concepts: list[Found], first: int = 1, *, ideas: bool = True) -> str:
    """The concepts as a numbered list."""
    return "\n".join(
        f"{number}. {concept.name}"
        + (f" ({'; '.join(idea['text'] for idea in concept.ideas)})" if ideas and concept.ideas else "")
        for number, concept in enumerate(concepts, first)
    )


def number(value: Any, count: int) -> int | None:
    """*value* as an index into a list of *count* the model saw numbered from 1."""
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= count:
        return None
    return value - 1


LANGUAGES = {"vi": "Vietnamese", "en": "English"}


def language_name(code: str) -> str:
    return LANGUAGES.get(code, "English")


__all__ = ["Found", "language_name", "listed", "number"]
