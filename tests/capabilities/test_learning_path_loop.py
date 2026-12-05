"""The tutor joins the answer loop only on a path's conversation."""

from __future__ import annotations

import pytest

from masterly.agents.chat.agentic_pipeline import AgenticChatPipeline
from masterly.agents.learning_path.pipeline import TutorLoopPipeline
from masterly.capabilities.learning_path.loop import LearningPathLoop, posted_a_card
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

TUTOR_TOOLS = {
    "mastery_status",
    "mastery_profile",
    "mastery_build",
    "mastery_revise",
    "mastery_quiz",
    "mastery_grade",
    "mastery_skip_question",
    "mastery_mode",
    "mastery_assess",
    "mastery_repair_question",
    "mastery_defer_objective",
}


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
        "_knowledge": None,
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
    assert tool_is_allowed("mastery_status", "outline") and tool_is_allowed("mastery_status", "study")


def test_questions_belong_to_study():
    for tool in (
        "mastery_quiz",
        "mastery_grade",
        "mastery_skip_question",
        "mastery_assess",
        "mastery_repair_question",
        "mastery_defer_objective",
    ):
        assert tool_is_allowed(tool, "study")
        assert not tool_is_allowed(tool, "outline")


def test_posing_a_question_ends_the_turn_on_its_card():
    loop = LearningPathLoop()
    context = _context(learning_path_id="p1", learning_mode="study")
    added = loop.augment_kwargs("mastery_quiz", {}, context)
    assert loop.final_text_override(context, "") is None
    added["_end_turn_on_card"]()
    assert posted_a_card(context)
    assert loop.final_text_override(context, "") == ""
    # Prose written in a later tool-less round is the answer, as written.
    assert loop.final_text_override(context, "Đây là câu hỏi.") is None
    assert loop.finish_instruction(context, "Thử câu này nhé:") is None


def test_a_question_asked_for_but_never_posted_is_sent_back():
    loop = LearningPathLoop()
    context = _context(learning_path_id="p1", learning_mode="study")
    loop.augment_kwargs("mastery_quiz", {}, context)
    assert "no question card was successfully posted" in loop.finish_instruction(context, "Xong.")


@pytest.mark.parametrize(
    "reply",
    [
        "Giờ mình thử câu này nhé:",
        "Cùng làm câu sau dưới đây nhé.",
        "Câu hỏi nằm ngay bên dưới.",
        "Let's see if you remember it. Here's a question",
        "Có bốn phương án, hãy chọn một.",
    ],
)
def test_a_reply_promising_a_question_it_never_posed_is_sent_back(reply):
    loop = LearningPathLoop()
    context = _context(learning_path_id="p1", learning_mode="study")
    assert "never posed one" in loop.finish_instruction(context, reply)


def test_a_question_written_out_as_text_is_sent_back_unless_a_verdict_is_being_explained():
    loop = LearningPathLoop()
    written = "Đáp án nào đúng?\nA. Hà Nội\nB. Huế\nC. Đà Nẵng"
    context = _context(learning_path_id="p1", learning_mode="study")
    assert "call mastery_quiz" in loop.finish_instruction(context, written)
    graded = _context(
        learning_path_id="p1", learning_mode="study", question_card_grade={"is_correct": True}
    )
    assert loop.finish_instruction(graded, written) is None
    plain = "Phần này nói về thủ đô. Bạn đã hiểu rồi."
    assert loop.finish_instruction(context, plain) is None


def test_the_tutor_is_told_what_the_card_already_settled():
    loop = LearningPathLoop()
    graded = _context(
        learning_path_id="p1",
        question_card_grade={
            "is_correct": False,
            "mastered": False,
            "result": {"learner_answer": "B"},
        },
    )
    seed = loop.pre_loop_seed(graded)
    assert "already graded it: incorrect" in seed and 'answered "B"' in seed
    assert "do not call mastery_grade" in seed
    skipped = _context(learning_path_id="p1", question_card_skip={"skipped": True})
    assert "declined the open question" in loop.pre_loop_seed(skipped)
    assert loop.pre_loop_seed(_context(learning_path_id="p1")) == ""


def test_switching_mode_repoints_the_rest_of_the_turn():
    loop = LearningPathLoop()
    assert loop.rebinding_tools == ("mastery_mode",)
    context = _context(learning_path_id="p1", learning_mode="outline")
    added = loop.augment_kwargs("mastery_mode", {"mode": "study"}, context)
    added["_bind_active_mode"]("study")
    assert context.metadata["learning_mode"] == "study"
    assert context.metadata["learning_mode_changed"] is True
    assert "_bind_active_mode" not in loop.augment_kwargs("mastery_quiz", {}, context)


def test_the_study_mode_has_its_own_framing():
    pipeline = TutorLoopPipeline(language="vi")
    blocks = pipeline._prompt_assembler.foundation_blocks(
        _context(learning_path_id="p1", learning_mode="study")
    )
    assert "This mode is for learning" in blocks[1].content
