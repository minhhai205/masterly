"""Names a conversation from its opening exchange."""

from __future__ import annotations

import asyncio
import logging

from masterly.services.llm import clean_thinking_tags
from masterly.services.llm import stream as llm_stream
from masterly.services.model_selection.tasks import TaskKind, task_llm_scope

logger = logging.getLogger(__name__)

_TIMEOUT_SECONDS = 20.0
_QUOTES = (('"', '"'), ("'", "'"), ("“", "”"), ("‘", "’"), ("`", "`"))
_PREFIXES = ("title:", "tiêu đề:")
_TRAILING = ".!?,; \t"


def clean_title(raw: str) -> str:
    """One plain line: no reasoning, quotes, label, Markdown or trailing punctuation."""
    text = clean_thinking_tags(raw or "").strip()
    if not text or text[0] in "{[" or text.lower().startswith("error:"):
        # A provider can stream its failure as if it were the title.
        return ""
    text = text.splitlines()[0].strip()
    previous = None
    while text != previous:
        previous = text
        text = text.lstrip("*_#- \t").rstrip("*_ \t")
        for prefix in _PREFIXES:
            if text.lower().startswith(prefix):
                text = text[len(prefix) :].strip()
        for opener, closer in _QUOTES:
            if len(text) >= 2 and text.startswith(opener) and text.endswith(closer):
                text = text[1:-1].strip()
        text = text.rstrip(_TRAILING)
    return text[:80]


def fallback_title(question: str) -> str:
    line = " ".join(question.split())
    return line[:50] + ("..." if len(line) > 50 else "")


async def generate_title(question: str, answer: str) -> str:
    """A short title, or the start of the question when the model gives none."""

    async def ask() -> str:
        chunks = [
            chunk
            async for chunk in llm_stream(
                prompt=(
                    "Generate a title for this conversation:\n\n"
                    f"[User]\n{question[:800]}\n\n[Assistant]\n{answer[:1500]}"
                ),
                system_prompt=(
                    "You generate a concise, descriptive title for a conversation. "
                    "Output only the title as plain text: no quotes, no Markdown, no "
                    'trailing punctuation, no "Title:" prefix. Keep it 4-8 words. '
                    "Write it in the language of the user's own words, Vietnamese or English; when "
                    "they wrote none, in the language of the assistant's answer."
                ),
                temperature=0.3,
                max_tokens=80,
            )
        ]
        return "".join(chunks)

    try:
        with task_llm_scope(TaskKind.SESSION_TITLE):
            title = clean_title(await asyncio.wait_for(ask(), timeout=_TIMEOUT_SECONDS))
    except Exception:
        logger.warning("Could not generate a conversation title", exc_info=True)
        title = ""
    return title or fallback_title(question)


__all__ = ["clean_title", "fallback_title", "generate_title"]
