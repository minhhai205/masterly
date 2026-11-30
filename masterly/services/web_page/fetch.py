"""Download one public web page and return its readable text.

The model chooses the address, so the request may only reach the public
internet: every host, including each redirect, is resolved here and must have
public addresses only, and the connection goes to the very address that was
checked. Resolving a second time would let the name answer differently.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from functools import lru_cache
import ipaddress
import logging
import re
import socket
from urllib.parse import urljoin, urlsplit

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

from masterly.db.config import PROJECT_ROOT

from .html_extractor import extract_article_markdown

logger = logging.getLogger(__name__)

DEFAULT_MAX_CHARS = 20_000
MAX_CHARS = 50_000
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_REDIRECTS = 5
TIMEOUT_SECONDS = 15.0
# Bounds the whole page, redirects and a slow body included.
TOTAL_TIMEOUT_SECONDS = 30.0

_REDIRECTS = frozenset({301, 302, 303, 307, 308})
_PORTS = {"http": 80, "https": 443}
_HTML_RE = re.compile(r"<(?:!doctype|html|head|body|article|div|p)\b", re.IGNORECASE)

Resolver = Callable[[str], Awaitable[list[str]]]


@dataclass(frozen=True)
class FetchOutcome:
    """The page's text, or a one-line reason there is none."""

    ok: bool
    text: str = ""
    url: str = ""
    title: str = ""
    truncated: bool = False
    error: str = ""


class _SiteSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    public_url: str = ""


@lru_cache(maxsize=1)
def _user_agent() -> str:
    """Who is asking. Some sites, Wikipedia among them, refuse a client that
    does not say where it comes from."""
    site = _SiteSettings().public_url.strip()
    return f"Masterly/1.0 (+{site})" if site else "Masterly/1.0"


class _Refused(Exception):
    """The page cannot be read; the message is safe to show."""


async def fetch_page(
    url: str,
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
    transport: httpx.AsyncBaseTransport | None = None,
    resolve: Resolver | None = None,
) -> FetchOutcome:
    """Read ``url``. ``transport`` and ``resolve`` are replaced in tests."""
    address = (url or "").strip().strip("`\"'<>")
    limit = max(500, min(int(max_chars), MAX_CHARS))
    try:
        async with asyncio.timeout(TOTAL_TIMEOUT_SECONDS):
            final_url, html, raw = await _download(address, transport, resolve or _resolve)
            title, text = await asyncio.to_thread(_readable, html, raw)
    except _Refused as exc:
        return FetchOutcome(ok=False, url=address, error=str(exc))
    except (TimeoutError, httpx.TimeoutException):
        return FetchOutcome(ok=False, url=address, error="The page took too long to answer.")
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        logger.info("Could not read %s: %s", address, exc)
        return FetchOutcome(ok=False, url=address, error="The page could not be reached.")
    if not text:
        return FetchOutcome(ok=False, url=final_url, error="The page has no readable text.")
    truncated = len(text) > limit
    if truncated:
        text = text[:limit].rstrip() + "\n…[truncated]"
    return FetchOutcome(ok=True, text=text, url=final_url, title=title, truncated=truncated)


async def _download(
    url: str, transport: httpx.AsyncBaseTransport | None, resolve: Resolver
) -> tuple[str, bool, str]:
    # No proxy or credentials from the environment: either would change where
    # the request really goes.
    async with httpx.AsyncClient(
        timeout=TIMEOUT_SECONDS, transport=transport, trust_env=False, follow_redirects=False
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            target, host, hostname = await _checked_target(url, resolve)
            async with client.stream(
                "GET",
                target,
                headers={
                    "Host": host,
                    "User-Agent": _user_agent(),
                    "Accept": "text/html,text/plain;q=0.9,*/*;q=0.5",
                },
                # The certificate is checked against the name, not the address.
                extensions={"sni_hostname": hostname},
            ) as response:
                location = response.headers.get("location")
                if response.status_code in _REDIRECTS and location:
                    url = urljoin(url, location)
                    continue
                if response.status_code >= 400:
                    raise _Refused(f"The page answered HTTP {response.status_code}.")
                content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if content_type and not _is_text(content_type):
                    raise _Refused(f"The address is not a text page ({content_type}).")
                raw = await _read(response)
                return url, "html" in content_type or not content_type, raw
    raise _Refused("The page redirected too many times.")


async def _checked_target(url: str, resolve: Resolver) -> tuple[httpx.URL, str, str]:
    """The URL with its host replaced by a checked address, and the real host."""
    try:
        parts = urlsplit(url)
        hostname, port = parts.hostname or "", parts.port
    except ValueError:
        raise _Refused("The address is not valid.") from None
    scheme = parts.scheme.lower()
    if scheme not in _PORTS or not hostname:
        raise _Refused("Only http:// and https:// addresses can be read.")
    if port not in {None, _PORTS[scheme]}:
        raise _Refused("Only the standard web ports can be read.")
    try:
        hostname = hostname.encode("idna").decode("ascii")
    except UnicodeError:
        raise _Refused("The address is not valid.") from None
    addresses = await resolve(hostname)
    if not addresses:
        raise _Refused("The address does not exist.")
    if not all(_is_public(address) for address in addresses):
        raise _Refused("The address is not on the public internet.")
    host = f"[{hostname}]" if ":" in hostname else hostname
    target = httpx.URL(url).copy_with(host=addresses[0], fragment=None, username=None, password=None)
    return target, host, hostname


async def _resolve(hostname: str) -> list[str]:
    try:
        rows = await asyncio.get_running_loop().getaddrinfo(
            hostname, None, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP
        )
    except (OSError, UnicodeError):
        return []
    addresses = [str(row[4][0]) for row in rows]
    # IPv4 first: container networks often have no route for IPv6.
    return sorted(dict.fromkeys(addresses), key=lambda address: ":" in address)


def _is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def _is_text(content_type: str) -> bool:
    return content_type.startswith("text/") or content_type.endswith(("json", "xml"))


async def _read(response: httpx.Response) -> str:
    data = bytearray()
    chunks: AsyncIterator[bytes] = response.aiter_bytes()
    async for chunk in chunks:
        data.extend(chunk)
        if len(data) >= MAX_RESPONSE_BYTES:
            break
    try:
        return bytes(data[:MAX_RESPONSE_BYTES]).decode(response.encoding or "utf-8", "replace")
    except LookupError:
        return bytes(data[:MAX_RESPONSE_BYTES]).decode("utf-8", "replace")


def _readable(html: bool, raw: str) -> tuple[str, str]:
    if html and _HTML_RE.search(raw):
        try:
            return extract_article_markdown(raw)
        except Exception:
            # A malformed page still has words in it.
            logger.debug("Structured extraction failed", exc_info=True)
            raw = re.sub(r"(?is)<(script|style)\b.*?</\1>|<[^>]+>", " ", raw)
            return "", re.sub(r"\s+", " ", raw).strip()
    return "", raw.strip()


__all__ = ["DEFAULT_MAX_CHARS", "MAX_CHARS", "FetchOutcome", "fetch_page"]
