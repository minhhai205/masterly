"""The AI on the notes page: edit a selection, edit a whole note, mark its key ideas.

An edit may first gather reference material from one of the learner's
knowledge bases or from the web; a source that fails only leaves the edit
without it. The edited text replaces the original in the editor.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
import logging
from typing import Any, Literal

from masterly.multi_user.context import CurrentUser
from masterly.services.config import resolve_search_runtime_config
from masterly.services.knowledge.processing import store_for
from masterly.services.knowledge.search import search_base
from masterly.services.llm import clean_thinking_tags
from masterly.services.llm import stream as llm_stream
from masterly.services.search import web_search

logger = logging.getLogger(__name__)

Mode = Literal["rewrite", "shorten", "expand", "none"]
Source = Literal["knowledge", "web"]

MAX_TEXT = 600_000
MAX_SELECTION = 120_000
MAX_INSTRUCTION = 10_000
# How much of each source reaches the prompt.
_KNOWLEDGE_HITS = 5
_WEB_RESULTS = 5
_EXCERPT = 1_500
_TRACE_PREVIEW = 1_200
_ENGINE_TIMEOUT = 15
_WEB_TIMEOUT = 45.0

_DEFAULT_INSTRUCTION = {
    "rewrite": "Rewrite this Markdown snippet while preserving its meaning, structure, and tone.",
    "shorten": "Shorten this Markdown snippet while preserving the key information.",
    "expand": "Expand this Markdown snippet with helpful detail while keeping the original style.",
    "none": "Edit this Markdown snippet according to the user's request.",
}
_VERB = {"rewrite": "Rewrite", "shorten": "Shorten", "expand": "Expand"}
_LANGUAGE = (
    "Write in the language of the text being edited (Vietnamese or English), "
    "whatever the language of the instruction."
)

_SELECTION_SYSTEM = "You are an expert Markdown editor."
_EDIT_SYSTEM = (
    "You are an expert editor and writing assistant.\n\n"
    "Use reference context only when it is provided. If no reference context is provided, "
    "rely only on the user's instruction and target text."
)
_MARK_SYSTEM = (
    "You are a reading annotation assistant. The result is inserted into an editable "
    "Markdown note, so every annotation must be readable as plain text.\n\n"
    "Preserve the original wording, punctuation, paragraphs, and Markdown. Insert only "
    "these visible inline markers:\n"
    "- 【term】 for a short key concept, name, or numerical value.\n"
    "- 《statement》 for a short definition, finding, or conclusion.\n\n"
    "Mark sparingly: at most one term per 100 characters and two statements per paragraph. "
    "Do not nest markers or wrap Markdown syntax such as `**` and backticks. Never output "
    "HTML, XML, CSS, or data attributes. If nothing needs annotation, return the original "
    "text unchanged. Output only the marked note.\n\n"
    "Example input:\n"
    "Deep learning is a subfield of machine learning, and its core is using neural "
    "networks to learn data representations.\n"
    "Example output:\n"
    "《Deep learning is a subfield of machine learning》, and its core is using "
    "【neural networks】 to learn data representations."
)


class EditRefused(ValueError):
    """A request that cannot be edited; ``code`` is what the page translates."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class EditEvent:
    """One step of a selection edit, for the page to show while it runs."""

    kind: Literal["tool_call", "tool_result", "content"]
    content: str = ""
    tool: str = ""
    query: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.kind, "content": self.content, "tool": self.tool, "query": self.query}


def strip_fence(text: str) -> str:
    """The text without a Markdown code fence wrapped around all of it."""
    cleaned = text.strip()
    if cleaned.startswith("```") and cleaned.endswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3:
            return "\n".join(lines[1:-1]).strip()
    return cleaned


def readable_marks(marked: str, original: str) -> str:
    """The marked text, unless the model wrote markup the editor cannot show."""
    lowered = marked.lower()
    if "data-rough-notation" in lowered or "<mark" in lowered or "<span" in lowered:
        return original
    return marked


def _preview(text: str) -> str:
    cleaned = text.strip()
    return cleaned if len(cleaned) <= _TRACE_PREVIEW else cleaned[:_TRACE_PREVIEW].rstrip() + "…"


