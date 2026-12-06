"""Turns end to end over the real store, with a scripted model stream."""

from __future__ import annotations

import asyncio

import pytest

from masterly.core.stream import StreamEvent, StreamEventType
from masterly.db.engine import dispose_engine
from masterly.multi_user.context import current_user_for, reset_current_user, set_current_user
from masterly.runtime import orchestrator
from masterly.services.llm import config as llm_config_module
from masterly.services.llm.config import LLMConfig
from masterly.services.session import turn_runtime as runtime_module
from masterly.services.session.store import (
    ActiveTurnConflict,
    ChatStore,
    fail_interrupted_turns,
)
from masterly.services.session.turn_runtime import TurnRejected, TurnRuntime
from tests.conftest import new_learner, new_owner


def _content(text: str) -> StreamEvent:
    return StreamEvent(
        type=StreamEventType.CONTENT,
        content=text,
        metadata={"call_id": "r1", "call_kind": "agent_loop_round"},
    )


def _done(status: str = "completed") -> StreamEvent:
    return StreamEvent(type=StreamEventType.DONE, metadata={"status": status})


@pytest.fixture
def scripted(monkeypatch, needs_db):
    """Run a scenario signed in as a fresh owner, on one loop."""
    seen: list = []

    def run(scenario, script, account=None):
        owner = account or new_owner()

        async def fake_turn(context):
            seen.append(context)
            async for event in script(context):
                yield event

        async def fake_title(question, _answer):
            return f"About {question}"

        monkeypatch.setattr(orchestrator, "run_turn", fake_turn)
        monkeypatch.setattr(runtime_module, "generate_title", fake_title)
        monkeypatch.setattr(
            llm_config_module, "get_llm_config", lambda: LLMConfig(model="m", api_key="k", binding="openai")
        )

        async def main():
            set_current_user(current_user_for(owner))
            runtime = TurnRuntime()
            try:
                return await scenario(runtime, ChatStore(owner.id))
            finally:
                await runtime.close()
                await dispose_engine()

        return asyncio.run(main())

    run.seen = seen
    return run


async def _collect(runtime, turn_id, after_seq=0):
    return [event async for event in runtime.subscribe_turn(turn_id, after_seq)]


async def _hello(_context):
    yield _content("Hello ")
    yield _content("there\x00")
    yield _done()


def test_a_question_is_answered_saved_and_the_conversation_named(scripted):
    async def scenario(runtime, store):
        turn = await runtime.start_turn("Hi?")
        events = await _collect(runtime, turn["id"])
        assert [e["type"] for e in events] == ["session", "content", "content", "done", "session_meta"]
        assert [e["seq"] for e in events] == [1, 2, 3, 4, 5]
        messages = await store.get_messages(turn["session_id"])
        assert [(m["role"], m["content"]) for m in messages] == [
            ("user", "Hi?"),
            ("assistant", "Hello there"),
        ]
        done = events[3]["metadata"]
        assert done["user_message_id"] == messages[0]["id"]
        assert done["assistant_message_id"] == messages[1]["id"]
        session = await store.get_session(turn["session_id"])
        assert session["title"] == "About Hi?" and session["active_turn_id"] == ""
        # A reload afterwards reads the same events back.
        again = await _collect(runtime, turn["id"])
        assert [e["type"] for e in again] == [e["type"] for e in events]
        assert [e["seq"] for e in await _collect(runtime, turn["id"], 3)] == [4, 5]

    scripted(scenario, _hello)


def test_reconnecting_midway_continues_without_gaps_or_repeats(scripted):
    gate = {}

    async def slow(_context):
        yield _content("one ")
        await gate["open"].wait()
        yield _content("two")
        yield _done()

    async def scenario(runtime, store):
        gate["open"] = asyncio.Event()
        turn = await runtime.start_turn("Count")
        first = runtime.subscribe_turn(turn["id"])
        seen = [await anext(first), await anext(first)]
        await first.aclose()  # the page goes away
        assert (await runtime.active_turn(turn["session_id"]))["id"] == turn["id"]
        with pytest.raises(ActiveTurnConflict):
            await runtime.start_turn("Too soon", session_id=turn["session_id"])

        rest = asyncio.create_task(_collect(runtime, turn["id"], seen[-1]["seq"]))
        await asyncio.sleep(0.05)
        gate["open"].set()
        rest = await rest
        assert [e["seq"] for e in seen + rest] == [1, 2, 3, 4, 5]
        assert (await store.get_last_message(turn["session_id"]))["content"] == "one two"

    scripted(scenario, slow)


