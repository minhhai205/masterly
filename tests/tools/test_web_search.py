"""The web tools: numbered sources, and failures that stay inside the tool."""

from __future__ import annotations

import asyncio
import json

from masterly.core.citations import CitationLedger
from masterly.runtime.registry.tool_registry import get_tool_registry
from masterly.services.web_page import FetchOutcome
from masterly.tools import web_search as module
from masterly.tools.web_search import WebFetchTool, WebSearchTool


def _results(*urls, **extra):
    return {
        "search_results": [
            {"title": f"Title {url}", "url": url, "snippet": f"About {url}"} for url in urls
        ],
        **extra,
    }


def _search(monkeypatch, found, ledger=None, query="q"):
    def fake(_query, **_kwargs):
        if isinstance(found, Exception):
            raise found
        return found

    monkeypatch.setattr(module, "web_search", fake)
    return asyncio.run(WebSearchTool().execute(query=query, _citations=ledger))


def test_numbers_run_on_across_searches_and_a_page_keeps_its_own(monkeypatch):
    ledger = CitationLedger([{"number": 4, "url": "https://old.com/", "title": "Old"}])
    first = _search(monkeypatch, _results("https://a.com/x", "https://old.com"), ledger)
    second = _search(monkeypatch, _results("https://b.com", "https://a.com/x/#part"), ledger)
    assert [s["number"] for s in first.metadata["sources"]] == [5, 4]
    assert [s["number"] for s in second.metadata["sources"]] == [6, 5]
    assert "[5] Title https://a.com/x" in first.content and "About https://a.com/x" in first.content
    assert [s["number"] for s in ledger.found] == [4, 5, 6]
    json.dumps([first.metadata, ledger.found])


def test_a_failed_search_says_so_without_its_details(monkeypatch):
    result = _search(monkeypatch, RuntimeError("proxy http://user:secret@host failed"))
    assert not result.success and "secret" not in result.content + str(result.metadata)
    assert not _search(monkeypatch, {"error_code": "web_search_disabled"}).success
    empty = _search(monkeypatch, _results())
    assert empty.success and "No results" in empty.content


def test_a_skipped_engine_is_named_and_bad_addresses_dropped(monkeypatch):
    result = _search(
        monkeypatch,
        _results(
            "javascript:alert(1)", "http://[bad", "https://ok.com",
            search_fallback={"requested": "tavily", "used": "duckduckgo", "failures": ["key=1"]},
        ),
    )
    assert [s["url"] for s in result.metadata["sources"]] == ["https://ok.com"]
    assert result.metadata["unavailable"] == "tavily" and "key=1" not in str(result.metadata)


def test_reading_a_found_page_reuses_its_number(monkeypatch):
    ledger = CitationLedger()
    _search(monkeypatch, _results("https://a.com", "https://b.com"), ledger)

    async def fetch(url, **_kwargs):
        return FetchOutcome(ok=True, text="Body[7] and `a[7]`", url=url, title="B")

    monkeypatch.setattr(module, "fetch_page", fetch)
    result = asyncio.run(WebFetchTool().execute(url="https://b.com/", _citations=ledger))
    assert result.metadata["sources"][0]["number"] == 2 and "Body and `a[7]`" in result.content

    async def unreadable(url, **_kwargs):
        return FetchOutcome(ok=False, url=url, error="The page answered HTTP 404.")

    monkeypatch.setattr(module, "fetch_page", unreadable)
    result = asyncio.run(WebFetchTool().execute(url="https://c.com", _citations=ledger))
    assert not result.success and "404" in result.content and len(ledger.found) == 2


def test_both_tools_are_registered_with_their_instructions():
    registry = get_tool_registry()
    names = ["web_search", "web_fetch"]
    assert set(names) <= set(registry.list_tools())
    text = registry.build_prompt_text(names, format="list_with_usage")
    assert text.count("When to use") == 2
