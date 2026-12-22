"""Read-only provider connectivity and model discovery, without a model invocation."""

from __future__ import annotations

import asyncio
from urllib.parse import urlsplit

import aiohttp

from masterly.services.llm.cloud_provider import _auth_binding, _get_aiohttp_connector
from masterly.services.llm.utils import build_auth_headers, collect_model_names


def _item_categories(item: object) -> set[str] | None:
    """What one listed model is for, by its metadata; None when it has none.

    Only explicit metadata counts here. Model names are not proof.
    """
    if not isinstance(item, dict):
        return None
    methods = item.get("supportedGenerationMethods", item.get("supported_generation_methods"))
    architecture = item.get("architecture") or {}
    if not isinstance(architecture, dict):
        architecture = {}

    def values(value):
        return value if isinstance(value, list) else []

    input_values = [
        *values(architecture.get("input_modalities")),
        *values(item.get("input_modalities")),
    ]
    output_values = [
        *values(architecture.get("output_modalities")),
        *values(item.get("output_modalities")),
    ]
    if not isinstance(methods, list) and not output_values and item.get("type") != "embedding":
        return None
    detected: set[str] = set()
    inputs = {str(value).lower() for value in input_values}
    outputs = {str(value).lower() for value in output_values}
    if isinstance(methods, list):
        if any(
            method in {"generateContent", "generateMessage", "chat", "completion"}
            for method in methods
        ):
            detected.add("llm")
        if any(
            method in {"embedContent", "batchEmbedContents", "embedText", "embedding"}
            for method in methods
        ):
            detected.add("embedding")
    # Understanding an image/video is not evidence of generating one.
    # Audio input/output is reported separately from visual generation.
    if "audio" in inputs | outputs:
        detected.add("voice")
    if outputs & {"image", "video"}:
        detected.add("generation")
    if "text" in outputs and item.get("type") != "embedding":
        detected.add("llm")
    if item.get("type") == "embedding":
        detected.add("embedding")
    return detected


def detect_capabilities(items: list) -> list[dict]:
    """Only explicit metadata establishes support. Model names are not proof."""
    detected: set[str] = set()
    for item in items:
        detected |= _item_categories(item) or set()
    return [{"category": category, "evidence": "metadata"} for category in sorted(detected)]


# The kinds a model list is filtered by on the settings page.
MODEL_KINDS = ("llm", "embedding")


def _bare(model_id: str) -> str:
    return model_id.removeprefix("models/")


def _listed_models(items: list, kinds: dict[str, list[str]] | None = None) -> list[dict]:
    """Each listed model, with what it is for when the provider says so."""
    known = dict(kinds or {})
    for item in items:
        categories = _item_categories(item)
        name = collect_model_names([item])
        if categories is not None and name:
            known.setdefault(_bare(name[0]), sorted(categories & set(MODEL_KINDS)))
    models = []
    for model in dict.fromkeys(collect_model_names(items)):
        entry: dict = {"id": model}
        if _bare(model) in known:
            entry["kinds"] = known[_bare(model)]
        models.append(entry)
    return models


GEMINI_HOST = "generativelanguage.googleapis.com"


async def _gemini_kinds(session, base_url: str, api_key: str | None) -> dict[str, list[str]]:
    """What Gemini models are for, from its own model list.

    Its OpenAI-compatible list gives names only, so a speech or image model
    could otherwise be offered as an embedding model.
    """
    if not api_key:
        return {}
    url = f"{base_url.removesuffix('/openai')}/models"
    try:
        async with session.get(
            url,
            headers={"x-goog-api-key": api_key},
            params={"pageSize": "1000"},
            allow_redirects=False,
        ) as response:
            if response.status != 200:
                return {}
            payload = await response.json()
    except (aiohttp.ClientError, ValueError, OSError, asyncio.TimeoutError, TimeoutError):
        return {}
    items = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return {}
    kinds = {}
    for item in items:
        categories = _item_categories(item)
        name = collect_model_names([item])
        if categories is not None and name:
            kinds[_bare(name[0])] = sorted(categories & set(MODEL_KINDS))
    return kinds


def test_search_access(
    binding: str, base_url: str, api_key: str | None, *, proxy: str = "", max_results: int = 1
):
    """Test exactly one search adapter, never a fallback or live credentials."""
    from masterly.services.config.provider_runtime import (
        search_missing_credential,
        search_provider_spec,
    )
    from masterly.services.search.providers import get_provider

    spec = search_provider_spec(binding)
    if not spec or binding == "none":
        raise ValueError("Choose a supported search provider.")
    missing = search_missing_credential(binding, api_key or "", base_url)
    if missing:
        raise ValueError(f"Search provider requires {missing}.")
    kwargs = {"api_key": api_key or "", "base_url": base_url, "max_results": max_results}
    if proxy:
        kwargs["proxy"] = proxy
    response = get_provider(binding, **kwargs).search(
        "Masterly configuration health check", **kwargs
    )
    if not (response.answer or response.search_results):
        raise ValueError("Search provider returned no answer or results.")
    return response


