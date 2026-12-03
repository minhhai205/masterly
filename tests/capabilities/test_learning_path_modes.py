"""Moving a path's conversation between outline, study and review."""

from __future__ import annotations

import asyncio
import json

from fastapi import HTTPException
import pytest

from masterly.api.routers.learning_paths import SetMode, set_session_mode
from masterly.capabilities.learning_path.mode import admission_error, wrong_mode_message
from masterly.capabilities.learning_path.tools import (
    MasteryAssessTool,
    MasteryModeTool,
    MasteryQuizTool,
)
from masterly.db.engine import dispose_engine
from masterly.learning.edits import build_outline
from masterly.learning.models import KnowledgeType, PathState
from masterly.multi_user.context import current_user_for, set_current_user
from masterly.services.learning_paths import LearningPathStore
from masterly.services.session.store import ChatStore
from tests.conftest import new_owner
from tests.learning.helpers import kp, module


def test_only_study_needs_an_outline():
    assert admission_error("study", has_outline=False)
    assert admission_error("study", has_outline=True) == ""
    assert admission_error("outline", has_outline=False) == ""
    assert admission_error("review", has_outline=True) == ""
    assert admission_error("review", has_outline=False) == ""


def test_a_refused_tool_names_the_mode_to_switch_to():
    message = wrong_mode_message("mastery_quiz", "outline")
    assert "mastery_mode with mode='study'" in message
    assert "'study' or 'review'" in message
    assert "mode='outline'" in wrong_mode_message("mastery_build", "study")


@pytest.fixture
def path_with_session(needs_db):
    owner = new_owner()

    def run(scenario, *, outline=True):
        async def main():
            set_current_user(current_user_for(owner))
            store = LearningPathStore(owner.id)
            record = await store.create("Địa lý", PathState())
            if outline:
                points = [module(kp("mem", type=KnowledgeType.MEMORY))]
                await store.mutate(record.id, lambda state: build_outline(state, record.id, points))
            chats = ChatStore(owner.id)
            session = await chats.create_session(
                path_id=record.id, preferences={"learning_mode": "outline"}
            )
            try:
                return await scenario(record.id, session["id"], chats)
            finally:
                await dispose_engine()

        return asyncio.run(main())

    return run


async def _mode(path_id, session_id, mode, bound, current="outline"):
    return await MasteryModeTool().execute(
        mode=mode,
        reason="để học",
        _path_id=path_id,
        _learning_mode=current,
        _session_id=session_id,
        _turn_id="t1",
        _bind_active_mode=bound.append,
    )


def test_the_tutor_switches_the_turn_and_the_conversation(path_with_session):
    async def scenario(path_id, session_id, chats):
        bound: list[str] = []
        result = await _mode(path_id, session_id, "study", bound)
        payload = json.loads(result.content)
        assert payload["status"] == "switched" and payload["previous_mode"] == "outline"
        assert "This mode is for learning" in payload["instructions"]
        assert bound == ["study"]
        session = await chats.get_session(session_id)
        assert session["preferences"]["learning_mode"] == "study"

        again = json.loads((await _mode(path_id, session_id, "study", bound, "study")).content)
        assert again["status"] == "unchanged"
        result = await _mode(path_id, session_id, "lecture", bound, "study")
        assert not result.success
        review = json.loads((await _mode(path_id, session_id, "review", bound, "study")).content)
        assert review["status"] == "switched"
        assert "This mode is for review" in review["instructions"]
        assert bound == ["study", "study", "review"]
        assert (await chats.get_session(session_id))["preferences"]["learning_mode"] == "review"

    path_with_session(scenario)


def test_there_is_nothing_to_study_without_an_outline(path_with_session):
    async def scenario(path_id, session_id, chats):
        bound: list[str] = []
        result = await _mode(path_id, session_id, "study", bound)
        assert not result.success and "no outline" in result.content and bound == []
        quiz = await MasteryQuizTool().execute(
            _path_id=path_id,
            _learning_mode="outline",
            knowledge_point_id="x",
            question="?",
            expected_answer="x",
        )
        assert "mastery_mode" in quiz.content

    path_with_session(scenario, outline=False)


def test_the_learners_buttons_follow_the_same_rule(path_with_session):
    async def scenario(path_id, session_id, chats):
        assert await set_session_mode(path_id, session_id, SetMode(mode="study")) == {
            "session_id": session_id,
            "mode": "study",
        }
        assert (await chats.get_session(session_id))["preferences"]["learning_mode"] == "study"
        assert (await set_session_mode(path_id, session_id, SetMode(mode="review")))["mode"] == "review"
        other = await chats.create_session()
        with pytest.raises(HTTPException) as missing:
            await set_session_mode(path_id, other["id"], SetMode(mode="outline"))
        assert missing.value.status_code == 404

    path_with_session(scenario)


def test_without_an_outline_the_buttons_cannot_start_studying(path_with_session):
    async def scenario(path_id, session_id, chats):
        with pytest.raises(HTTPException) as refused:
            await set_session_mode(path_id, session_id, SetMode(mode="study"))
        assert refused.value.status_code == 409 and "no outline" in refused.value.detail

    path_with_session(scenario, outline=False)


def test_review_only_examines_mastered_points(needs_db):
    owner = new_owner()

    async def main():
        set_current_user(current_user_for(owner))
        store = LearningPathStore(owner.id)
        record = await store.create("Địa lý", PathState())
        points = [
            module(
                kp("known", type=KnowledgeType.MEMORY),
                kp("fresh", type=KnowledgeType.MEMORY),
                kp("idea", type=KnowledgeType.CONCEPT),
            )
        ]

        def setup(state):
            build_outline(state, record.id, points)
            state.mastery_levels["known"] = 0.95

        await store.mutate(record.id, setup)
        try:

            async def quiz(point, mode):
                return await MasteryQuizTool().execute(
                    _path_id=record.id,
                    _learning_mode=mode,
                    _session_id="s1",
                    _turn_id="t1",
                    knowledge_point_id=point,
                    question="Thủ đô của Pháp?",
                    expected_answer="Paris",
                    question_type="short",
                )

            refused = await quiz("fresh", "review")
            assert not refused.success
            assert "not mastered yet" in refused.content and "mode='study'" in refused.content
            assert (await store.get(record.id)).state.active_question is None

            judged = await MasteryAssessTool().execute(
                _path_id=record.id,
                _learning_mode="review",
                knowledge_point_id="idea",
                passed=True,
            )
            assert not judged.success and "not mastered yet" in judged.content

            assert (await quiz("known", "review")).success
        finally:
            await dispose_engine()

    asyncio.run(main())
