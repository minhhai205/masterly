"""Name a learning path from the goal the learner wrote.

The goal is a sentence about what they want; the name is the short label they
will pick out of a list months later. One short call to the task model; any
failure leaves the caller's fallback, so creating a path never waits on it.
"""

from __future__ import annotations

import asyncio
import logging
import re

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 8.0
MAX_TITLE_CHARS = 48
_MAX_GOAL_CHARS = 1_200
# The subject is in the goal; the sources only tell it apart.
_MAX_SOURCE_LABELS = 6

_SYSTEM = (
    "You name learning goals. Output the name only: no explanation, no quotes, no "
    "trailing punctuation.\n"
    "A name is the short label the learner will recognise in a list months from now, "
    "not a restatement of what they said: name the subject ('Time-series neural "
    "networks', 'Mạng nơ-ron cho chuỗi thời gian'), never 'I want to learn...' or "
    "'Everything about...'.\n"
    f"At most {MAX_TITLE_CHARS} characters, shorter is better. Write it in the language "
    "of the goal, Vietnamese or English."
)
# A model that ignores "no quotes" tends to wrap the whole answer in one pair.
_WRAPPING_QUOTES = "\"'“”‘’«»"


def clean_name(raw: str) -> str:
    """A model answer reduced to a usable name, or ``""``.

    Anything on more than one line is rejected: taking its first line would put a
    lead-in ("Here is a good name:") on the learner's list.
    """
    text = (raw or "").strip()
    if not text or "\n" in text:
        return ""
    text = text.strip(_WRAPPING_QUOTES).strip()
    text = re.sub(r"[.!?:;,]+$", "", text).strip()
    return _fit(text) if text else ""


def _fit(text: str) -> str:
    """Within the budget, cut at a word."""
    if len(text) <= MAX_TITLE_CHARS:
        return text
    clipped = text[:MAX_TITLE_CHARS]
    head, space, _ = clipped.rpartition(" ")
    return head.strip() if space and head.strip() else clipped.strip()


def provisional_name(goal: str, limit: int = 32) -> str:
    """The opening clause of the goal, for when no name could be written."""
    head = re.split(r"[\n.!?;]", str(goal or "").strip(), maxsplit=1)[0].strip()
    if len(head) <= limit:
        return head
    return head[:limit].rstrip() + "…"


def _render(goal: str, source_labels: list[str]) -> str:
    lines = ["Learning goal:", goal.strip()[:_MAX_GOAL_CHARS]]
    labels = [label.strip() for label in source_labels if label and label.strip()]
    if labels:
        lines += ["", "Materials:", *(f"- {label}" for label in labels[:_MAX_SOURCE_LABELS])]
    return "\n".join(lines)


async def suggest_path_name(goal: str, *, source_labels: list[str] | None = None) -> str:
    """A short name for *goal*, or ``""`` when none could be written."""
    cleaned = (goal or "").strip()
    if not cleaned:
        return ""
    from masterly.services.llm import complete
    from masterly.services.model_selection.tasks import TaskKind, task_llm_scope

    try:
        with task_llm_scope(TaskKind.MASTERY_GOAL_NAME):
            raw = await asyncio.wait_for(
                complete(
                    prompt=_render(cleaned, source_labels or []),
                    system_prompt=_SYSTEM,
                    temperature=0.3,
                    max_tokens=60,
                    max_retries=0,
                ),
                timeout=TIMEOUT_SECONDS,
            )
    except Exception as exc:
        logger.warning("Could not name a learning path: %s", type(exc).__name__)
        return ""
    return clean_name(str(raw or ""))


__all__ = ["MAX_TITLE_CHARS", "clean_name", "provisional_name", "suggest_path_name"]