async def probe_search_provider(binding: str, base_url: str, api_key: str | None) -> dict:
    from masterly.services.config.provider_runtime import search_missing_credential

    if search_missing_credential(binding, api_key or "", base_url):
        return {"status": "auth_error", "models": []}
    try:
        await asyncio.wait_for(
            asyncio.to_thread(test_search_access, binding, base_url, api_key), timeout=25
        )
        return {
            "status": "connected",
            "models": [],
            "capabilities": [{"category": "search", "evidence": "metadata"}],
        }
    except TimeoutError:
        return {"status": "timeout", "models": []}
    except Exception:
        # No upstream exception text: it may contain the submitted key.
        return {"status": "http_error", "models": []}


async def probe_provider(
    binding: str,
    base_url: str,
    api_key: str | None = None,
    api_format: str = "auto",
    extra_headers: dict[str, str] | None = None,
    api_version: str = "",
) -> dict:
    """A successful, recognized listing verifies access to that endpoint only.

    Unsupported discovery never implies valid credentials. Errors are intentionally
    structured: upstream bodies/exception strings can contain credentials or URLs.
    No configuration writes or billable inference calls are made here.
    """
    if binding == "volcengine_speech":
        return {"status": "unavailable", "models": []}
    base_url = base_url.strip().rstrip("/")
    try:
        parsed = urlsplit(base_url)
        valid = parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username
        # Accessing .port validates malformed/non-numeric ports as well.
        parsed.port
    except ValueError:
        valid = False
    if not valid:
        return {"status": "invalid_url", "models": []}
    # Other services store the full inference endpoint. Discovery lives beside it.
    for suffix in (
        "/embeddings",
        "/audio/speech",
        "/audio/transcriptions",
        "/images/generations",
        "/videos/generations",
        "/chat/completions",
        "/responses",
        "/messages",
        "/api/embed",
        "/api/embeddings",
    ):
        if base_url.endswith(suffix):
            base_url = base_url.removesuffix(suffix)
            break
    headers = build_auth_headers(api_key, _auth_binding(binding, api_format))
    headers.pop("Content-Type", None)
    headers.update(extra_headers or {})
    url = f"{base_url}/models"
    params = (
        {"api-version": api_version}
        if api_version and binding in {"azure", "azure_openai"}
        else None
    )
    if binding == "ollama":
        url = f"{base_url.removesuffix('/v1')}/api/tags"
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=20),
            connector=_get_aiohttp_connector(),
            trust_env=True,
        ) as session:
            # Do not forward custom credentials to another host on a redirect.
            async with session.get(
                url, headers=headers, params=params, allow_redirects=False
            ) as response:
                if response.status in {401, 403}:
                    return {"status": "auth_error", "models": [], "http_status": response.status}
                if response.status in {404, 405, 501}:
                    return {"status": "unavailable", "models": [], "http_status": response.status}
                if response.status == 429:
                    return {"status": "rate_limited", "models": [], "http_status": 429}
                if response.status != 200:
                    return {"status": "http_error", "models": [], "http_status": response.status}
                try:
                    payload = await response.json()
                except (ValueError, aiohttp.ContentTypeError):
                    return {"status": "unavailable", "models": []}
                items = (
                    payload
                    if isinstance(payload, list)
                    else (
                        payload.get("data", payload.get("models"))
                        if isinstance(payload, dict)
                        else None
                    )
                )
                if not isinstance(items, list):
                    return {"status": "unavailable", "models": []}
                if items and not collect_model_names(items):
                    return {"status": "unavailable", "models": []}
                gemini = (
                    await _gemini_kinds(session, base_url, api_key)
                    if urlsplit(base_url).hostname == GEMINI_HOST
                    and all(_item_categories(item) is None for item in items)
                    else None
                )
                result = {"status": "connected", "models": _listed_models(items, gemini)}
                capabilities = detect_capabilities(items)
                if capabilities:
                    result["capabilities"] = capabilities
                return result
    except (asyncio.TimeoutError, TimeoutError):
        return {"status": "timeout", "models": []}
    except (aiohttp.ClientError, ValueError, OSError):
        return {"status": "unreachable", "models": []}
