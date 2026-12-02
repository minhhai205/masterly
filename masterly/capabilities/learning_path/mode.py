"""What a path's conversation is doing: designing the outline, studying, or reviewing.

The mode belongs to the conversation (``sessions.preferences.learning_mode``),
not to the path, and decides two things: which block frames the tutor's prompt,
and which tools it may use. Every tutor tool is mounted on every turn; a tool
that belongs to another mode refuses when it is called and names the mode it
needs. That way a mode changed during a turn takes effect at once, although the
turn's tool list was fixed before its first round.
"""

from __future__ import annotations

from typing import Any

#: Designing the outline with the learner; the only mode that may change it.
OUTLINE = "outline"
#: Working the agreed outline forward.
STUDY = "study"
#: Re-testing what is already mastered.
REVIEW = "review"

MODES: tuple[str, ...] = (OUTLINE, STUDY, REVIEW)
#: A path's first conversation designs its outline.
DEFAULT_MODE = OUTLINE

#: The mode each mode-bound tool belongs to; tools not listed work in every mode.
TOOL_MODES: dict[str, frozenset[str]] = {
    "mastery_build": frozenset({OUTLINE}),
    "mastery_revise": frozenset({OUTLINE}),
    "mastery_quiz": frozenset({STUDY, REVIEW}),
    "mastery_grade": frozenset({STUDY, REVIEW}),
    "mastery_skip_question": frozenset({STUDY, REVIEW}),
}


def normalize_mode(value: Any) -> str:
    candidate = str(value or "").strip().lower()
    return candidate if candidate in MODES else DEFAULT_MODE


def tool_is_allowed(tool_name: str, mode: Any) -> bool:
    allowed = TOOL_MODES.get(tool_name)
    return allowed is None or normalize_mode(mode) in allowed


def wrong_mode_message(tool_name: str, mode: Any) -> str:
    """Why the call was refused and which mode it needs."""
    allowed = TOOL_MODES.get(tool_name) or frozenset()
    targets = [candidate for candidate in MODES if candidate in allowed]
    listed = " or ".join(repr(target) for target in targets) or "another mode"
    return (
        f"{tool_name} belongs to the {listed} mode, and this conversation is in "
        f"{normalize_mode(mode)!r}. Tell the learner what you would need to change, "
        "and let them choose the mode."
    )


__all__ = [
    "DEFAULT_MODE",
    "MODES",
    "OUTLINE",
    "REVIEW",
    "STUDY",
    "TOOL_MODES",
    "normalize_mode",
    "tool_is_allowed",
    "wrong_mode_message",
]
