"""Conversations of a learning path: opened on the path, studying it, one turn at a time."""

from __future__ import annotations

import asyncio

import pytest
from pydantic import ValidationError

from masterly.agents.study import capability as study_module
from masterly.core.stream import StreamEvent, StreamEventType
from masterly.db.engine import dispose_engine
from masterly.multi_user.context import current_user_for, set_current_user
from masterly.runtime import orchestrator
from masterly.services.llm import config as llm_config_module
from masterly.services.llm.config import LLMConfig
from masterly.services.session import turn_runtime as runtime_module
from masterly.services.session.store import ChatStore, PathBusy
from masterly.services.session.turn_protocol import parse_command
from masterly.services.session.turn_runtime import TurnRejected, TurnRuntime
from masterly.services.study import flow, grading, questions
from masterly.services.study.store import StudyStore
from tests.conftest import new_learner, new_owner
from tests.services.learning_paths.helpers import FakeModel
from tests.services.study.stored import a_studied_path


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
                path_id = await a_studied_path(owner)
                return await scenario(runtime, ChatStore(owner.id), path_id)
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
        turn = await runtime.start_turn("Đỉnh là gì?", path_id=path_id)
        await _finish(runtime, turn["id"])
        session = await store.get_session(turn["session_id"])
        assert session["path_id"] == path_id
        assert turn["capability"] == "study"
        context = scripted.seen[-1]
        assert context.active_capability == "study"
        assert context.metadata["study_path_id"] == path_id
        assert context.metadata["study_action"] is None

        # The next question in the same conversation, and a retry, stay with the tutor.
        again = await runtime.start_turn("Shorter, please", session_id=session["id"])
        await _finish(runtime, again["id"])
        assert again["capability"] == "study"
        retry = await runtime.regenerate(session["id"])
        await _finish(runtime, retry["id"])
        assert retry["capability"] == "study"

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
            other_path["id"] = await a_studied_path(owner)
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


@pytest.fixture
def studying(scripted, monkeypatch):
    """The real study capability, with a model that asks and grades, and a tutor of one line."""
    real = orchestrator_run_turn
    monkeypatch.setattr(orchestrator, "run_turn", real)
    model = FakeModel().install(monkeypatch, flow, grading, questions)
    model.answers["questions"] = lambda prompt: [
        {
            "type": "open",
            "ideas": [1],
            "prompt": f"Câu số {len(model.asked)} hỏi điều gì đó khác {'ab' * len(model.asked)}?",
            "explanation": "Vì thế.",
            "answer": "Vào sau ra trước",
        }
    ]
    model.answers["ideas"] = [{"idea": 1, "verdict": "yes"}]
    briefs: list[str] = []

    class Tutor:
        def __init__(self, **_kwargs):
            pass

        async def run(self, context, stream):
            briefs.append(context.metadata["study_brief"])
            await stream.emit(
                StreamEvent(
                    type=StreamEventType.CONTENT,
                    content="Đây là lời giảng.",
                    metadata={"call_id": "r1", "call_kind": "agent_loop_round"},
                )
            )

    monkeypatch.setattr(study_module, "StudyPipeline", Tutor)
    scripted.model, scripted.briefs = model, briefs
    return scripted


orchestrator_run_turn = orchestrator.run_turn


def _payloads(events, step):
    return [
        found
        for event in events
        if event["type"] == "tool_result"
        and (found := (event["metadata"].get("tool_metadata") or {}).get(step))
    ]


def test_a_lesson_ends_with_a_question_and_its_answer_is_graded_first(studying):
    async def scenario(runtime, store, path_id):
        first = await runtime.start_turn("Bắt đầu", path_id=path_id, study={"action": "continue"})
        [card] = _payloads(await _finish(runtime, first["id"]), "study_question")
        assert card["concept"]["name"] == "ngăn xếp" and card["type"] == "open"
        assert "Teach the concept" in studying.briefs[0]
        session_id = first["session_id"]
        kept = (await store.get_session(session_id))["preferences"]["study"]
        assert kept["question"] == card["question_id"]

        answer = {"action": "answer", "question_id": card["question_id"], "text": "LIFO"}
        turn = await runtime.start_turn("LIFO", session_id=session_id, study=answer)
        events = await _finish(runtime, turn["id"])
        [grade] = _payloads(events, "study_grade")
        [following] = _payloads(events, "study_question")
        assert grade["result"] == "correct" and grade["answer"] == "Vào sau ra trước"
        assert following["question_id"] != card["question_id"]
        order = [e["type"] for e in events if _payloads([e], "study_grade") or e["type"] == "content"]
        assert order[0] == "tool_result"
        question, reply = (await store.get_messages(session_id))[-2:]
        assert question["metadata"]["study"] == answer
        # Right and not passed yet: nothing to say, the next card is the whole turn.
        assert reply["role"] == "assistant" and reply["content"] == ""

        studied = await StudyStore(store.account_id).load(path_id)
        concept = studied.concept(card["concept"]["id"])
        assert [q.status for q in concept.questions] == ["done", "waiting"]
        mastery = concept.mastery

        # Trying the turn again grades nothing twice and asks nothing new.
        again = await runtime.regenerate(session_id)
        events = await _finish(runtime, again["id"])
        assert _payloads(events, "study_grade")[0]["result"] == "correct"
        assert _payloads(events, "study_question")[0]["question_id"] == following["question_id"]
        studied = await StudyStore(store.account_id).load(path_id)
        assert studied.concept(card["concept"]["id"]).mastery == mastery

    studying(scenario)


def test_an_answer_that_could_not_be_graded_can_be_sent_again(studying):
    async def scenario(runtime, store, path_id):
        from masterly.services.llm.structured import NoAnswer

        first = await runtime.start_turn("Bắt đầu", path_id=path_id, study={"action": "continue"})
        [card] = _payloads(await _finish(runtime, first["id"]), "study_question")
        graded = studying.model.answers["ideas"]
        studying.model.answers["ideas"] = NoAnswer("ideas")
        turn = await runtime.start_turn(
            "LIFO",
            session_id=first["session_id"],
            study={"action": "answer", "question_id": card["question_id"], "text": "LIFO"},
        )
        await _finish(runtime, turn["id"])
        failed = await store.get_turn(turn["id"])
        assert (failed["status"], failed["failure_code"]) == ("failed", "answer_not_graded")
        studying.model.answers["ideas"] = graded
        again = await runtime.regenerate(first["session_id"])
        [grade] = _payloads(await _finish(runtime, again["id"]), "study_grade")
        assert grade["response"] == "LIFO" and grade["result"] == "correct"

    studying(scenario)


def test_what_the_learner_did_is_checked():
    base = {"protocol_version": "1.0", "type": "start_turn", "content": "A", "session_id": "s1"}
    question = "00000000-0000-4000-8000-000000000001"
    command = parse_command(
        {**base, "study": {"action": "answer", "question_id": question, "text": "A"}}
    )
    assert command.study.question_id == question
    for bad in (
        {"action": "answer", "question_id": question},
        {"action": "answer", "text": "A"},
        {"action": "hint"},
        {"action": "pass"},
    ):
        with pytest.raises(ValidationError):
            parse_command({**base, "study": bad})
    assert parse_command({**base, "study": {"action": "review", "scope": "all"}}).study.scope
