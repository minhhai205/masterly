"""Conversations of a learning path: opened on the path, answered by its tutor, one turn at a time."""

from __future__ import annotations

import asyncio

import pytest
from pydantic import ValidationError

from masterly.core.stream import StreamEvent, StreamEventType
from masterly.db.engine import dispose_engine
from masterly.learning.models import PathState
from masterly.multi_user.context import current_user_for, set_current_user
from masterly.runtime import orchestrator
from masterly.services.learning_paths import LearningPathStore
from masterly.services.llm import config as llm_config_module
from masterly.services.llm.config import LLMConfig
from masterly.services.session import turn_runtime as runtime_module
from masterly.services.session.store import ChatStore, PathBusy
from masterly.services.session.turn_protocol import parse_command
from masterly.services.session.turn_runtime import TurnRejected, TurnRuntime
from tests.conftest import new_learner, new_owner


@pytest.fixture
def scripted(monkeypatch, needs_db):
    seen: list = []
    gate: dict[str, asyncio.Event] = {}

    async def fake_turn(context):
        seen.append(context)
        if "wait" in gate:
            await gate["wait"].wait()
        yield StreamEvent(
            type=StreamEventType.CONTENT,
            content="Let us design it.",
            metadata={"call_id": "r1", "call_kind": "agent_loop_round"},
        )
        yield StreamEvent(type=StreamEventType.DONE, metadata={"status": "completed"})

    async def fake_title(question, _answer):
        return "Title"

    monkeypatch.setattr(orchestrator, "run_turn", fake_turn)
    monkeypatch.setattr(runtime_module, "generate_title", fake_title)
    monkeypatch.setattr(
        llm_config_module, "get_llm_config", lambda: LLMConfig(model="m", api_key="k", binding="openai")
    )

    def run(scenario, account=None):
        owner = account or new_owner()

        async def main():
            set_current_user(current_user_for(owner))
            runtime = TurnRuntime()
            try:
                path = await LearningPathStore(owner.id).create("Learn calculus", PathState())
                return await scenario(runtime, ChatStore(owner.id), path.id)
            finally:
                await runtime.close()
                await dispose_engine()

        return asyncio.run(main())

    run.seen = seen
    run.gate = gate
    return run


async def _finish(runtime, turn_id):
    return [event async for event in runtime.subscribe_turn(turn_id, 0)]


def test_a_question_on_a_path_opens_its_conversation_and_reaches_the_tutor(scripted):
    async def scenario(runtime, store, path_id):
        turn = await runtime.start_turn("Design my outline", path_id=path_id)
        await _finish(runtime, turn["id"])
        session = await store.get_session(turn["session_id"])
        assert session["path_id"] == path_id
        assert session["preferences"]["learning_mode"] == "outline"
        assert turn["capability"] == "learning_path"
        context = scripted.seen[-1]
        assert context.active_capability == "learning_path"
        assert context.metadata["learning_path_id"] == path_id
        assert context.metadata["learning_mode"] == "outline"

        # The next question in the same conversation, and a retry, stay with the tutor.
        again = await runtime.start_turn("Shorter, please", session_id=session["id"])
        await _finish(runtime, again["id"])
        assert again["capability"] == "learning_path"
        retry = await runtime.regenerate(session["id"])
        await _finish(runtime, retry["id"])
        assert retry["capability"] == "learning_path"

        # Path conversations are listed with the path, not among ordinary ones.
        assert await store.list_sessions() == []
        assert [s["id"] for s in await store.list_sessions(path_id=path_id)] == [session["id"]]
        chat = await runtime.start_turn("Hello")
        await _finish(runtime, chat["id"])
        assert chat["capability"] == "chat"
        assert [s["id"] for s in await store.list_sessions()] == [chat["session_id"]]

    scripted(scenario)


