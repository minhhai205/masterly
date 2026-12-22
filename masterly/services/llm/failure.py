"""Which kind of model failure an exception is, so the page can say what to do.

The provider's own text stays in the logs: it is long, in English, and can
carry request URLs. The page shows one sentence per kind instead.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator

from .exceptions import (
    LLMAuthenticationError,
    LLMCircuitBreakerError,
    LLMModelNotFoundError,
    LLMProviderTransportError,
    LLMRateLimitError,
    LLMTimeoutError,
    ProviderContextWindowError,
)

MODEL_AUTH = "model_auth"
MODEL_NOT_FOUND = "model_not_found"
MODEL_RATE_LIMITED = "model_rate_limited"
MODEL_TIMEOUT = "model_timeout"
MODEL_UNREACHABLE = "model_unreachable"
MODEL_CONTEXT_TOO_LONG = "model_context_too_long"
MODEL_REJECTED = "model_rejected"
MODEL_PROVIDER_ERROR = "model_provider_error"

_BY_TYPE: tuple[tuple[tuple[type[BaseException], ...], str], ...] = (
    ((ProviderContextWindowError,), MODEL_CONTEXT_TOO_LONG),
    ((LLMAuthenticationError,), MODEL_AUTH),
    ((LLMModelNotFoundError,), MODEL_NOT_FOUND),
    ((LLMRateLimitError,), MODEL_RATE_LIMITED),
    ((LLMCircuitBreakerError,), MODEL_PROVIDER_ERROR),
    ((LLMTimeoutError, asyncio.TimeoutError, TimeoutError), MODEL_TIMEOUT),
    ((LLMProviderTransportError, ConnectionError), MODEL_UNREACHABLE),
)

# SDK and HTTP client errors, matched by name so none has to be imported here.
_BY_NAME = {
    "APITimeoutError": MODEL_TIMEOUT,
    "TimeoutException": MODEL_TIMEOUT,
    "ServerTimeoutError": MODEL_TIMEOUT,
    "APIConnectionError": MODEL_UNREACHABLE,
    "ConnectError": MODEL_UNREACHABLE,
    "NetworkError": MODEL_UNREACHABLE,
    "ClientConnectionError": MODEL_UNREACHABLE,
}


def _chain(exc: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def _status(exc: BaseException) -> int | None:
    for value in (
        getattr(exc, "status_code", None),
        getattr(exc, "status", None),
        getattr(getattr(exc, "response", None), "status_code", None),
    ):
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _by_status(status: int) -> str | None:
    if status in (401, 403):
        return MODEL_AUTH
    if status == 404:
        return MODEL_NOT_FOUND
    if status == 408:
        return MODEL_TIMEOUT
    if status == 429:
        return MODEL_RATE_LIMITED
    if status in (400, 422):
        return MODEL_REJECTED
    if status >= 500:
        return MODEL_PROVIDER_ERROR
    return None


def model_failure(exc: BaseException) -> str | None:
    """The kind of model failure behind *exc*, or None when it is not one."""
    for error in _chain(exc):
        for types, code in _BY_TYPE:
            if isinstance(error, types):
                return code
        for cls in type(error).__mro__:
            if cls.__name__ in _BY_NAME:
                return _BY_NAME[cls.__name__]
        status = _status(error)
        if status is not None and (code := _by_status(status)):
            return code
    return None


__all__ = [
    "MODEL_AUTH",
    "MODEL_CONTEXT_TOO_LONG",
    "MODEL_NOT_FOUND",
    "MODEL_PROVIDER_ERROR",
    "MODEL_RATE_LIMITED",
    "MODEL_REJECTED",
    "MODEL_TIMEOUT",
    "MODEL_UNREACHABLE",
    "model_failure",
]
