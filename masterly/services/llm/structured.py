"""Ask the model for a list in JSON and get the list, or say that it could not be had."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from masterly.services.model_selection.tasks import TaskKind, task_llm_scope

from .structured_retry import payload_with_reasoning_retry

logger = logging.getLogger(__name__)

SECONDS = 300
MAX_TOKENS = 12_000


class NoAnswer(Exception):
    """The model did not answer, or not in the shape asked for."""


def _items(payload: Any, key: str) -> list[dict[str, Any]] | None:
    """The list under *key* (or a bare list), its malformed entries left out."""
    found = payload.get(key) if isinstance(payload, dict) else payload
    if not isinstance(found, list):
        return None
    return [item for item in found if isinstance(item, dict)]


async def ask_list(
    kind: TaskKind, system: str, prompt: str, *, key: str, seconds: float = SECONDS
) -> list[dict[str, Any]]:
    """The objects the model lists under *key*; an empty list is an answer too.

    Raises :class:`NoAnswer` after one more try, whatever stopped it.
    """
    from . import complete

    async def run(effort: str | None) -> str:
        extra = {"reasoning_effort": effort} if effort else {}
        return await asyncio.wait_for(
            complete(prompt, system_prompt=system, temperature=0.2, max_tokens=MAX_TOKENS, **extra),
            seconds,
        )

    try:
        with task_llm_scope(kind):
            payload = await payload_with_reasoning_retry(
                run, is_usable=lambda value: _items(value, key) is not None
            )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.warning("The model did not answer (%s): %s", kind, str(exc)[:300] or type(exc).__name__)
        raise NoAnswer(str(kind)) from exc
    items = _items(payload, key)
    if items is None:
        logger.warning("The model's answer could not be read (%s)", kind)
        raise NoAnswer(str(kind))
    return items


__all__ = ["NoAnswer", "ask_list"]
