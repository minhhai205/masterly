"""Cut a document's text into sections: what one reading for concepts takes in.

A section is what stands under a heading: one the file declares (a PDF's
bookmarks, Word's heading styles) or one its text shows ("Chương 2", "1.3 Cây
nhị phân", "## Đệ quy"). Without headings it is a run of pages or paragraphs.
Short neighbours are joined and long ones cut, so that every section is big
enough to hold a whole idea and small enough to be read in one go.
"""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
import re
import unicodedata

from .chunking import count_tokens

# A section shorter than this joins its neighbour; one longer is cut.
MIN_TOKENS = 250
MAX_TOKENS = 3500
# Without headings, about this much text makes a section.
RUN_TOKENS = 1500
# A block this short is a heading with nothing under it yet.
BARE_TOKENS = 40
MAX_TITLE = 160

_MARKER = re.compile(r"(?m)^--- (Page|Slide) (\d+) ---$")
_MARKDOWN = re.compile(r"^(#{1,4})\s+(.+?)\s*#*$")
_CHAPTER = re.compile(r"^(?:chương|phần|chapter|part)\s+(?:\d+|[ivxlc]+)\b(.*)$", re.IGNORECASE)
_LESSON = re.compile(
    r"^(?:bài|buổi|tuần|mục|lesson|unit|section|lecture|week)\s+(?:\d+|[ivxlc]+)\b(.*)$",
    re.IGNORECASE,
)
_NUMBERED = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,3})\.?\s+(\S.*)$")
_PAGE_START = r"\n(?=--- (?:Page|Slide) \d+ ---\n)"
# A slide title that counts its slides: "(1/3)", "(tiếp)".
_PART_OF = re.compile(r"\s*\((?:\d+\s*/\s*\d+|\d+|tiếp(?: theo)?|cont\.?|continued)\)\s*$", re.IGNORECASE)
_BARE_NUMBER = re.compile(
    r"^(?:chương|phần|bài|buổi|tuần|mục|chapter|part|lesson|unit|section|lecture|week)"
    r"\s+(?:\d+|[ivxlc]+)\s*[.:\-–—|]?$",
    re.IGNORECASE,
)
# The dots or the gap that lead to a page number in a table of contents.
_CONTENTS_LINE = re.compile(r"(?:\.{3,}|…{1,}|(?:\s\.){3,}|\s{3,})\s*\d*\s*$")


@dataclass(frozen=True)
class Heading:
    """A heading the file declares; ``page`` is 0 when it does not say."""

    title: str
    level: int
    page: int = 0


@dataclass(frozen=True)
class Section:
    title: str
    # Its text with page markers, the first one naming the page it starts on.
    content: str
    page_from: int | None = None
    page_to: int | None = None


@dataclass
class _Block:
    start: int
    end: int
    title: str
    level: int
    tokens: int


def _plain(text: str) -> str:
    """Letters and digits only, for comparing a title with a line."""
    return re.sub(r"[\W_]+", "", text).casefold()


def _heading_level(line: str) -> tuple[int, str] | None:
    """The level and title when *line* reads like a heading."""
    line = line.strip()
    if not line or len(line) > MAX_TITLE:
        return None
    if found := _MARKDOWN.match(line):
        return len(found.group(1)), found.group(2).strip()
    if _CONTENTS_LINE.search(line) or line[-1] in ",;":
        return None
    for level, pattern in ((1, _CHAPTER), (2, _LESSON)):
        if found := pattern.match(line):
            # "Section 3 presents…" is a sentence; "Section 3: Trees" is a title.
            rest = found.group(1).lstrip(" .:-–—|")
            return (level, line) if not rest or not rest[0].islower() and rest[0] not in ",)" else None
    if found := _NUMBERED.match(line):
        number, title = found.groups()
        if len(title) > 110 or title[-1] in ".:?" or not title[0].isalpha() or title[0].islower():
            return None
        # "3.5 Triệu đồng" is a figure; a title has more than digits around it.
        if len(re.findall(r"[^\W\d_]", title)) < 3:
            return None
        return number.count(".") + 2, line
    return None


def _whole_title(title: str, lines: list[str], index: int) -> str:
    """*title*, with the line below when it only says "Bài 3:" and that names it."""
    if not _BARE_NUMBER.match(title) or index + 1 >= len(lines):
        return title
    below = " ".join(lines[index + 1].split())
    if not re.search(r"[^\W\d_]", below) or len(below) > 110 or below[-1] in ".;,":
        return title
    if _MARKER.match(below) or below.startswith("[Figure: ") or _heading_level(below):
        return title
    return f"{title.rstrip(' .:-–—|')}: {below}"


