"""Choice options and the learner-visible view of a pending question.

Registration, the card and grading all read options through these functions, so
the three agree on which label an option carries. The public view never holds
the expected answer.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re
from typing import Any

from masterly.learning.models import PendingQuestion
from masterly.utils.text_display import decode_escaped_unicode_for_display

OPTION_PREFIX_RE = re.compile(r"^\s*([A-Z])\s*[.:)-]\s*(.+)$", re.IGNORECASE | re.DOTALL)

# A reply that asks something is not a pick, even when it names one option.
_ASKING_RE = re.compile(
    r"[?]|\b(?:why|what|how|can|could|would|explain)\b|"
    r"\b(?:tại sao|vì sao|sao lại|thế nào|như nào|là gì|cái gì|giải thích)\b",
    re.IGNORECASE,
)


def positional_label(index: int) -> str:
    """The label an option carries by its position: A, B, C, … then 27, 28, …"""
    return chr(ord("A") + index) if index < 26 else str(index + 1)


def _option_texts(options: list[str]) -> list[str]:
    return [text for text in (str(raw or "").strip() for raw in options) if text]


def _split_labelled(texts: list[str]) -> tuple[list[str], list[str]] | None:
    """``(labels, bodies)`` when every option carries a single-letter prefix."""
    labels: list[str] = []
    bodies: list[str] = []
    for text in texts:
        if len(text) == 1 and text.isalnum():
            labels.append(text.upper())
            bodies.append(text)
            continue
        match = OPTION_PREFIX_RE.match(text)
        if match is None:
            return None
        labels.append(match.group(1).upper())
        bodies.append(match.group(2).strip())
    return labels, bodies


def option_label_intent(options: list[str]) -> list[str] | None:
    """The A/B/C labels the options were meant to carry, or ``None`` if unlabelled.

    Meant to: every option has a single-letter prefix and the first is ``A``. A
    leading letter alone is not enough: ``"x - 1 = 0"`` would read as option
    ``X`` with the text ``"1 = 0"``. The labels may still repeat or skip a
    letter; :func:`parse_options` then reads them by position.
    """
    split = _split_labelled(_option_texts(options))
    if split is None:
        return None
    labels, _ = split
    return labels if labels and labels[0] == "A" else None


def canonical_labels(count: int) -> set[str]:
    """The labels a well-formed question of *count* options carries."""
    return {positional_label(index) for index in range(count)}


def parse_options(options: list[str]) -> dict[str, str]:
    """Option strings as ``{label: body}``."""
    texts = _option_texts(options)
    split = _split_labelled(texts)
    if split is not None:
        labels, bodies = split
        if labels[:1] == ["A"] and set(labels) == canonical_labels(len(labels)):
            return dict(zip(labels, bodies, strict=True))
    return {positional_label(index): text for index, text in enumerate(texts)}


def has_option_bodies(options: dict[str, str]) -> bool:
    """Whether the options hold answer text, not only their labels."""
    return len(options) >= 2 and all(
        value.strip() and value.strip().upper() != key.upper() for key, value in options.items()
    )


def resolve_answer(answer: str, options: dict[str, str]) -> str:
    """The label of an expected answer given as a label, labelled option or unique body."""
    candidate = str(answer or "").strip()
    if not candidate:
        return ""

    key = candidate.upper()
    if key in options:
        return key

    prefix_match = OPTION_PREFIX_RE.match(candidate)
    if prefix_match and prefix_match.group(1).upper() in options:
        return prefix_match.group(1).upper()

    needle = candidate.casefold()
    exact = [label for label, text in options.items() if text.casefold() == needle]
    if len(exact) == 1:
        return exact[0]
    contained = [label for label, text in options.items() if needle in text.casefold()]
    return contained[0] if len(contained) == 1 else ""


def _squeezed(value: str) -> str:
    """Case-folded with all whitespace removed, for comparing formulas."""
    return "".join(str(value or "").split()).casefold()


def _mentioned_labels(text: str, labels: Iterable[str]) -> list[str]:
    """Labels named in *text* on their own, not inside a word ("ABC", "câu")."""
    return [
        label
        for label in labels
        if re.search(rf"(?<!\w){re.escape(label)}(?!\w)", text, re.IGNORECASE)
    ]


def resolve_choice_submission(answer: str, options: dict[str, str]) -> str:
    """The label a learner's reply picks, or ``""``.

    A reply typed instead of tapped reads "chọn C", "the answer is C" or the
    option text itself. Any form naming exactly one option is accepted; an
    ambiguous one resolves to nothing, which callers treat as unreadable,
    never as wrong.
    """
    candidate = str(answer or "").strip()
    if not candidate:
        return ""
    key = candidate.upper()
    if key in options:
        return key
    prefix_match = OPTION_PREFIX_RE.match(candidate)
    if prefix_match and prefix_match.group(1).upper() in options:
        return prefix_match.group(1).upper()
    needle = _squeezed(candidate)
    exact = [label for label, body in options.items() if _squeezed(body) == needle]
    if len(exact) == 1:
        return exact[0]
    mentioned = _mentioned_labels(candidate, options)
    return mentioned[0] if len(mentioned) == 1 else ""


def is_readable_choice_answer(answer: str, options: list[str] | dict[str, str]) -> bool:
    """Whether *answer* commits to exactly one option.

    A question about an option ("why is B wrong?") names it without picking it.
    """
    option_map = parse_options(options) if isinstance(options, list) else options
    if not option_map:
        return False
    candidate = str(answer or "").strip()
    resolved = resolve_choice_submission(candidate, option_map)
    if not resolved:
        return False

    # A bare label, a labelled option or an option's exact text is a pick.
    if re.fullmatch(rf"{re.escape(resolved)}[.!]?", candidate, re.IGNORECASE):
        return True
    prefix_match = OPTION_PREFIX_RE.match(candidate)
    if prefix_match and prefix_match.group(1).upper() == resolved:
        return True
    if _squeezed(candidate) == _squeezed(option_map[resolved]):
        return True

    if _ASKING_RE.search(candidate):
        return False

    label = re.escape(resolved)
    return bool(
        re.search(
            rf"(?:\b(?:answer(?:\s+is)?|choose|pick|select|"
            rf"think(?:\s+it(?:'s|\s+is))?|go\s+with)\s*(?:option\s*)?{label}\b|"
            rf"\b(?:đáp án(?:\s+là)?|chọn|là|chắc là|có lẽ là)\s*"
            rf"(?:câu\s*|phương án\s*|đáp án\s*)?{label}\b)",
            candidate,
            re.IGNORECASE,
        )
    )


@dataclass(frozen=True, slots=True)
class PublicPendingOption:
    id: str
    label: str
    body: str

    def to_dict(self) -> dict[str, str]:
        return {"id": self.id, "label": self.label, "body": self.body}


@dataclass(frozen=True, slots=True)
class PublicPendingQuestion:
    """What the learner and the tutor may see of a pending question."""

    question_id: str
    prompt: str
    question_type: str
    options: tuple[PublicPendingOption, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "prompt": self.prompt,
            "question_type": self.question_type,
            "options": [option.to_dict() for option in self.options],
        }


def public_pending_question(pending: PendingQuestion) -> PublicPendingQuestion:
    """The question without its expected answer, explanation or difficulty."""
    options = (
        tuple(
            PublicPendingOption(
                id=option.label,
                label=decode_escaped_unicode_for_display(option.label),
                body=decode_escaped_unicode_for_display(option.body),
            )
            for option in pending.options
        )
        if pending.question_type == "choice"
        else ()
    )
    return PublicPendingQuestion(
        question_id=pending.question_id,
        prompt=decode_escaped_unicode_for_display(pending.prompt),
        question_type=pending.question_type,
        options=options,
    )


__all__ = [
    "OPTION_PREFIX_RE",
    "PublicPendingOption",
    "PublicPendingQuestion",
    "canonical_labels",
    "has_option_bodies",
    "is_readable_choice_answer",
    "option_label_intent",
    "parse_options",
    "positional_label",
    "public_pending_question",
    "resolve_answer",
    "resolve_choice_submission",
]