def test_stopping_keeps_what_was_written_and_frees_the_conversation(scripted):
    async def endless(_context):
        yield _content("partial answer")
        await asyncio.Event().wait()

    async def scenario(runtime, store):
        turn = await runtime.start_turn("Go on forever")
        stream = runtime.subscribe_turn(turn["id"])
        await anext(stream)
        await anext(stream)
        assert await runtime.cancel_turn(turn["id"])
        rest = [e async for e in stream]
        assert [e["type"] for e in rest] == ["done", "session_meta"]
        assert rest[0]["metadata"]["status"] == "cancelled"
        # No answer to name it from: the question names it.
        assert (await store.get_session(turn["session_id"]))["title"] == "Go on forever"
        assert (await store.get_last_message(turn["session_id"]))["content"] == "partial answer"
        assert (await store.get_turn(turn["id"]))["status"] == "cancelled"
        assert await runtime.cancel_turn(turn["id"]) is False
        assert await runtime.active_turn(turn["session_id"]) is None

    scripted(scenario, endless)


def test_a_failure_is_reported_once_and_can_be_retried(scripted):
    attempts = []

    async def flaky(_context):
        attempts.append(1)
        if len(attempts) == 1:
            yield StreamEvent(
                type=StreamEventType.ERROR,
                content="provider down",
                metadata={"turn_terminal": True, "error_code": "provider_error", "retryable": True},
            )
            yield _done("failed")
        else:
            yield _content("ok now")
            yield _done()

    async def scenario(runtime, store):
        turn = await runtime.start_turn("Try")
        events = await _collect(runtime, turn["id"])
        errors = [e for e in events if e["type"] == "error"]
        assert [(e["content"], e["metadata"]["error_code"]) for e in errors] == [
            ("provider down", "provider_error")
        ]
        stored = await store.get_turn(turn["id"])
        assert (stored["status"], stored["retryable"]) == ("failed", True)
        assert [m["role"] for m in await store.get_messages(turn["session_id"])] == ["user"]

        retry = await runtime.regenerate(turn["session_id"])
        await _collect(runtime, retry["id"])
        messages = await store.get_messages(turn["session_id"])
        assert [m["content"] for m in messages] == ["Try", "ok now"]
        # Answering again keeps the earlier answer beside the new one.
        again = await runtime.regenerate(turn["session_id"])
        await _collect(runtime, again["id"])
        messages = await store.get_messages(turn["session_id"])
        assert [m["parent_message_id"] for m in messages[1:]] == [messages[0]["id"]] * 2

    scripted(scenario, flaky)


def test_without_a_model_the_turn_says_so(scripted, monkeypatch):
    from masterly.services.llm.exceptions import LLMConfigError

    async def scenario(runtime, store):
        def missing():
            raise LLMConfigError("No model")

        monkeypatch.setattr(llm_config_module, "get_llm_config", missing)
        turn = await runtime.start_turn("Hi")
        events = await _collect(runtime, turn["id"])
        done = next(e for e in events if e["type"] == "done")
        assert done["metadata"]["error_code"] == "model_not_configured"
        assert "retryable" not in done["metadata"]

    scripted(scenario, _hello)