def _shown_headings(text: str) -> list[tuple[int, str, int]]:
    """Headings the text itself shows, as (offset, title, level)."""
    found = []
    offset = 0
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        heading = _heading_level(line)
        if heading:
            found.append((offset, _whole_title(heading[1], lines, index), heading[0]))
        offset += len(line)
    # A line that comes back again and again is a running header.
    seen = Counter(_plain(title) for _, title, _ in found)
    found = [item for item in found if seen[_plain(item[1])] < 3]
    # "2. …" opens a chapter when "2.1 …" comes next; else it is a list item,
    # unless the document numbers its headings no other way.
    kept = []
    following = ""
    for item in reversed(found):
        number = re.match(r"(\d+(?:\.\d+)*)\.?\s", item[1])
        if number and "." in number[1]:
            following = number[1]
        elif number and following != f"{number[1]}.1":
            continue
        kept.append(item)
    return kept[::-1] or found


def _declared_headings(
    text: str, headings: list[Heading], pages: list[tuple[int, int]]
) -> list[tuple[int, str, int]]:
    """Where in the text the headings the file declares are."""
    starts = {number: offset for offset, number in reversed(pages)}
    lines: list[tuple[int, str]] = []
    offset = 0
    for line in text.splitlines(keepends=True):
        lines.append((offset, _plain(line)))
        offset += len(line)
    offsets = [item[0] for item in lines]
    found: list[tuple[int, str, int]] = []
    at = 0
    for heading in headings:
        title = " ".join(heading.title.split())[:MAX_TITLE]
        wanted = _plain(title)
        if not wanted:
            continue
        first = max(at, starts.get(heading.page, 0)) if heading.page else at
        limit = starts.get(heading.page + 1, len(text)) if heading.page else len(text)
        place = None
        for index in range(max(0, bisect_right(offsets, first) - 1), len(lines)):
            start, line = lines[index]
            if start >= limit:
                break
            if start >= first and line and (line.startswith(wanted) or (
                len(line) >= 6 and wanted.endswith(line)
            )):
                place = start
                break
        if place is None:
            if not heading.page or heading.page not in starts:
                continue
            place = max(first, starts[heading.page])
        if found and place <= found[-1][0]:
            continue
        found.append((place, title, max(1, heading.level)))
        at = place + 1
    return found


def _blocks(
    text: str, headings: list[tuple[int, str, int]], start: int, end: int, title: str, level: int
) -> list[_Block]:
    """The text between *start* and *end*, cut at *headings*."""
    inside = [item for item in headings if start < item[0] < end]
    opening = next((item for item in headings if item[0] == start), (start, title, level))
    marks = [opening, *inside]
    blocks = []
    for index, (offset, name, depth) in enumerate(marks):
        stop = marks[index + 1][0] if index + 1 < len(marks) else end
        body = _MARKER.sub("", text[offset:stop])
        if body.strip():
            blocks.append(_Block(offset, stop, name, depth, count_tokens(body)))
    return blocks


def _joined(blocks: list[_Block]) -> list[_Block]:
    """Short blocks put together with the one after, or before at a chapter's end."""
    result: list[_Block] = []
    for block in blocks:
        last = result[-1] if result else None
        if last:
            total = last.tokens + block.tokens
            opens = last.tokens < MIN_TOKENS and total <= MAX_TOKENS and block.level >= last.level
            closes = block.tokens < MIN_TOKENS and total <= RUN_TOKENS and block.level >= last.level
            if opens or closes or last.tokens < BARE_TOKENS:
                if last.tokens < BARE_TOKENS or not last.title:
                    last.title = block.title or last.title
                last.end = block.end
                last.tokens += block.tokens
                continue
        result.append(block)
    # A short block left alone before a higher heading goes to the one before it.
    kept: list[_Block] = []
    for block in result:
        last = kept[-1] if kept else None
        if last and block.tokens < MIN_TOKENS and last.tokens + block.tokens <= MAX_TOKENS:
            last.end = block.end
            last.tokens += block.tokens
        else:
            kept.append(block)
    return kept


def _same_topic(body: str, pages: list[tuple[int, int]], size: int) -> list[tuple[int, int]]:
    """*pages* with those that go on under one title, "Mô hình (1/2)" and "(2/2)", kept together."""
    joined: list[tuple[int, int]] = []
    title, used = "", 0
    for first, last in pages:
        tokens = count_tokens(body[first:last])
        name = _plain(_PART_OF.sub("", _first_line(body[first:last])))
        if joined and name and name == title and used + tokens <= size:
            joined[-1] = (joined[-1][0], last)
            used += tokens
        else:
            joined.append((first, last))
            title, used = name, tokens
    return joined


