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
        assert await other.delete(made.id) is False
        assert await mine.get("not-an-id") is None

    run(work)


def test_deleting_a_path_keeps_its_conversations(owner):
    paths = LearningPathStore(owner.id)
    chats = ChatStore(owner.id)

    async def work():
        made = await paths.create("Goal", PathState())
        session = await chats.create_session("Study")
        from sqlalchemy import update

        from masterly.db import get_session_factory
        from masterly.db.models import Session

        async with get_session_factory()() as db, db.begin():
            await db.execute(
                update(Session).where(Session.id == session["id"]).values(path_id=made.id)
            )
        assert (await paths.get(made.id)).session_count == 1
        assert await paths.delete(made.id) is True
        assert await paths.get(made.id) is None
        assert (await chats.get_session(session["id"])) is not None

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
