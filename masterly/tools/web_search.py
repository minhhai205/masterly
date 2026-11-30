"""Tools that bring the web into an answer: search it, read a page of it."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any
from urllib.parse import urlsplit

from masterly.core.citations import CitationLedger
from masterly.core.tool_protocol import (
    BaseTool,
    ToolDefinition,
    ToolParameter,
    ToolPromptHints,
    ToolResult,
)
from masterly.services.config import resolve_search_runtime_config
from masterly.services.search import web_search
from masterly.services.web_page import fetch_page
from masterly.services.web_page.fetch import DEFAULT_MAX_CHARS, MAX_CHARS
from masterly.tools.prompting import load_prompt_hints

logger = logging.getLogger(__name__)

#: Tools whose results are numbered in the conversation's ledger.
CITING_TOOLS = frozenset({"web_search", "web_fetch"})

# One engine gets this long; the whole search, falling back included, gets the second.
ENGINE_TIMEOUT_SECONDS = 15
SEARCH_TIMEOUT_SECONDS = 45.0
_MAX_SNIPPET_CHARS = 1500

_CITE = (
    "Cite what you use right after the statement it supports, with the source's "
    "number in square brackets, e.g. [{example}]. Use only numbers listed here."
)


class _WebTool(BaseTool):
    def get_prompt_hints(self, language: str = "en") -> ToolPromptHints:
        return load_prompt_hints(self.name, language)


class WebSearchTool(_WebTool):
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="web_search",
            description=(
                "Search the web. Returns numbered results (title, address, excerpt) "
                "to cite in the answer."
            ),
            parameters=[ToolParameter(name="query", type="string", description="Search query.")],
        )

    def is_available(self) -> bool:
        return resolve_search_runtime_config().provider != "none"

    async def execute(self, **kwargs: Any) -> ToolResult:
        query = str(kwargs.get("query") or "").strip()
        ledger: CitationLedger = kwargs.get("_citations") or CitationLedger()
        try:
            found = await asyncio.wait_for(
                asyncio.to_thread(web_search, query, timeout=ENGINE_TIMEOUT_SECONDS),
                timeout=SEARCH_TIMEOUT_SECONDS,
            )
        except Exception as exc:
            # The reason can name the group's own server or proxy: log only.
            logger.warning("Web search failed: %s", str(exc) or type(exc).__name__)
            return _failure("The web search failed: no search service answered.")
        if found.get("error_code"):
            return _failure("Web search is turned off.")
        rows = found.get("search_results") or found.get("citations") or []
        sources: list[dict[str, Any]] = []
        blocks: list[str] = []
        for row in rows:
            url = str(row.get("url") or "").strip()
            if not _is_web_address(url):
                continue
            source = ledger.add(url, str(row.get("title") or "").strip())
            if any(item["number"] == source["number"] for item in sources):
                continue
            sources.append(source)
            excerpt = str(row.get("content") or row.get("snippet") or "").strip()
            date = str(row.get("date") or "").strip()
            blocks.append(
                "\n".join(
                    line
                    for line in (
                        f"[{source['number']}] {source['title'] or url}",
                        url + (f" ({date})" if date else ""),
                        _without_marks(excerpt)[:_MAX_SNIPPET_CHARS],
                    )
                    if line
                )
            )
        if not blocks:
            return ToolResult(
                content=f'No results for "{query}". Try other words.', metadata={"sources": []}
            )
        fallback = found.get("search_fallback") or {}
        return ToolResult(
            content="\n\n".join([*blocks, _CITE.format(example=sources[0]["number"])]),
            sources=[{"type": "web", **source} for source in sources],
            metadata={
                "sources": sources,
                **({"unavailable": fallback["requested"]} if fallback.get("requested") else {}),
            },
        )


class WebFetchTool(_WebTool):
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="web_fetch",
            description=(
                "Read one public web page as text: an address from the search results, or one "
                "the user gave."
            ),
            parameters=[
                ToolParameter(
                    name="url", type="string", description="Full http:// or https:// address."
                ),
                ToolParameter(
                    name="max_chars",
                    type="integer",
                    description=(
                        f"Longest text to return; {DEFAULT_MAX_CHARS} by default, "
                        f"{MAX_CHARS} at most."
                    ),
                    required=False,
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        ledger: CitationLedger = kwargs.get("_citations") or CitationLedger()
        try:
            max_chars = int(kwargs.get("max_chars") or DEFAULT_MAX_CHARS)
        except (TypeError, ValueError):
            max_chars = DEFAULT_MAX_CHARS
        outcome = await fetch_page(str(kwargs.get("url") or ""), max_chars=max_chars)
        if not outcome.ok:
            return _failure(outcome.error)
        source = ledger.add(outcome.url, outcome.title)
        return ToolResult(
            content="\n\n".join(
                [
                    f"[{source['number']}] {source['title'] or outcome.url}\n{outcome.url}",
                    _without_marks(outcome.text),
                    _CITE.format(example=source["number"]),
                ]
            ),
            sources=[{"type": "web", **source}],
            metadata={"sources": [source]},
        )


def _without_marks(text: str) -> str:
    """Drop a page's own ``[3]`` footnote marks: here that names our source 3."""
    parts = re.split(r"(```.*?```|`[^`\n]*`)", text, flags=re.DOTALL)
    parts[::2] = [re.sub(r"\[\d{1,3}\]", "", part) for part in parts[::2]]
    return "".join(parts)


def _is_web_address(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme.lower() in {"http", "https"} and bool(parts.netloc)


def _failure(message: str) -> ToolResult:
    return ToolResult(content=message, metadata={"sources": []}, success=False)


__all__ = ["CITING_TOOLS", "WebFetchTool", "WebSearchTool"]
