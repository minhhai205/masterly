"""Reading a page: only the public internet, and only its readable part."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from masterly.services.web_page.fetch import MAX_RESPONSE_BYTES, _is_public, fetch_page
from masterly.services.web_page.html_extractor import extract_article_markdown

PUBLIC = "93.184.216.34"


def _fetch(url, answer, *, addresses=(PUBLIC,), **kwargs):
    requests: list[httpx.Request] = []

    def handle(request):
        requests.append(request)
        return answer(request) if callable(answer) else answer

    async def resolve(hostname):
        return [hostname] if hostname[0].isdigit() else list(addresses)

    outcome = asyncio.run(
        fetch_page(url, transport=httpx.MockTransport(handle), resolve=resolve, **kwargs)
    )
    return outcome, requests


def _page(body: str, **headers) -> httpx.Response:
    return httpx.Response(200, html=body, headers=headers)


def test_connects_to_the_checked_address_under_the_real_name():
    outcome, (request,) = _fetch(
        "https://example.com/p?q=1#part",
        _page("<html><title>T</title><body><p>Hello</p></body></html>"),
    )
    assert outcome.ok and outcome.title == "T" and "Hello" in outcome.text
    assert outcome.url == "https://example.com/p?q=1#part"
    assert str(request.url) == f"https://{PUBLIC}/p?q=1"
    assert request.headers["host"] == "example.com"
    assert request.extensions["sni_hostname"] == "example.com"


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0",
     "::1", "fe80::1", "fd00::1", "::ffff:127.0.0.1", "224.0.0.1", "not-an-address"],
)
def test_only_public_addresses_are_public(address):
    assert not _is_public(address)
    outcome, requests = _fetch("https://example.com/", _page("x"), addresses=(PUBLIC, address))
    assert not outcome.ok and not requests


def test_a_redirect_is_checked_before_it_is_followed():
    outcome, requests = _fetch(
        "https://example.com/", httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})
    )
    assert not outcome.ok and len(requests) == 1
    outcome, requests = _fetch(
        "https://example.com/", httpx.Response(302, headers={"location": "/again"})
    )
    assert not outcome.ok and "redirected" in outcome.error


@pytest.mark.parametrize(
    "url", ["", "ftp://example.com/", "file:///etc/passwd", "http://example.com:6379/", "https://[x"]
)
def test_odd_addresses_are_refused(url):
    outcome, requests = _fetch(url, _page("x"))
    assert not outcome.ok and outcome.error and not requests


def test_failures_come_back_as_a_reason():
    assert "404" in _fetch("https://example.com/", httpx.Response(404))[0].error
    pdf = httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})
    assert "pdf" in _fetch("https://example.com/", pdf)[0].error
    assert "readable" in _fetch("https://example.com/", _page("<html><body></body></html>"))[0].error

    def broken(request):
        raise httpx.ConnectError("secret detail", request=request)

    assert "secret" not in _fetch("https://example.com/", broken)[0].error


def test_text_is_bounded():
    outcome, _ = _fetch(
        "https://example.com/", _page(f"<p>{'word ' * 1000}</p>"), max_chars=600
    )
    assert outcome.truncated and len(outcome.text) < 640
    huge = httpx.Response(200, text="a" * (MAX_RESPONSE_BYTES + 10))
    assert len(_fetch("https://example.com/", huge, max_chars=10**9)[0].text) < 60_000


def test_the_article_is_kept_and_the_page_around_it_dropped():
    title, text = extract_article_markdown(
        "<html><head><title>Cells | Site</title></head><body><nav>Home Products</nav>"
        "<main><article><h1>Cells</h1><p>A <b>cell</b> <a href='/d'>divides</a>.</p>"
        "<button>Share</button>tail text<figure><figcaption>Figure one</figcaption></figure>"
        "<ul><li>one</li><li>two</li></ul><img src='x.png' alt='pic'></article></main>"
        "<footer>Legal</footer><script>alert(1)</script></body></html>"
    )
    assert title == "Cells"
    assert "# Cells" in text and "A **cell** divides." in text and "- one\n- two" in text
    assert "tail text" in text and text.count("Figure one") == 1
    for gone in ("Products", "Legal", "alert", "Share", "x.png"):
        assert gone not in text