def test_one_turn_at_a_time_across_a_paths_conversations(scripted):
    async def scenario(runtime, store, path_id):
        scripted.gate["wait"] = asyncio.Event()
        first = await runtime.start_turn("One", path_id=path_id)
        with pytest.raises(PathBusy) as busy:
            await runtime.start_turn("Two", path_id=path_id)
        assert busy.value.turn_id == first["id"]
        assert busy.value.session_id == first["session_id"]
        # The conversation the refused question opened is not left behind.
        assert [s["id"] for s in await store.list_sessions(path_id=path_id)] == [first["session_id"]]
        scripted.gate["wait"].set()
        await _finish(runtime, first["id"])
        second = await runtime.start_turn("Two", path_id=path_id)
        await _finish(runtime, second["id"])
        assert second["session_id"] != first["session_id"]

    scripted(scenario)


def test_a_path_of_another_account_is_not_found(scripted):
    async def scenario(runtime, store, path_id):
        with pytest.raises(TurnRejected) as refused:
            await runtime.start_turn("Hi", path_id="00000000-0000-0000-0000-000000000000")
        assert refused.value.code == "path_not_found"

    owner = new_owner()
    other_path: dict = {}

    async def make():
        try:
            record = await LearningPathStore(owner.id).create("Theirs", PathState())
            other_path["id"] = record.id
        finally:
            await dispose_engine()

    asyncio.run(make())

    async def foreign(runtime, store, _path_id):
        with pytest.raises(TurnRejected) as refused:
            await runtime.start_turn("Hi", path_id=other_path["id"])
        assert refused.value.code == "path_not_found"

    scripted(scenario)
    scripted(foreign, account=new_learner(owner.group_id))


def test_a_path_question_cannot_name_a_conversation_as_well():
    base = {"protocol_version": "1.0", "type": "start_turn", "content": "Hi"}
    assert parse_command({**base, "path_id": "p1"}).path_id == "p1"
    with pytest.raises(ValidationError):
        parse_command({**base, "path_id": "p1", "session_id": "s1"})


async def _study_with_a_question(runtime, store, path_id):
    """A study conversation with a choice question open on its card."""
    from masterly.learning.assessing import register_question
    from masterly.learning.edits import build_outline
    from masterly.learning.models import KnowledgeType, PendingOption, PendingQuestion
    from tests.learning.helpers import kp, module

    paths = LearningPathStore(store.account_id)
    await paths.mutate(
        path_id,
        lambda state: build_outline(state, path_id, [module(kp("mem", type=KnowledgeType.MEMORY))]),
    )
    first = await runtime.start_turn("Start", path_id=path_id)
    await _finish(runtime, first["id"])
    session_id = first["session_id"]
    await store.update_session_preferences(session_id, {"learning_mode": "study"})
    question = PendingQuestion(
        question_id="q1",
        knowledge_point_id="mem",
        prompt="Thủ đô?",
        question_type="choice",
        expected_answer="A",
        explanation="Hà Nội.",
        options=[PendingOption(label="A", body="Hà Nội"), PendingOption(label="B", body="Huế")],
    )
    await paths.mutate(
        path_id, lambda state: register_question(state, question, session_id=session_id)
    )
    return paths, session_id


def test_a_card_answer_is_graded_before_the_tutor_starts(scripted):
    async def scenario(runtime, store, path_id):
        paths, session_id = await _study_with_a_question(runtime, store, path_id)
        turn = await runtime.start_turn(
            "A", session_id=session_id, card_answer={"question_id": "q1", "text": "A"}
        )
        events = await _finish(runtime, turn["id"])
        context = scripted.seen[-1]
        grade = context.metadata["question_card_grade"]
        assert grade["is_correct"] and grade["result"]["correct_body"] == "Hà Nội"
        results = [e for e in events if e["type"] == "tool_result"]
        assert results[0]["metadata"]["tool_metadata"]["mastery_grade"]["question_id"] == "q1"
        assert [e["type"] for e in events].index("tool_call") < [e["type"] for e in events].index(
            "content"
        )
        [row] = await paths.assessments(path_id)
        assert row.session_id == session_id and row.turn_id == turn["id"]
        question = (await store.get_messages(session_id))[-2]
        assert question["metadata"]["mastery_answer"] == {"question_id": "q1", "text": "A"}

    scripted(scenario)


