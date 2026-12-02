"""Posing, grading and skipping questions through the tutor's tools."""

from __future__ import annotations

import asyncio
import json
import random

import pytest

from masterly.capabilities.learning_path.tools import (
    MasteryGradeTool,
    MasteryQuizTool,
    MasterySkipQuestionTool,
    MasteryStatusTool,
    _normalize_quiz_contract,
    _shuffle_choice_options,
)
from masterly.db.engine import dispose_engine
from masterly.learning.edits import build_outline
from masterly.learning.models import KnowledgeType, PathState
from masterly.multi_user.context import current_user_for, set_current_user
from masterly.services.learning_paths import LearningPathStore
from tests.conftest import new_owner
from tests.learning.helpers import kp, module

CHOICE = {
    "knowledge_point_id": "mem",
    "question": "Thủ đô của Việt Nam?",
    "options": [{"label": "A", "body": "Hà Nội"}, {"label": "B", "body": "Huế"}],
    "expected_answer": "A",
    "explanation": "Hà Nội là thủ đô từ 1976.",
    "difficulty": "easy",
}


@pytest.fixture
def tutor(needs_db):
    owner = new_owner()

    def run(scenario):
        async def main():
            set_current_user(current_user_for(owner))
            store = LearningPathStore(owner.id)
            record = await store.create("Địa lý", PathState())
            outline = [
                module(kp("mem", type=KnowledgeType.MEMORY), kp("con", type=KnowledgeType.CONCEPT))
            ]
            await store.mutate(record.id, lambda state: build_outline(state, record.id, outline))
            try:
                return await scenario(store, record.id)
            finally:
                await dispose_engine()

        return asyncio.run(main())

    return run


async def _call(tool, path_id, mode="study", **kwargs):
    return await tool.execute(
        **kwargs, _path_id=path_id, _learning_mode=mode, _session_id="", _turn_id="t1"
    )


def _correct_label(card) -> str:
    return next(option["label"] for option in card["options"] if option["body"] == "Hà Nội")


def test_a_posed_question_ends_the_turn_on_a_card_without_its_answer(tutor):
    ended: list[bool] = []

    async def scenario(store, path_id):
        refused = await _call(MasteryQuizTool(), path_id, mode="outline", **CHOICE)
        assert not refused.success and "'study'" in refused.content

        result = await _call(
            MasteryQuizTool(), path_id, _end_turn_on_card=lambda: ended.append(True), **CHOICE
        )
        assert result.success and ended == [True]
        card = result.metadata["mastery_question"]
        assert card["prompt"] == "Thủ đô của Việt Nam?" and card["attempt"] == 1
        assert card["objective"]["id"] == "mem" and card["difficulty"] == "easy"
        assert {o["body"] for o in card["options"]} == {"Hà Nội", "Huế"}
        assert "expected_answer" not in json.dumps(card) and "1976" not in json.dumps(card)

        again = await _call(MasteryQuizTool(), path_id, **{**CHOICE, "question": "Khác?"})
        assert "No new question was posed" in again.content
        assert again.metadata["mastery_question"]["question_id"] == card["question_id"]

        status = json.loads((await _call(MasteryStatusTool(), path_id)).content)
        pending = status["pending_interaction"]
        assert pending["status"] == "awaiting_input" and "instruction" in pending
        assert status["next"]["action"] == "answer_pending"

    tutor(scenario)


def test_grading_releases_the_answer_key_and_replays(tutor):
    async def scenario(store, path_id):
        card = (await _call(MasteryQuizTool(), path_id, **CHOICE)).metadata["mastery_question"]
        unreadable = await _call(MasteryGradeTool(), path_id, answer="tại sao Huế sai?")
        assert not unreadable.success and "NOT graded" in unreadable.content
        assert (await store.assessments(path_id)) == []

        right = _correct_label(card)
        result = await _call(
            MasteryGradeTool(), path_id, answer=f"chọn {right}", question_id=card["question_id"]
        )
        graded = json.loads(result.content)
        assert graded["is_correct"] and not graded["replayed"] and not graded["mastered"]
        assert graded["mastery"] == 0.5 and graded["gate"] == "quantitative"
        assert graded["result"] == {
            "question_id": card["question_id"],
            "is_correct": True,
            "learner_answer": right,
            "correct_label": right,
            "correct_body": "Hà Nội",
            "explanation": "Hà Nội là thủ đô từ 1976.",
        }

        replay = json.loads(
            (
                await _call(
                    MasteryGradeTool(), path_id, answer="x", question_id=card["question_id"]
                )
            ).content
        )
        assert replay["replayed"] and len(await store.assessments(path_id)) == 1
        nothing = await _call(MasteryGradeTool(), path_id, answer="x")
        assert not nothing.success and "do not grade it again" in nothing.content

    tutor(scenario)


def test_a_question_on_a_concept_says_it_cannot_open_the_gate(tutor):
    async def scenario(store, path_id):
        result = await _call(
            MasteryQuizTool(),
            path_id,
            knowledge_point_id="con",
            question="Giới hạn là gì?",
            expected_answer="xấp xỉ",
        )
        assert "gated qualitatively" in result.content
        unknown = await _call(
            MasteryQuizTool(), path_id, **{**CHOICE, "knowledge_point_id": "missing"}
        )
        assert not unknown.success

    tutor(scenario)


def test_skipping_drops_the_open_question_without_credit(tutor):
    async def scenario(store, path_id):
        await _call(MasteryQuizTool(), path_id, **CHOICE)
        skipped = json.loads((await _call(MasterySkipQuestionTool(), path_id)).content)
        assert skipped["skipped"] and skipped["status"] == "skipped"
        again = json.loads((await _call(MasterySkipQuestionTool(), path_id)).content)
        assert again["status"] == "no_pending_question"
        record = await store.get(path_id)
        assert record.state.active_question is None and record.state.mastery_levels == {}

    tutor(scenario)


def test_the_quiz_contract_reads_shapes_and_refuses_what_cannot_be_answered():
    assert _normalize_quiz_contract(None, None, "x") == ("short", [], "x")
    assert _normalize_quiz_contract(None, ["A: red", "B: blue"], "blue") == (
        "choice",
        [{"label": "A", "body": "red"}, {"label": "B", "body": "blue"}],
        "B",
    )
    read = _normalize_quiz_contract(
        "choice", [{"label": "A", "description": "red"}, {"label": "B", "description": "blue"}], "a"
    )
    assert read[2] == "A"
    for bad in (
        ("short", ["A: red", "B: blue"], "A"),
        ("choice", [{"label": "A", "body": "red"}, {"label": "B", "body": "Red"}], "A"),
        ("choice", ["A", "B"], "A"),
        ("choice", ["A: red", "B: blue"], "green"),
        ("essay", None, "x"),
    ):
        with pytest.raises(ValueError):
            _normalize_quiz_contract(*bad)


def test_shuffling_keeps_the_answer_with_its_text():
    options = [
        {"label": "A", "body": "red"},
        {"label": "B", "body": "blue"},
        {"label": "C", "body": "green"},
    ]
    for seed in range(10):
        shuffled, expected = _shuffle_choice_options(options, "B", random.Random(seed))
        assert [o["label"] for o in shuffled] == ["A", "B", "C"]
        assert next(o["body"] for o in shuffled if o["label"] == expected) == "blue"
    moved = {_shuffle_choice_options(options, "A", random.Random(seed))[1] for seed in range(30)}
    assert len(moved) > 1