def test_context_follows_the_branch_being_asked(scripted):
    async def scenario(runtime, store):
        first = await runtime.start_turn("Q1")
        await _collect(runtime, first["id"])
        sid = first["session_id"]
        second = await runtime.start_turn("Q2", session_id=sid)
        await _collect(runtime, second["id"])
        assert [m["content"] for m in scripted.seen[-1].conversation_history] == [
            "Q1",
            "Hello there",
        ]
        # Editing the very first question starts over.
        edit = await runtime.start_turn(
            "Q1 edited", session_id=sid, branch=True, parent_message_id=None
        )
        await _collect(runtime, edit["id"])
        assert scripted.seen[-1].conversation_history == []
        with pytest.raises(TurnRejected):
            await runtime.start_turn("x", session_id=sid, branch=True, parent_message_id=10**9)

    scripted(scenario, _hello)


def test_another_account_cannot_follow_stop_or_continue(scripted):
    owner = new_owner()
    learner = new_learner(owner.group_id)

    async def scenario(runtime, store):
        turn = await runtime.start_turn("Private")
        await _collect(runtime, turn["id"])
        set_current_user(current_user_for(learner))
        with pytest.raises(TurnRejected):
            await _collect(runtime, turn["id"])
        assert await runtime.cancel_turn(turn["id"]) is False
        for attempt in (
            runtime.start_turn("Mine?", session_id=turn["session_id"]),
            runtime.regenerate(turn["session_id"]),
        ):
            with pytest.raises(TurnRejected):
                await attempt

    scripted(scenario, _hello, account=owner)


def test_shutdown_saves_the_partial_answer_and_restart_frees_the_rest(scripted):
    async def endless(_context):
        yield _content("so far")
        await asyncio.Event().wait()

    async def scenario(runtime, store):
        turn = await runtime.start_turn("Long one")
        stream = runtime.subscribe_turn(turn["id"])
        await anext(stream)
        await anext(stream)
        await runtime.close()
        stored = await store.get_turn(turn["id"])
        assert (stored["status"], stored["failure_code"]) == ("failed", "server_shutdown")
        assert (await store.get_last_message(turn["session_id"]))["content"] == "so far"
        with pytest.raises(TurnRejected):
            await runtime.start_turn("Now?")

        # A crash leaves a running row behind; the next start closes it.
        orphan = await store.begin_turn(turn["session_id"], "chat")
        assert await fail_interrupted_turns() >= 1
        events = await _collect(TurnRuntime(), orphan["id"])
        assert events[-1]["metadata"]["synthesized"] is True
        assert events[-1]["metadata"]["status"] == "failed"

    scripted(scenario, endless)


def test_sources_are_saved_with_the_answer_and_known_to_the_next_turn(scripted):
    stranger = new_owner()

    async def finds(context):
        number = context.runtime.citations.add(f"https://{context.user_message}.com", "T")["number"]
        yield _content(f"See [{number}].")
        yield _done()

    async def scenario(runtime, store):
        first = await runtime.start_turn("one")
        await _collect(runtime, first["id"])
        sid = first["session_id"]
        second = await runtime.start_turn("two", session_id=sid)
        await _collect(runtime, second["id"])
        answers = [m for m in await store.get_messages(sid) if m["role"] == "assistant"]
        assert [m["content"] for m in answers] == ["See [1].", "See [2]."]
        assert answers[1]["metadata"]["sources"] == [
            {"number": 2, "url": "https://two.com", "title": "T"}
        ]
        # Answering again starts from the branch, not from the answer it replaces.
        again = await runtime.regenerate(sid)
        await _collect(runtime, again["id"])
        assert (await store.get_last_message(sid))["content"] == "See [2]."
        assert await ChatStore(stranger.id).get_branch_sources(sid, answers[1]["id"]) == []

    scripted(scenario, finds)


async def _asks(context):
    yield _content("First part. ")
    yield StreamEvent(
        type=StreamEventType.TOOL_RESULT,
        metadata={"tool_metadata": {"ask_user": {"questions": [{"id": "q1", "prompt": "Level?"}]}}},
    )
    reply = await context.runtime.wait_for_user_reply()
    yield StreamEvent(
        type=StreamEventType.PROGRESS,
        metadata={"ask_user_resolved": True, "answers": reply["answers"], "reply_preview": reply["text"]},
    )
    yield _content(f"Second part for {reply['answers'][0]['text']}.")
    yield _done()


