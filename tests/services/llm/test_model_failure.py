"""A model failure is named by its kind, so the page can say what to do."""

from __future__ import annotations

import asyncio

import pytest

from masterly.services.embedding.adapters.base import EmbeddingProviderError
from masterly.services.llm.exceptions import (
    LLMAuthenticationError,
    LLMConfigError,
    LLMModelNotFoundError,
    LLMRateLimitError,
    ProviderContextWindowError,
)
from masterly.services.llm.failure import model_failure
from masterly.services.session.turn_runtime import TurnRuntime, _Outcome


class APIConnectionError(Exception):
    """Named like the OpenAI SDK's, without importing it."""


class StatusError(Exception):
    def __init__(self, status_code: int) -> None:
        super().__init__("raw provider text")
        self.status_code = status_code


@pytest.mark.parametrize(
    "error,code",
    [
        (LLMAuthenticationError(), "model_auth"),
        (LLMModelNotFoundError(), "model_not_found"),
        (LLMRateLimitError(), "model_rate_limited"),
        (ProviderContextWindowError("too long", status_code=400), "model_context_too_long"),
        (asyncio.TimeoutError(), "model_timeout"),
        (APIConnectionError(), "model_unreachable"),
        (StatusError(403), "model_auth"),
        (StatusError(400), "model_rejected"),
        (StatusError(503), "model_provider_error"),
        # The embedding test that offered a speech model to an embedding call.
        (
            EmbeddingProviderError(
                "Embedding provider returned HTTP 404", status=404, body="{}", model="tts"
            ),
            "model_not_found",
        ),
    ],
)
def test_each_kind_of_failure_is_named(error, code):
    assert model_failure(error) == code


def test_a_wrapped_failure_is_found_through_its_cause():
    try:
        try:
            raise LLMAuthenticationError()
        except LLMAuthenticationError as inner:
            raise RuntimeError("Turn failed") from inner
    except RuntimeError as outer:
        assert model_failure(outer) == "model_auth"


def test_other_errors_are_not_model_failures():
    assert model_failure(ValueError("bad input")) is None
    assert model_failure(StatusError(302)) is None


def test_a_chat_turn_fails_with_the_kind_of_model_failure():
    outcome = _Outcome()
    TurnRuntime._fail(outcome, LLMAuthenticationError("raw provider text"))
    assert outcome.failure_code == "model_auth"
    TurnRuntime._fail(outcome, ValueError("bug"))
    assert outcome.failure_code == "internal_error"
    TurnRuntime._fail(outcome, LLMConfigError("none"))
    assert outcome.failure_code == "model_not_configured"


def test_a_failed_provider_call_keeps_its_http_status():
    from masterly.services.llm.factory import _failure
    from masterly.services.llm.error_mapping import map_error
    from masterly.services.llm.provider_core.base import failed_response

    class NotFound(Exception):
        status_code = 404

    response = failed_response("Error: model not found", NotFound())
    error = map_error(_failure(response), provider="custom")
    assert model_failure(error) == "model_not_found"
    assert "model not found" in str(error)


def test_a_failed_turn_reports_the_kind_of_model_failure(monkeypatch):
    from masterly.core.context import UnifiedContext
    from masterly.core.stream import StreamEventType
    from masterly.runtime import orchestrator

    class Failing:
        async def run(self, context, bus):
            raise StatusError(404)

    monkeypatch.setattr(orchestrator, "get_capability", lambda name: Failing())

    async def events():
        return [event async for event in orchestrator.run_turn(UnifiedContext())]

    error = next(e for e in asyncio.run(events()) if e.type == StreamEventType.ERROR)
    assert error.metadata["turn_terminal"] is True
    assert error.metadata["error_code"] == "model_not_found"
