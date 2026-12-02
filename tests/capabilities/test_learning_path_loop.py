"""The tutor joins the answer loop only on a path's conversation."""

from __future__ import annotations

import pytest

from masterly.agents.chat.agentic_pipeline import AgenticChatPipeline
from masterly.agents.learning_path.pipeline import TutorLoopPipeline
from masterly.capabilities.learning_path.loop import LearningPathLoop
from masterly.capabilities.learning_path.mode import tool_is_allowed
from masterly.core.context import TurnRuntimeContext, UnifiedContext
from masterly.runtime.orchestrator import get_capability
from masterly.services.llm.config import LLMConfig


@pytest.fixture(autouse=True)
def model(monkeypatch):
    monkeypatch.setattr(
        "masterly.agents.loop.pipeline.get_llm_config",
        lambda: LLMConfig(model="m", api_key="k", binding="openai"),
    )

TUTOR_TOOLS = {"mastery_status", "mastery_profile", "mastery_build", "mastery_revise"}


def _context(**metadata) -> UnifiedContext:
    return UnifiedContext(
        session_id="s1",
        user_message="Hi",
        runtime=TurnRuntimeContext(turn_id="t1"),
        metadata=metadata,
    )


def test_tutor_tools_mount_only_on_a_path():
    chat = AgenticChatPipeline(language="en")
    assert not TUTOR_TOOLS & set(chat._compose_enabled_tools(_context()))
    on_path = _context(learning_path_id="p1", learning_mode="outline")
    assert TUTOR_TOOLS <= set(chat._compose_enabled_tools(on_path))


def test_the_server_adds_the_path_mode_session_and_turn():
    loop = LearningPathLoop()
    context = _context(learning_path_id="p1", learning_mode="outline")
    added = loop.augment_kwargs("mastery_build", {"modules": []}, context)
    assert added == {
        "modules": [],
        "_path_id": "p1",
        "_learning_mode": "outline",
        "_session_id": "s1",
        "_turn_id": "t1",
        "_attachments": None,
    }
    assert loop.augment_kwargs("web_search", {"query": "x"}, context) == {"query": "x"}
    assert loop.augment_kwargs("mastery_build", {}, _context()) == {}


def test_the_tutor_prompt_opens_with_the_tutor_and_its_mode():
    pipeline = TutorLoopPipeline(language="vi")
    context = _context(learning_path_id="p1", learning_mode="outline")
    blocks = pipeline._prompt_assembler.foundation_blocks(context)
    assert [b.name for b in blocks][:2] == ["tutor", "session_mode"]
    assert "designing this learning path's outline" in blocks[1].content
    assert all(block.content.strip() for block in blocks)
    # Engine copy still comes from chat's pack underneath.
    assert pipeline._prompts["notices"]["tool_error"]


def test_capability_and_modes():
    assert get_capability("learning_path").manifest.name == "learning_path"
    assert tool_is_allowed("mastery_build", "outline") and not tool_is_allowed("mastery_build", "study")
    assert tool_is_allowed("mastery_status", "review")
