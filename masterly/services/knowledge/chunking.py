"""Cut a document's text into overlapping chunks that remember their pages.

A chunk holds up to ``CHUNK_TOKENS`` tokens and repeats about ``OVERLAP_TOKENS``
from the end of the one before, so an idea cut in two still reads whole in one
of them. Text is packed paragraph by paragraph; a paragraph too long for one
chunk is split into sentences, and a sentence too long into token windows. A
chunk may run across pages, and its locator names the first and the last.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import re
import unicodedata

CHUNK_TOKENS = 512
OVERLAP_TOKENS = 50

_MARKER = re.compile(r"(?m)^--- (Page|Slide) (\d+) ---$")
_PARAGRAPHS = re.compile(r"\n\s*\n")
_SENTENCES = re.compile(r"(?<=[.!?…;:])\s+")


@dataclass(frozen=True)
class TextChunk:
    content: str
    locator: dict = field(default_factory=dict)


@dataclass(frozen=True)
class _Unit:
    text: str
    tokens: int
    page: int  # 0 when the format has no pages


@lru_cache(maxsize=1)
def _encoding():
    try:
        import tiktoken

        return tiktoken.get_encoding("cl100k_base")
    except Exception:
        return None


def count_tokens(text: str) -> int:
    encoding = _encoding()
    return len(encoding.encode(text)) if encoding else max(1, len(text) // 4)


def _windows(text: str, size: int) -> list[str]:
    """*text* cut into pieces of at most *size* tokens."""
    encoding = _encoding()
    if encoding is None:
        step = size * 4
        return [text[i : i + step] for i in range(0, len(text), step)]
    tokens = encoding.encode(text)
    return [encoding.decode(tokens[i : i + size]) for i in range(0, len(tokens), size)]


def _sections(text: str) -> tuple[str, list[tuple[int, str]]]:
    """The kind of page ("page", "slide" or "") and the text of each page."""
    markers = list(_MARKER.finditer(text))
    if not markers:
        return "", [(0, text)]
    kind = markers[0].group(1).lower()
    sections = []
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        sections.append((int(marker.group(2)), text[marker.end() : end]))
    return kind, sections


def with_pages(text: str, pages: dict[int, str]) -> str:
    """*text* with the text of the given pages put in place of what they had."""
    kind, sections = _sections(text)
    if not kind:
        return text
    label = kind.capitalize()
    return "\n\n".join(
        f"--- {label} {page} ---\n{pages[page] if page in pages else body.strip()}"
        for page, body in sections
    )


def page_lengths(text: str) -> dict[int, int]:
    """How many letters and digits each page of *text* has."""
    kind, sections = _sections(text)
    if not kind:
        return {}
    return {page: len(re.findall(r"\w", body)) for page, body in sections}


def _units(page: int, text: str) -> list[_Unit]:
    units = []
    for paragraph in _PARAGRAPHS.split(text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        tokens = count_tokens(paragraph)
        if tokens <= CHUNK_TOKENS:
            units.append(_Unit(paragraph, tokens, page))
            continue
        for sentence in _SENTENCES.split(paragraph):
            sentence = sentence.strip()
            if not sentence:
                continue
            tokens = count_tokens(sentence)
            if tokens <= CHUNK_TOKENS:
                units.append(_Unit(sentence, tokens, page))
            else:
                units.extend(
                    _Unit(piece, count_tokens(piece), page)
                    for piece in _windows(sentence, CHUNK_TOKENS)
                    if piece.strip()
                )
    return units


def _tail(unit: _Unit, budget: int) -> _Unit | None:
    """The last sentences of *unit* within *budget* tokens, else its last words."""
    sentences = [part for part in _SENTENCES.split(unit.text) if part.strip()]
    kept: list[str] = []
    for sentence in reversed(sentences):
        candidate = " ".join([sentence, *kept])
        if count_tokens(candidate) > budget:
            break
        kept.insert(0, sentence)
    if not kept:
        words = unit.text.split()
        for word in reversed(words[-budget:]):
            candidate = " ".join([word, *kept])
            if count_tokens(candidate) > budget:
                break
            kept.insert(0, word)
    if not kept:
        return None
    text = " ".join(kept)
    return _Unit(text, count_tokens(text), unit.page)


def _locator(kind: str, units: list[_Unit]) -> dict:
    if not kind:
        return {}
    first, last = units[0].page, units[-1].page
    return {kind: first} if first == last else {kind: first, f"{kind}_end": last}


def split_text(text: str) -> list[TextChunk]:
    """The chunks of *text*, in reading order."""
    text = unicodedata.normalize("NFC", text)
    kind, sections = _sections(text)
    units = [unit for page, body in sections for unit in _units(page, body)]

    chunks: list[TextChunk] = []
    current: list[_Unit] = []
    size = 0
    fresh = 0  # units in *current* not carried over from the chunk before

    def emit() -> None:
        chunks.append(
            TextChunk("\n\n".join(unit.text for unit in current), _locator(kind, current))
        )

    for unit in units:
        if current and size + unit.tokens > CHUNK_TOKENS:
            emit()
            # Carry the end of this chunk over, up to the overlap: whole units
            # when they fit, else the end of the last one; unless that would
            # leave no room for the unit that did not fit.
            carried: list[_Unit] = []
            carried_size = 0
            for previous in reversed(current):
                if carried_size + previous.tokens > OVERLAP_TOKENS:
                    if not carried and (tail := _tail(previous, OVERLAP_TOKENS)):
                        carried, carried_size = [tail], tail.tokens
                    break
                carried.insert(0, previous)
                carried_size += previous.tokens
            if carried_size + unit.tokens > CHUNK_TOKENS:
                carried, carried_size = [], 0
            current, size, fresh = carried, carried_size, 0
        current.append(unit)
        size += unit.tokens
        fresh += 1
    if current and fresh:
        emit()
    return chunks
