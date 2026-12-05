"""Learning paths on PostgreSQL, scoped to one account."""

from __future__ import annotations

import asyncio

import pytest

from masterly.db.engine import dispose_engine
from masterly.learning.edits import build_outline, rename
from masterly.learning.models import PathState
from masterly.services.learning_paths import LearningPathStore, PathNotFound, StaleRevision
from masterly.services.session.store import ChatStore
from tests.conftest import new_learner, new_owner
from tests.learning.helpers import kp, module


def run(work):
    async def main():
        try:
            return await work()
        finally:
            await dispose_engine()

    return asyncio.run(main())


@pytest.fixture
def owner(needs_db):
    return new_owner()


def test_a_path_is_created_changed_and_listed(owner):
    store = LearningPathStore(owner.id)

    async def work():
        made = await store.create("  Learn calculus ", PathState(name="Calculus", emoji="📐"))
        assert made.goal == "Learn calculus" and made.revision == 1 and made.status == "active"
        assert made.workspace_id == await ChatStore(owner.id).default_workspace_id()

        changed, identity = await store.mutate(
            made.id, lambda state: build_outline(state, made.id, [module(kp("a"))])
        )
        assert changed.revision == 2 and identity.minted == ["a"]
        assert changed.state.modules[0].knowledge_points[0].id == "a"
        assert changed.updated_at >= made.updated_at

        listed = await store.list_paths()
        assert [(p.id, p.state.emoji, p.session_count) for p in listed] == [(made.id, "📐", 0)]
        assert (await store.get(made.id)).state.name == "Calculus"

    run(work)


def test_a_failed_change_saves_nothing_and_a_stale_one_is_refused(owner):
    store = LearningPathStore(owner.id)

    async def work():
        made = await store.create("Goal", PathState())

        def broken(state):
            state.name = "half done"
            raise ValueError("no")

        with pytest.raises(ValueError):
            await store.mutate(made.id, broken)
        again = await store.get(made.id)
        assert again.revision == 1 and again.state.name == ""

        await store.mutate(made.id, lambda state: rename(state, "One"))
        with pytest.raises(StaleRevision) as refused:
            await store.mutate(made.id, lambda state: rename(state, "Two"), expected_revision=1)
        assert refused.value.current == 2

    run(work)


def test_two_changes_at_once_both_land(owner):
    store = LearningPathStore(owner.id)

    async def work():
        made = await store.create("Goal", PathState())

        def note(field):
            def change(state):
                state.mastery_levels[field] = 0.5

            return change

        await asyncio.gather(*(store.mutate(made.id, note(f"kp{n}")) for n in range(5)))
        final = await store.get(made.id)
        assert final.revision == 6 and len(final.state.mastery_levels) == 5

    run(work)


def test_another_account_cannot_reach_the_path(owner):
    mine = LearningPathStore(owner.id)
    other = LearningPathStore(new_learner(owner.group_id).id)

    async def work():
        made = await mine.create("Goal", PathState())
        assert await other.get(made.id) is None
        assert await other.list_paths() == []
        with pytest.raises(PathNotFound):
            await other.mutate(made.id, lambda state: rename(state, "x"))
        with pytest.raises(PathNotFound):
            await other.delete(made.id)
        assert await mine.get("not-an-id") is None

    run(work)


def test_deleting_a_path_deletes_its_conversations(owner):
    from masterly.services.learning_paths import PathAnswering

    paths = LearningPathStore(owner.id)
    chats = ChatStore(owner.id)
    stranger = LearningPathStore(new_owner().id)

    async def work():
        made = await paths.create("Goal", PathState())
        study = await chats.create_session("Study", path_id=made.id)
        other = await chats.create_session("Other")
        await chats.add_message(study["id"], "user", "q", attachments=[{"id": "a1"}, {"id": "a2"}])
        await chats.add_message(study["id"], "user", "again", attachments=[{"id": "a1"}])
        await chats.add_message(other["id"], "user", "q", attachments=[{"id": "a3"}])
        assert (await paths.get(made.id)).session_count == 1
        with pytest.raises(PathNotFound):
            await stranger.delete(made.id)

        turn = await chats.begin_turn(study["id"], "learning_path")
        with pytest.raises(PathAnswering):
            await paths.delete(made.id)
        await chats.transition_turn(turn["id"], "completed")

        assert await paths.delete(made.id) == ["a1", "a2"]
        assert await paths.get(made.id) is None
        assert await chats.get_session(study["id"]) is None
        assert await chats.get_session(other["id"]) is not None
        with pytest.raises(PathNotFound):
            await paths.delete(made.id)

    run(work)


