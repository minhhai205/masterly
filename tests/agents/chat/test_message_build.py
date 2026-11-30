"""The compressed-history summary must reach the final LLM messages.

Regression test: ``ContextBuilder`` emits the summary as a leading
``role: "system"`` entry in ``conversation_history``; the agentic pipeline
used to filter history to user/assistant roles, silently dropping it.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from masterly.agents.chat.agentic_pipeline import AgenticChatPipeline
from masterly.core.context import UnifiedContext


@pytest.fixture(autouse=True)
def _model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "masterly.agents.loop.pipeline.get_llm_config",
        lambda: SimpleNamespace(binding="openai", model="gpt-test", api_key="k", base_url="u"),
    )


def test_summary_system_message_reaches_messages() -> None:
    pipeline = AgenticChatPipeline(language="en")
    context = UnifiedContext(
        session_id="s1",
        user_message="next question",
        conversation_history=[
            {"role": "system", "content": "earlier turns summary"},
            {"role": "user", "content": "old question"},
            {"role": "assistant", "content": "old answer"},
        ],
    )

    messages = pipeline._build_loop_messages(
        context=context,
        enabled_tools=[],
    )

    # The summary rides directly after the main system prompt, before history.
    assert messages[1]["role"] == "system"
    assert "earlier turns summary" in str(messages[1]["content"])
    assert messages[2] == {"role": "user", "content": "old question"}
    # Exactly one summary injection — no duplicates elsewhere.
    summary_count = sum(
        1
        for m in messages[1:]
        if m["role"] == "system" and "earlier turns summary" in str(m["content"])
    )
    assert summary_count == 1


def test_empty_system_entries_still_filtered() -> None:
    pipeline = AgenticChatPipeline(language="en")
    context = UnifiedContext(
        session_id="s1",
        user_message="q",
        conversation_history=[
            {"role": "system", "content": "   "},
            {"role": "user", "content": "old question"},
        ],
    )

    messages = pipeline._build_loop_messages(
        context=context,
        enabled_tools=[],
    )

    assert messages[1] == {"role": "user", "content": "old question"}


@pytest.mark.parametrize(("language", "label"), [("vi", "Tiếng Việt"), ("en", "English")])
def test_the_answer_follows_the_question_and_the_interface_only_breaks_ties(
    language: str, label: str
) -> None:
    def system(context: UnifiedContext) -> str:
        pipeline = AgenticChatPipeline(language=language)
        return str(pipeline._build_loop_messages(context=context, enabled_tools=[])[0]["content"])

    following = system(UnifiedContext(session_id="s1", user_message="Hi"))
    assert "in the language of the user's latest question" in following
    assert f"when there is none, use {label}" in following

    fixed = system(
        UnifiedContext(session_id="s1", user_message="Hi", metadata={"reply_language_fixed": True})
    )
    assert f"strictly in {label}" in fixed and "latest question" not in fixed