def test_a_declined_card_is_dropped_before_the_tutor_starts(scripted):
    async def scenario(runtime, store, path_id):
        paths, session_id = await _study_with_a_question(runtime, store, path_id)
        stale = await runtime.start_turn(
            "Skip", session_id=session_id, card_skip={"question_id": "other"}
        )
        await _finish(runtime, stale["id"])
        assert (await paths.get(path_id)).state.active_question is not None
        turn = await runtime.start_turn(
            "Skip", session_id=session_id, card_skip={"question_id": "q1"}
        )
        await _finish(runtime, turn["id"])
        assert scripted.seen[-1].metadata["question_card_skip"]["skipped"]
        assert (await paths.get(path_id)).state.active_question is None
        assert await paths.assessments(path_id) == []

    scripted(scenario)


def test_a_turn_that_ends_on_a_card_alone_is_completed(scripted, monkeypatch):
    async def card_only(context):
        scripted.seen.append(context)
        context.metadata["learning_path_turn"] = {"card_ever_posted": True}
        yield StreamEvent(type=StreamEventType.DONE, metadata={"status": "completed"})

    async def scenario(runtime, store, path_id):
        monkeypatch.setattr(orchestrator, "run_turn", card_only)
        turn = await runtime.start_turn("Quiz me", path_id=path_id)
        await _finish(runtime, turn["id"])
        assert (await store.get_turn(turn["id"]))["status"] == "completed"
        answer = (await store.get_messages(turn["session_id"]))[-1]
        assert answer["role"] == "assistant" and answer["content"] == ""

    scripted(scenario)


def test_a_card_answer_names_its_question():
    base = {"protocol_version": "1.0", "type": "start_turn", "content": "A", "session_id": "s1"}
    command = parse_command({**base, "mastery_answer": {"question_id": "q1", "text": "A"}})
    assert command.mastery_answer.question_id == "q1"
    for bad in ({"question_id": "", "text": "A"}, {"question_id": "q1"}, {"text": "A"}):
        with pytest.raises(ValidationError):
            parse_command({**base, "mastery_answer": bad})
    assert parse_command({**base, "mastery_skip": {"question_id": "q1"}}).mastery_skip


def test_a_new_conversation_opens_in_the_mode_asked_for_when_it_can(scripted):
    async def scenario(runtime, store, path_id):
        from masterly.learning.edits import build_outline
        from masterly.learning.models import KnowledgeType
        from tests.learning.helpers import kp, module

        empty = await runtime.start_turn("Học", path_id=path_id, learning_mode="study")
        await _finish(runtime, empty["id"])
        session = await store.get_session(empty["session_id"])
        assert session["preferences"]["learning_mode"] == "outline"

        paths = LearningPathStore(store.account_id)
        await paths.mutate(
            path_id,
            lambda state: build_outline(
                state, path_id, [module(kp("mem", type=KnowledgeType.MEMORY))]
            ),
        )
        study = await runtime.start_turn("Học", path_id=path_id, learning_mode="study")
        await _finish(runtime, study["id"])
        opened = await store.get_session(study["session_id"])
        assert opened["preferences"]["learning_mode"] == "study"
        assert scripted.seen[-1].metadata["learning_mode"] == "study"
        # Reviewing is done while studying.
        review = await runtime.start_turn("Ôn", path_id=path_id, learning_mode="review")
        await _finish(runtime, review["id"])
        opened = await store.get_session(review["session_id"])
        assert opened["preferences"]["learning_mode"] == "study"

    scripted(scenario)


def test_a_mode_the_tutor_switched_to_is_announced(scripted, monkeypatch):
    async def switching(context):
        scripted.seen.append(context)
        context.metadata["learning_mode"] = "study"
        context.metadata["learning_mode_changed"] = True
        yield StreamEvent(
            type=StreamEventType.CONTENT,
            content="Mình chuyển sang Học.",
            metadata={"call_id": "r1", "call_kind": "agent_loop_round"},
        )
        yield StreamEvent(type=StreamEventType.DONE, metadata={"status": "completed"})

    async def scenario(runtime, store, path_id):
        monkeypatch.setattr(orchestrator, "run_turn", switching)
        turn = await runtime.start_turn("Bắt đầu học", path_id=path_id)
        events = await _finish(runtime, turn["id"])
        meta = [e for e in events if e["type"] == "session_meta"]
        assert meta[0]["metadata"] == {"learning_mode": "study"}

    scripted(scenario)
