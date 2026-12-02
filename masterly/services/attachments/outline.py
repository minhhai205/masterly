"""An outline of the whole of a long attachment, made once when it is attached.

A question carries the whole text of short material. A long one would leave the
model with only its opening, free to answer as if it had read the rest. So the
task model reads a long text part by part, a few lines for each, and the outline
goes with the question instead: the model knows what the whole holds and where,
and reads the parts an answer needs.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
import re
import time

from masterly.services.llm import complete as llm_complete
from masterly.services.model_selection.tasks import TaskKind, task_llm_scope

logger = logging.getLogger(__name__)

# Past this, a question cannot carry the whole text; the same figure as the shelf's.
OUTLINE_FROM_CHARS = 16_000
PART_CHARS = 12_000
PARALLEL = 6
PART_SECONDS = 60.0
# The whole outline, so an upload never waits past what the proxies allow.
OUTLINE_SECONDS = 150.0

_PAGE = re.compile(r"^--- (?:Page|Slide) (\d+) ---$", re.MULTILINE)

_SYSTEM = (
    "You summarize one part of a longer document so that a reader can tell what it "
    "covers. Write 2-5 lines, each starting with '- ': the topics, key terms and "
    "definitions, results, formulas, tables or figures in this part. Be specific: name "
    "things rather than describing them. Output only the lines. Write in the language "
    "of the document."
)


@dataclass(frozen=True)
class Part:
    start: int
    end: int
    first_page: int = 0
    last_page: int = 0

    def where(self) -> str:
        chars = f"characters {self.start}–{self.end}"
        if not self.first_page:
            return chars
        if self.first_page == self.last_page:
            return f"page {self.first_page}, {chars}"
        return f"pages {self.first_page}–{self.last_page}, {chars}"


def split_parts(text: str, size: int = PART_CHARS) -> list[Part]:
    """Consecutive parts of about *size*, cut at a page or a line where there is one."""
    pages = [(match.start(), int(match.group(1))) for match in _PAGE.finditer(text)]
    parts: list[Part] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            floor = start + size // 2
            page_cut = max((at for at, _ in pages if floor <= at <= end), default=0)
            line_cut = text.rfind("\n", floor, end)
            end = page_cut or (line_cut + 1 if line_cut >= floor else end)
        parts.append(Part(start, end, *_pages_of(pages, start, end)))
        start = end
    return parts


def _pages_of(pages: list[tuple[int, int]], start: int, end: int) -> tuple[int, int]:
    before = [number for at, number in pages if at <= start]
    inside = [number for at, number in pages if start <= at < end]
    first = before[-1] if before else (inside[0] if inside else 0)
    last = inside[-1] if inside else first
    return first, last


async def make_outline(name: str, text: str) -> str | None:
    """The outline of *text*, or ``None`` when not one part could be summarized."""
    parts = split_parts(text)
    gate = asyncio.Semaphore(PARALLEL)
    deadline = time.monotonic() + OUTLINE_SECONDS

    async def summarize(index: int, part: Part) -> str:
        async with gate:
            left = deadline - time.monotonic()
            if left <= 0:
                return ""
            prompt = (
                f'Part {index + 1} of {len(parts)} of "{name}" ({part.where()}):\n\n'
                f"{text[part.start : part.end]}"
            )
            try:
                reply = await asyncio.wait_for(
                    llm_complete(prompt, system_prompt=_SYSTEM, temperature=0.2, max_tokens=400),
                    timeout=min(PART_SECONDS, left),
                )
            except Exception as exc:
                logger.warning("Could not summarize part %d of an attachment: %s", index + 1, exc)
                return ""
            return _lines(reply)

    with task_llm_scope(TaskKind.ATTACHMENT_OUTLINE):
        summaries = await asyncio.gather(
            *(summarize(index, part) for index, part in enumerate(parts))
        )
    if not any(summaries):
        return None
    blocks = []
    for part, summary in zip(parts, summaries, strict=True):
        body = summary or "- (not summarized: read this part to know what it holds)"
        blocks.append(f"{part.where().capitalize()}:\n{body}")
    return "\n\n".join(blocks)


def _lines(reply: str) -> str:
    lines = [line.strip() for line in reply.strip().splitlines() if line.strip()]
    return "\n".join(line if line.startswith("- ") else f"- {line.lstrip('-*• ')}" for line in lines)


__all__ = ["OUTLINE_FROM_CHARS", "PART_CHARS", "Part", "make_outline", "split_parts"]