async def _until_waiting(store, turn_id):
    for _ in range(200):
        if (await store.get_turn(turn_id))["status"] == "waiting_input":
            return
        await asyncio.sleep(0.01)
    raise AssertionError("the turn never waited")


def test_a_paused_turn_takes_one_reply_and_goes_on(scripted):
    stranger = new_owner()

    async def scenario(runtime, store):
        turn = await runtime.start_turn("Teach me")
        await _until_waiting(store, turn["id"])
        assert (await store.get_active_turn(turn["session_id"]))["id"] == turn["id"]
        with pytest.raises(ActiveTurnConflict):
            await runtime.start_turn("Another", session_id=turn["session_id"])

        token = set_current_user(current_user_for(stranger))
        assert not await runtime.submit_reply(turn["id"], text="not mine")
        reset_current_user(token)

        answers = [{"questionId": "q1", "text": "Beginner"}]
        assert await runtime.submit_reply(turn["id"], answers=answers)
        assert not await runtime.submit_reply(turn["id"], answers=answers)
        events = await _collect(runtime, turn["id"])
        assert events[-2]["metadata"]["status"] == "completed"
        resolved = next(e for e in events if e["metadata"].get("ask_user_resolved"))
        assert resolved["metadata"]["assistant_content_offset"] == len("First part.")
        answer = await store.get_last_message(turn["session_id"])
        assert answer["content"] == "First part. Second part for Beginner."
        assert not await runtime.submit_reply(turn["id"], text="too late")

        # Later turns read the exchange where it happened.
        context = await store.get_messages_for_context(turn["session_id"])
        assert any(e["metadata"].get("ask_user_resolved") for e in context[-1]["events"])
        # Opening the conversation again still has the card and its answer.
        saved = (await store.get_messages(turn["session_id"]))[-1]["events"]
        assert any(e["metadata"].get("ask_user_resolved") for e in saved)

    scripted(scenario, _asks)


def test_a_paused_turn_can_be_stopped_or_cut_by_a_restart(scripted):
    async def scenario(runtime, store):
        turn = await runtime.start_turn("Teach me")
        await _until_waiting(store, turn["id"])
        assert await runtime.cancel_turn(turn["id"])
        events = await _collect(runtime, turn["id"])
        assert any(e["metadata"].get("status") == "cancelled" for e in events)
        assert (await store.get_turn(turn["id"]))["status"] == "cancelled"
        assert (await store.get_last_message(turn["session_id"]))["content"].strip() == "First part."

        again = await runtime.start_turn("Once more", session_id=turn["session_id"])
        await _until_waiting(store, again["id"])
        await runtime.close()
        after = await store.get_turn(again["id"])
        assert after["status"] == "failed" and after["failure_code"] == "server_shutdown"

    scripted(scenario, _asks)


