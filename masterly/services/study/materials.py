"""What the documents say about a concept: the sections that teach it, or the pages
around it where a section is long."""

from __future__ import annotations

from dataclasses import dataclass
import re
import uuid

from sqlalchemy import select

from masterly.db import get_session_factory
from masterly.db.models import Document, DocumentConcept, DocumentSection, PathConceptSource
from masterly.services.knowledge.chunking import count_tokens

# What one call reads of the documents about a concept, and of one section of them.
MAX_TOKENS = 5_000
SECTION_TOKENS = 3_000

_PAGE = re.compile(r"(?m)^--- (?:Page|Slide) (\d+) ---$")


@dataclass(frozen=True)
class Passage:
    document: str
    section: str
    text: str

    def shown(self) -> str:
        where = f"{self.document}, {self.section}" if self.section else self.document
        return f"<source name={where!r}>\n{self.text}\n</source>"


async def passages(concept_id: str) -> list[Passage]:
    """The sources of a path's concept, those that teach it before those that use it."""
    async with get_session_factory()() as db:
        rows = (
            await db.execute(
                select(DocumentConcept, DocumentSection, Document.file_name)
                .join(PathConceptSource, PathConceptSource.document_concept_id == DocumentConcept.id)
                .join(DocumentSection, DocumentSection.id == DocumentConcept.section_id)
                .join(Document, Document.id == DocumentSection.document_id)
                .where(PathConceptSource.concept_id == uuid.UUID(concept_id))
                .order_by(DocumentConcept.role, Document.created_at, DocumentSection.ordinal)
            )
        ).all()
    found: list[Passage] = []
    seen: set[uuid.UUID] = set()
    left = MAX_TOKENS
    for concept, section, name in rows:
        if section.id in seen or left <= 200:
            continue
        seen.add(section.id)
        quotes = [concept.quote, *(str(idea.get("quote") or "") for idea in concept.ideas or [])]
        pages = {concept.page, *(idea.get("page") for idea in concept.ideas or [])} - {None}
        text = _around(section.content, pages, quotes, min(left, SECTION_TOKENS))
        found.append(Passage(name, section.title, text))
        left -= count_tokens(text)
    return found


def _around(content: str, pages: set[int], quotes: list[str], budget: int) -> str:
    """*content*, or where it is too long what stands around the pages or quotes."""
    if count_tokens(content) <= budget:
        return content
    marks = list(_PAGE.finditer(content))
    if marks:
        blocks = [
            (int(mark.group(1)), content[mark.start() : following])
            for mark, following in zip(
                marks, [*(m.start() for m in marks[1:]), len(content)], strict=True
            )
        ]
        # The pages themselves first, then those next to them.
        wanted = sorted(blocks, key=lambda item: (min((abs(item[0] - p) for p in pages), default=0), item[0]))
    else:
        blocks = list(enumerate(part for part in re.split(r"\n\s*\n", content) if part.strip()))
        plain = [" ".join(quote.split())[:40].casefold() for quote in quotes if quote]
        at = [n for n, part in blocks if any(q in " ".join(part.split()).casefold() for q in plain)]
        wanted = sorted(blocks, key=lambda item: (min((abs(item[0] - n) for n in at), default=0), item[0]))
    kept: list[tuple[int, str]] = []
    used = 0
    for number, text in wanted:
        size = count_tokens(text)
        if kept and used + size > budget:
            break
        kept.append((number, text))
        used += size
    return "\n\n".join(text.strip() for _, text in sorted(kept))


def shown(sources: list[Passage]) -> str:
    return "\n\n".join(source.shown() for source in sources)


__all__ = ["Passage", "passages", "shown"]