async def gather_context(
    user: CurrentUser, source: Source, query: str, knowledge_base_id: str | None
) -> str:
    """Reference material for an edit; "" when the source has none or fails."""
    if source == "knowledge":
        if not knowledge_base_id:
            return ""
        store = store_for(user)
        base = await store.get_base(knowledge_base_id)
        if base is None:
            return ""
        try:
            result = await search_base(store, base, query, top_k=_KNOWLEDGE_HITS)
        except Exception as exc:
            logger.warning("Searching a knowledge base for a note failed: %s", type(exc).__name__)
            return ""
        return "\n\n".join(
            f"{hit.file_name}\n{hit.content.strip()[:_EXCERPT]}" for hit in result.hits
        )
    if resolve_search_runtime_config().provider == "none":
        return ""
    try:
        found = await asyncio.wait_for(
            asyncio.to_thread(web_search, query, timeout=_ENGINE_TIMEOUT), timeout=_WEB_TIMEOUT
        )
    except Exception as exc:
        logger.warning("Web search for a note failed: %s", str(exc) or type(exc).__name__)
        return ""
    if found.get("error_code"):
        return ""
    rows = (found.get("search_results") or found.get("citations") or [])[:_WEB_RESULTS]
    blocks = []
    for row in rows:
        title = str(row.get("title") or row.get("url") or "").strip()
        excerpt = str(row.get("content") or row.get("snippet") or "").strip()[:_EXCERPT]
        if excerpt:
            blocks.append(f"{title}\n{excerpt}")
    return "\n\n".join(blocks)


def selection_prompt(selected: str, instruction: str, mode: Mode, context: str) -> str:
    request = instruction.strip() or _DEFAULT_INSTRUCTION[mode]
    reference = (
        f"Reference material (use what is relevant, ignore the rest):\n{context}\n\n"
        if context
        else ""
    )
    return (
        "You are editing a text selection from a Markdown editor.\n\n"
        f"Edit mode: {mode}\n"
        f"User request: {request}\n\n"
        f"{reference}"
        "Selected text to edit:\n"
        "```markdown\n"
        f"{selected}\n"
        "```\n\n"
        "Requirements:\n"
        "1. Output only the edited Markdown snippet for direct replacement.\n"
        "2. Do not include explanations, headings, prefixes, suffixes, or code fences.\n"
        "3. Keep the Markdown valid.\n"
        "4. If reference material is given, weave the relevant facts in naturally "
        "without mentioning tools or sources.\n"
        f"5. {_LANGUAGE}\n"
    )


async def edit_selection(
    user: CurrentUser,
    selected: str,
    instruction: str,
    mode: Mode,
    tools: list[Source],
    knowledge_base_id: str | None,
) -> AsyncIterator[EditEvent | str]:
    """Edit *selected*: yields the steps as they happen, then the edited text."""
    selected = selected.strip("\n")
    if not selected.strip():
        raise EditRefused("no_selection")
    if mode == "none" and not instruction.strip():
        raise EditRefused("no_instruction")
    query = instruction.strip() or selected[:400]
    blocks = []
    for tool in dict.fromkeys(tools):
        if tool == "knowledge" and not knowledge_base_id:
            continue
        yield EditEvent("tool_call", tool=tool, query=query)
        context = await gather_context(user, tool, query, knowledge_base_id)
        yield EditEvent("tool_result", tool=tool, content=_preview(context) if context else "")
        if context:
            blocks.append(context)
    prompt = selection_prompt(selected, instruction, mode, "\n\n".join(blocks))
    chunks: list[str] = []
    async for chunk in llm_stream(prompt=prompt, system_prompt=_SELECTION_SYSTEM):
        if chunk:
            chunks.append(chunk)
            yield EditEvent("content", content=chunk)
    yield strip_fence(clean_thinking_tags("".join(chunks)))


async def edit_text(
    user: CurrentUser,
    text: str,
    instruction: str,
    action: Literal["rewrite", "shorten", "expand"],
    source: Source | None,
    knowledge_base_id: str | None,
) -> str:
    """The whole *text*, edited as *instruction* asks."""
    if not instruction.strip():
        raise EditRefused("no_instruction")
    context = await gather_context(user, source, instruction, knowledge_base_id) if source else ""
    prompt = (
        f"{_VERB[action]} the following text based on the user's instruction.\n\n"
        f"User Instruction: {instruction.strip()}\n\n"
    )
    if context:
        label = "Knowledge Base" if source == "knowledge" else "Web Search"
        prompt += f"Reference Context ({label}):\n{context}\n\n"
    prompt += (
        f"Target Text to Edit:\n{text}\n\n"
        f"Output only the edited text, without quotes or explanations. {_LANGUAGE}"
    )
    chunks = [chunk async for chunk in llm_stream(prompt=prompt, system_prompt=_EDIT_SYSTEM)]
    return clean_thinking_tags("".join(chunks)).strip()


async def auto_mark(text: str) -> str:
    """*text* with its key terms and statements marked inline."""
    if not text.strip():
        raise EditRefused("empty")
    prompt = f"Process the following text:\n{text}"
    chunks = [chunk async for chunk in llm_stream(prompt=prompt, system_prompt=_MARK_SYSTEM)]
    return readable_marks(clean_thinking_tags("".join(chunks)), text)