def test_a_change_can_wait_for_the_path_to_be_answered(owner):
    from masterly.services.learning_paths import PathAnswering

    store = LearningPathStore(owner.id)
    chats = ChatStore(owner.id)

    async def work():
        record = await store.create("Learn calculus", PathState())
        session = await chats.create_session(path_id=record.id)
        turn = await chats.begin_turn(session["id"], "learning_path")
        with pytest.raises(PathAnswering) as busy:
            await store.mutate(record.id, lambda state: rename(state, "x"), unless_answering=True)
        assert busy.value.session_id == session["id"]
        # Others may still change it: the tutor's own tools run inside the turn.
        await store.mutate(record.id, lambda state: rename(state, "y"))
        await chats.transition_turn(turn["id"], "completed")
        changed, _ = await store.mutate(
            record.id, lambda state: rename(state, "z"), unless_answering=True
        )
        assert changed.state.name == "z"

    run(work)


def test_graded_answers_are_saved_with_the_state_and_leave_with_their_point(owner):
    from masterly.learning.assessing import (
        grade_question,
        record_qualitative,
        register_question,
        repair_question,
    )
    from masterly.learning.models import KnowledgeType, PendingOption, PendingQuestion

    store = LearningPathStore(owner.id)
    chats = ChatStore(owner.id)
    other = LearningPathStore(new_learner(owner.group_id).id)
    outline = [
        module(
            kp("mem", type=KnowledgeType.MEMORY),
            kp("con", type=KnowledgeType.CONCEPT),
        )
    ]
    question = PendingQuestion(
        question_id="q1",
        knowledge_point_id="mem",
        prompt="Thủ đô cũ?",
        question_type="choice",
        expected_answer="B",
        options=[PendingOption(label="A", body="Hà Nội"), PendingOption(label="B", body="Huế")],
    )

    async def work():
        made = await store.create("Goal", PathState())
        session = await chats.create_session(path_id=made.id)
        await store.mutate(made.id, lambda state: build_outline(state, made.id, outline))
        await store.mutate(
            made.id, lambda state: register_question(state, question, session_id=session["id"])
        )

        def grade(state, ledger):
            return grade_question(state, ledger, answer="chọn B")

        record, outcome = await store.assess(made.id, grade)
        assert outcome.is_correct and record.state.active_question is None
        assert record.state.mastery_levels["mem"] == 0.5
        [row] = await store.assessments(made.id)
        assert (row.knowledge_point_id, row.kind, row.result, row.user_answer) == (
            "mem",
            "quiz",
            "correct",
            "B",
        )
        assert row.session_id == session["id"] and row.options[1].body == "Huế"
        assert row.id == outcome.assessment_id

        # A failed change writes no row.
        def broken(state, ledger):
            record_qualitative(state, ledger, "con", passed=True)
            raise ValueError("no")

        with pytest.raises(ValueError):
            await store.assess(made.id, broken)
        assert len(await store.assessments(made.id)) == 1

        await store.assess(
            made.id, lambda state, ledger: record_qualitative(state, ledger, "con", passed=True)
        )
        record, _ = await store.assess(
            made.id,
            lambda state, ledger: repair_question(state, ledger, "q1", action="void", reason="Bad"),
        )
        rows = await store.assessments(made.id)
        assert [(r.knowledge_point_id, r.voided) for r in rows] == [("mem", True), ("con", False)]
        assert record.state.mastery_levels["mem"] == 0.0

        # Another account sees none of it.
        assert await other.assessments(made.id) == []

        # A point leaving the outline takes its rows.
        await store.mutate(
            made.id,
            lambda state: build_outline(
                state,
                made.id,
                [module(kp("con", type=KnowledgeType.CONCEPT))],
                identity_mode="explicit",
            ),
        )
        assert [r.knowledge_point_id for r in await store.assessments(made.id)] == ["con"]

    run(work)


def test_starting_over_clears_the_answers_and_waits_for_the_path_to_be_answered(owner):
    from masterly.learning.assessing import grade_question, register_question, reset_progress
    from masterly.learning.models import PendingQuestion
    from masterly.services.learning_paths import PathAnswering

    store = LearningPathStore(owner.id)
    chats = ChatStore(owner.id)
    question = PendingQuestion(
        question_id="q1", knowledge_point_id="mem", prompt="?", expected_answer="Huế"
    )

    async def work():
        made = await store.create("Goal", PathState())
        await store.mutate(made.id, lambda state: build_outline(state, made.id, [module(kp("mem"))]))
        await store.mutate(made.id, lambda state: register_question(state, question))
        await store.assess(made.id, lambda state, ledger: grade_question(state, ledger, answer="Huế"))
        assert len(await store.assessments(made.id)) == 1

        session = await chats.create_session(path_id=made.id)
        turn = await chats.begin_turn(session["id"], "learning_path")
        with pytest.raises(PathAnswering):
            await store.assess(made.id, reset_progress, unless_answering=True)
        await chats.transition_turn(turn["id"], "completed")

        record, _ = await store.assess(made.id, reset_progress, unless_answering=True)
        assert record.state.mastery_levels == {} and record.state.review_queue == []
        assert len(record.state.modules) == 1
        assert await store.assessments(made.id) == []

    run(work)

