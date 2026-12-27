"""What the chat model wrote about a document's figures, put into its text.

Slides often say all they teach in a picture, so whoever reads a section for the
concepts it teaches must read its figures too. Each stands as one line at the end
of its page or, in a Word file, after the paragraph it follows. The passages to be
searched leave these lines out: a figure is a passage of its own there.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata

# A line of a section's text that describes a figure; a scanned page has them too.
FIGURE_LINE = re.compile(r"(?m)^\[Figure: .*\]$")

_MARKER = re.compile(r"(?m)^--- (?:Page|Slide) (\d+) ---$")
# Words of the paragraph before a figure that are looked for, from its end.
_ANCHOR_WORDS = 12


@dataclass(frozen=True)
class Figure:
    words: str
    sha256: str
    page: int | None = None
    # The paragraph it comes after, when the file has no pages.
    after: str = ""

    @property
    def line(self) -> str:
        words = " ".join(unicodedata.normalize("NFC", self.words).split())
        return f"[Figure: {words}]"


def with_figures(text: str, figures: list[Figure]) -> str:
    """*text* with a line for each figure where it stands."""
    text = unicodedata.normalize("NFC", text)
    markers = list(_MARKER.finditer(text))
    ends = {
        int(marker.group(1)): markers[index + 1].start() if index + 1 < len(markers) else len(text)
        for index, marker in enumerate(markers)
    }
    places: list[tuple[int, str]] = []
    at = 0
    for figure in figures:
        if figure.page is not None:
            place = ends.get(figure.page, len(text))
        else:
            # Figures come in reading order: look on from the one before.
            place = at = _after(text, figure.after, at)
        places.append((place, figure.line))
    out: list[str] = []
    done = 0
    for place, line in sorted(places, key=lambda item: item[0]):
        out.append(text[done:place].rstrip("\n"))
        out.append(line)
        done = place
    rest = text[done:].lstrip("\n")
    return "\n\n".join(part for part in [*out, rest] if part)


def _after(text: str, paragraph: str, start: int) -> int:
    """The end of the line *paragraph* ends on, from *start* on; *start* when it is not there."""
    words = unicodedata.normalize("NFC", paragraph).split()[-_ANCHOR_WORDS:]
    if not words:
        return start
    found = re.compile(r"\s+".join(re.escape(word) for word in words)).search(text, start)
    if found is None:
        return start
    end = text.find("\n", found.end())
    return len(text) if end < 0 else end


def without_figures(text: str, figures: list[Figure]) -> str:
    """*text* as the document has it, the lines of *figures* taken out again."""
    lines = {figure.line for figure in figures}
    return "\n".join(line for line in text.split("\n") if line not in lines)


__all__ = ["FIGURE_LINE", "Figure", "with_figures", "without_figures"]
