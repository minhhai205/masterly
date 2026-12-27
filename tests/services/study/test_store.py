"""A path being studied, as it is kept."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from masterly.learning.memory import first_memory
from masterly.services.session.store import ChatStore
from masterly.services.study.materials import passages
from masterly.services.study.reviews import progress
from masterly.services.study.store import StudyQuestion, StudyStore
from tests.conftest import new_owner
from tests.services.learning_paths.helpers import run
from tests.services.study.stored import a_studied_path

NOW = datetime(2026, 12, 27, 2, tzinfo=UTC)


@pytest.fixture
def owner(needs_db):
    return new_owner()


async def answered_path(owner):
    """The first concept passed and due, with one answered question."""
    path_id = await a_studied_path(owner, ("danh sách", "ngăn xếp"))
    store = StudyStore(owner.id)
    path = await store.load(path_id)
    concept = path.concepts[0]
    question = StudyQuestion(
        concept.id, "practice", "open", "Hỏi gì?", [1], "Đáp", "Vì thế",
        status="done", response="Trả lời", result="correct", answered_at=NOW,
        detail={"ideas": [{"idea": 1, "text": "danh sách", "verdict": "yes"}]},
    )  # fmt: skip
    concept.status, concept.mastery = "passed", 0.97
    concept.remember(first_memory(NOW - timedelta(days=30), struggled=False))
    path.parts[0].status = "learning"
    assert await store.save(path_id, questions=[question], concepts=[concept], parts=path.parts)
    return store, path_id, concept.id


def test_answers_and_schedules_are_kept(owner):
    async def work():
        store, path_id, concept_id = await answered_path(owner)
        path = await store.load(path_id)
        first, second = path.concepts
        assert first.id == concept_id and first.questions[0].right == [1]
        assert first.memory.due < NOW and path.parts[0].status == "learning"
        assert [reason for _, reason in second.requires] == ["cài bằng danh sách"]
        shown = progress(path, NOW)
        assert shown["due"] == 1 and shown["concepts"][concept_id]["questions"] == 1
        assert 0 < shown["concepts"][concept_id]["recall"] < 0.9
        assert (await store.overview(NOW))[path_id] == {"total": 2, "passed": 1, "known": 0, "due": 1}
        assert await store.set_reminders(path_id, False)
        assert (await store.overview(NOW))[path_id]["due"] == 0

    run(work)


def test_starting_over_forgets_the_answers_but_not_the_outline(owner):
    async def work():
        store, path_id, _ = await answered_path(owner)
        chats = ChatStore(owner.id)
        session = await chats.create_session(path_id=path_id)
        await chats.update_session_preferences(session["id"], {"study": {"mode": "review"}})
        turn = await chats.begin_turn(session["id"], "study")
        assert not await store.start_over(path_id)
        await chats.update_turn_status(turn["id"], "completed")
        assert await store.start_over(path_id)
        path = await store.load(path_id)
        assert [concept.status for concept in path.concepts] == ["new", "new"]
        assert all(not c.questions and c.memory is None for c in path.concepts)
        assert "study" not in (await chats.get_session(session["id"]))["preferences"]

    run(work)


def test_the_sources_of_a_concept_are_the_sections_that_teach_it(owner):
    async def work():
        store, path_id, concept_id = await answered_path(owner)
        [passage] = await passages(concept_id)
        assert (passage.document, passage.section, passage.text) == ("ctdl.txt", "Chương 1", "noi dung")

    run(work)


def test_another_account_reads_and_changes_nothing(owner):
    other = new_owner()

    async def work():
        store, path_id, concept_id = await answered_path(owner)
        theirs = StudyStore(other.id)
        assert await theirs.load(path_id) is None
        assert not await theirs.save(path_id, concepts=(await store.load(path_id)).concepts)
        assert not await theirs.start_over(path_id)
        assert not await theirs.set_reminders(path_id, False)
        assert await theirs.overview() == {}

    run(work)
