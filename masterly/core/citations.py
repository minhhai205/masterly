"""Numbers for the sources an answer can cite."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

Source = dict[str, Any]


class CitationLedger:
    """Gives each source (a web page, a page of a document) one number for the whole conversation.

    Searches of one turn run side by side and later turns still see earlier
    results, so a number counted per search would name several pages at once.
    """

    def __init__(self, known: list[Source] | None = None) -> None:
        self._by_url: dict[str, Source] = {}
        self._found: dict[int, Source] = {}
        for source in known or []:
            number, url = source.get("number"), source.get("url")
            if isinstance(number, int) and isinstance(url, str) and url:
                self._by_url.setdefault(_key(url), dict(source))
        self._last = max((item["number"] for item in self._by_url.values()), default=0)

    def add(self, url: str, title: str = "", **extra: Any) -> Source:
        """The source's row, numbered now unless it already was; *extra* is kept with it."""
        source = self._by_url.get(_key(url))
        if source is None:
            self._last += 1
            source = {**extra, "number": self._last, "url": url, "title": title}
            self._by_url[_key(url)] = source
        elif title and not source.get("title"):
            source["title"] = title
        self._found[source["number"]] = source
        return dict(source)

    @property
    def found(self) -> list[Source]:
        """The pages met in this turn, by number."""
        return [dict(self._found[number]) for number in sorted(self._found)]


def strip_citation_marks(text: str) -> str:
    """Drop a text's own ``[3]`` footnote marks: here that names our source 3."""
    parts = re.split(r"(```.*?```|`[^`\n]*`)", text, flags=re.DOTALL)
    parts[::2] = [re.sub(r"\[\d{1,3}\]", "", part) for part in parts[::2]]
    return "".join(parts)


def _key(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.netloc.lower()}{parts.path.rstrip('/')}?{parts.query}"


__all__ = ["CitationLedger", "Source", "strip_citation_marks"]