def test_attachments_reach_the_question_and_stay_known_afterwards(scripted):
    from masterly.services.attachments import get_attachment_store

    async def scenario(runtime, store):
        files = get_attachment_store()
        note = await files.add_file("note.md", b"The secret is 42")
        image = await files.add_file("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 16)
        first = await runtime.start_turn("Read it", attachments=[note.id, image.id])
        await _collect(runtime, first["id"])
        sid = first["session_id"]
        context = scripted.seen[-1]
        assert context.user_message.startswith("Read it\n\n") and "The secret is 42" in context.user_message
        assert "at-1: note.md" in context.source_manifest
        assert [a.filename for a in context.attachments] == ["a.png"]

        second = await runtime.start_turn("And now?", session_id=sid)
        await _collect(runtime, second["id"])
        context = scripted.seen[-1]
        assert context.user_message == "And now?" and "at-1: note.md" in context.source_manifest
        assert (await context.runtime.attachments.read("at-1"))[1].startswith("The secret is 42")
        # Nothing of the first turn was kept for the model, so the image goes again.
        assert [a.filename for a in context.attachments] == ["a.png"]

        # A question asked from the start does not see a branch it is not on.
        third = await runtime.start_turn("Fresh", session_id=sid, branch=True, parent_message_id=None)
        await _collect(runtime, third["id"])
        assert scripted.seen[-1].runtime.attachments is None
        with pytest.raises(TurnRejected):
            await runtime.start_turn("x", session_id=sid, attachments=["0" * 32])

    scripted(scenario, _hello)


def _catalog(*models):
    return {
        "connections": [],
        "services": {
            "llm": {
                "active_profile_id": "p",
                "active_model_id": "m1",
                "profiles": [
                    {
                        "id": "p",
                        "name": "Gateway",
                        "binding": "openai",
                        "base_url": "https://api.example.com/v1",
                        "api_key": "sk-hidden",
                        "models": [{"id": m, "name": m.upper(), "model": m} for m in models],
                    }
                ],
            }
        },
    }


class _Catalog:
    def __init__(self, *models):
        self.models = models

    def load(self):
        return _catalog(*self.models)


def test_the_chosen_model_answers_and_is_remembered(scripted, monkeypatch):
    from masterly.services.model_selection import runtime as selection_runtime

    used = []
    catalog = _Catalog("m1", "m2")
    monkeypatch.setattr(runtime_module, "get_model_catalog_service", lambda: catalog)
    monkeypatch.setattr(
        selection_runtime,
        "resolve_llm_config_for_selection",
        lambda selection: LLMConfig(model=selection.model_id, api_key="k", binding="openai"),
    )

    async def notes_model(_context):
        scoped = llm_config_module._SCOPED_LLM_CONFIG.get()
        used.append(scoped.model if scoped else "default")
        yield _content("ok")
        yield _done()

    async def scenario(runtime, store):
        choice = {"profile_id": "p", "model_id": "m2"}

        async def ask(**kwargs):
            turn = await runtime.start_turn("Q", **kwargs)
            events = await _collect(runtime, turn["id"])
            answer = await store.get_last_message(turn["session_id"])
            return turn["session_id"], events, answer["metadata"]["model"]

        sid, events, model = await ask(model=choice)
        assert (used[-1], model) == ("m2", "M2")
        done = next(e for e in events if e["type"] == "done")
        assert done["metadata"]["model"] == "M2"
        assert (await store.get_session(sid))["preferences"]["llm_selection"] == choice

        # Left out, it stays; null goes back to the group's default.
        assert (await ask(session_id=sid))[2] == "M2"
        again = await runtime.regenerate(sid, model=None)
        await _collect(runtime, again["id"])
        assert used[-1] == "default"
        assert (await store.get_last_message(sid))["metadata"]["model"] == "M1"
        assert (await store.get_session(sid))["preferences"]["llm_selection"] is None
        # Another conversation is not affected.
        assert (await ask())[2] == "M1"

        # A model taken away gives way to the default, and says so once.
        await ask(session_id=sid, model=choice)
        catalog.models = ("m1",)
        _, events, model = await ask(session_id=sid)
        assert model == "M1" and events[0]["metadata"]["model_reset"] is True
        _, events, _ = await ask(session_id=sid)
        assert "model_reset" not in events[0]["metadata"]
        assert (await ask(session_id=sid, model={"profile_id": "x", "model_id": "m1"}))[2] == "M1"

    scripted(scenario, notes_model)


def test_the_chosen_knowledge_bases_are_searched_and_remembered(scripted):
    from masterly.services.knowledge.store import KnowledgeStore

    owner = new_owner()
    stranger = new_owner()

    async def answer(context):
        yield _content("ok")
        yield _done()

    async def scenario(runtime, store):
        mine = KnowledgeStore(str(owner.group_id), owner.id)
        other = await mine.create_base("Giải tích")
        theirs = await KnowledgeStore(str(stranger.group_id), stranger.id).create_base("Lạ")

        async def ask(**kwargs):
            turn = await runtime.start_turn("Q", **kwargs)
            await _collect(runtime, turn["id"])
            return turn["session_id"], scripted.seen[-1]

        # Never chosen: no base is searched.
        sid, context = await ask()
        assert context.runtime.knowledge is None and context.knowledge_manifest == ""
        assert "knowledge_bases" not in (await store.get_session(sid))["preferences"]

        # Chosen: kept for the next questions; another account's base is dropped.
        sid, context = await ask(knowledge_bases=[other.id, theirs.id])
        assert [b.name for b in context.runtime.knowledge.bases] == ["Giải tích"]
        assert '"Giải tích": no documents yet' in context.knowledge_manifest
        assert (await store.get_session(sid))["preferences"]["knowledge_bases"] == [other.id]
        _, context = await ask(session_id=sid)
        assert [b.name for b in context.runtime.knowledge.bases] == ["Giải tích"]

        # None chosen: no knowledge tools, no inventory.
        regenerated = await runtime.regenerate(sid, knowledge_bases=[])
        await _collect(runtime, regenerated["id"])
        context = scripted.seen[-1]
        assert context.runtime.knowledge is None and context.knowledge_manifest == ""

        # A deleted base drops out.
        sid, _ = await ask(knowledge_bases=[other.id])
        await mine.delete_base(other.id)
        _, context = await ask(session_id=sid)
        assert context.runtime.knowledge is None

    scripted(scenario, answer, account=owner)


@pytest.mark.asyncio
async def test_stop_turns_stops_only_the_named_turns_and_waits_for_them():
    """Removing an account stops its answers and waits until they are saved."""
    from types import SimpleNamespace

    from masterly.services.session.turn_runtime import TurnRuntime

    runtime = TurnRuntime()
    saved: list[str] = []

    def running(turn_id: str):
        execution = SimpleNamespace(cancel_requested=False, answering=None, task=None)

        async def answer():
            await asyncio.sleep(60)

        async def see_through():
            try:
                await execution.answering
            except asyncio.CancelledError:
                pass
            saved.append(turn_id)

        execution.answering = asyncio.create_task(answer())
        execution.task = asyncio.create_task(see_through())
        execution.stop = lambda: execution.answering.cancel()
        runtime._executions[turn_id] = execution
        return execution

    mine, other = running("mine"), running("other")
    await asyncio.sleep(0)
    await runtime.stop_turns(["mine", "not-here"], timeout=2)
    assert saved == ["mine"] and mine.task.done()
    assert not other.answering.cancelled()
    other.answering.cancel()
    await other.task


def test_the_open_note_and_its_selection_reach_the_answer(scripted):
    from masterly.services.notes.store import NoteStore

    owner = new_owner()
    stranger = new_owner()

    async def answer(context):
        yield _content("ok")
        yield _done()

    async def scenario(runtime, store):
        note = await NoteStore(owner.id).create(content="# Giới hạn\n\nDòng hai.\nDòng ba.\n")
        theirs = await NoteStore(stranger.id).create(content="bí mật")

        async def ask(question="Q", **kwargs):
            turn = await runtime.start_turn(question, **kwargs)
            await _collect(runtime, turn["id"])
            return turn["session_id"], scripted.seen[-1]

        # No note: no note tool, no note in the prompt.
        sid, context = await ask()
        assert context.runtime.note is None and context.note_manifest == ""

        selected = {"text": "Dòng hai.\nDòng ba.", "first_line": 3, "last_line": 4}
        sid, context = await ask(note={"id": note.id, "selection": selected})
        assert context.runtime.note.id == note.id
        assert "Dòng hai." in context.note_manifest and "lines 3–4" in context.note_manifest
        question = (await store.get_messages(sid))[0]
        assert question["metadata"]["note_selection"] == {
            "note_id": note.id,
            "name": "Giới hạn",
            "lines": 2,
        }

        # Open without a selection; asked again with it; another account's note is not read.
        _, context = await ask(session_id=sid, note={"id": note.id})
        assert context.runtime.note is not None and "selected" not in context.note_manifest
        regenerated = await runtime.regenerate(sid, note={"id": note.id})
        await _collect(runtime, regenerated["id"])
        assert scripted.seen[-1].runtime.note.id == note.id
        _, context = await ask(note={"id": theirs.id})
        assert context.runtime.note is None and "bí mật" not in context.note_manifest

    scripted(scenario, answer, account=owner)