def _cuts(text: str, start: int, end: int, size: int) -> list[tuple[int, int]]:
    """*start*–*end* in runs of about *size* tokens, cut at a page, a paragraph or a line."""
    body = text[start:end]
    for pattern in (_PAGE_START, r"\n\s*\n", r"\n", r"(?<=[.!?…;])\s+"):
        places = [match.end() for match in re.finditer(pattern, body)]
        pieces = [
            (first, last)
            for first, last in zip([0, *places], [*places, len(body)], strict=True)
            if first < last
        ]
        if max((count_tokens(body[a:b]) for a, b in pieces), default=0) <= size:
            break
    if pattern == _PAGE_START:
        pieces = _same_topic(body, pieces, size)
    runs: list[list[int]] = []
    used = 0
    for first, last in pieces:
        tokens = count_tokens(body[first:last])
        if runs and used + tokens <= size:
            runs[-1][1] = last
            used += tokens
        else:
            runs.append([first, last])
            used = tokens
    # A short last run is not worth a section of its own.
    if len(runs) > 1 and used < MIN_TOKENS:
        runs[-2][1] = runs[-1][1]
        runs.pop()
    return [(start + first, start + last) for first, last in runs]


def _first_line(text: str) -> str:
    for line in _MARKER.sub("", text).splitlines():
        line = " ".join(line.split())
        if len(re.findall(r"[^\W\d_]", line)) >= 3 and not line.startswith("[Figure: "):
            return line if len(line) <= 80 else line[:80].rsplit(" ", 1)[0] + "…"
    return ""


def split_sections(text: str, headings: list[Heading] | None = None) -> list[Section]:
    """The sections of *text* in reading order; *headings* are those the file declares."""
    text = unicodedata.normalize("NFC", text)
    if not re.search(r"\w", _MARKER.sub("", text)):
        return []
    markers = [(match.start(), int(match.group(2))) for match in _MARKER.finditer(text)]
    marker_offsets = [offset for offset, _ in markers]
    label = match.group(1) if (match := _MARKER.search(text)) else "Page"

    shown = _shown_headings(text)
    declared = _declared_headings(text, headings or [], markers)
    places = declared if len(declared) >= 2 else shown

    if places:
        blocks = []
        for block in _blocks(text, places, 0, len(text), "", places[0][2]):
            if block.tokens > MAX_TOKENS and places is declared:
                blocks += _blocks(text, shown, block.start, block.end, block.title, block.level)
            else:
                blocks.append(block)
        blocks = _joined(blocks)
    else:
        blocks = [
            _Block(start, end, _first_line(text[start:end]), 1, count_tokens(text[start:end]))
            for start, end in _cuts(text, 0, len(text), RUN_TOKENS)
        ]

    sections = []
    for block in blocks:
        # Slides hold little text each, so many of them make too much for one section.
        size = RUN_TOKENS if label == "Slide" else MAX_TOKENS
        runs = (
            _cuts(text, block.start, block.end, size)
            if block.tokens > size
            else [(block.start, block.end)]
        )
        for index, (start, end) in enumerate(runs):
            body = text[start:end].strip()
            if not re.search(r"\w", _MARKER.sub("", body)):
                continue
            page_from = page_to = None
            if markers:
                first = bisect_right(marker_offsets, start) - 1
                last = bisect_right(marker_offsets, end - 1) - 1
                if body.startswith("--- "):
                    page_from = int(_MARKER.match(body).group(2)) if _MARKER.match(body) else None
                elif first >= 0:
                    page_from = markers[first][1]
                    body = f"--- {label} {page_from} ---\n{body}"
                page_to = markers[last][1] if last >= 0 else page_from
                # A page only begun, with nothing of it here, is not one of its pages.
                body = re.sub(r"\n+--- (?:Page|Slide) \d+ ---\s*$", "", body)
                inner = [int(found.group(2)) for found in _MARKER.finditer(body)]
                if inner:
                    page_to = inner[-1]
            title = block.title
            if index:
                title = _first_line(body) if label == "Slide" else f"{title} ({index + 1})".strip()
            sections.append(Section(title, body, page_from, page_to))
    return sections


__all__ = ["Heading", "MAX_TOKENS", "MIN_TOKENS", "Section", "split_sections"]
