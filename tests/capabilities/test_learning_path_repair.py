"""Judging explanations, repairing questions and deferring points through the tutor's tools."""

from __future__ import annotations

import asyncio
import json

import pytest

from masterly.capabilities.learning_path.tools import (
    MasteryAssessTool,
    MasteryDeferObjectiveTool,
    MasteryGradeTool,
    MasteryQuizTool,
    MasteryRepairQuestionTool,
)
from masterly.db.engine import dispose_engine
from masterly.learning.edits import build_outline
from masterly.learning.models import KnowledgeType, PathState
from masterly.multi_user.context import current_user_for, set_current_user
from masterly.services.learning_paths import LearningPathStore
from tests.conftest import new_owner
from tests.learning.helpers import kp, module


@pytest.fixture
def tutor(needs_db):
    owner = new_owner()

    def run(scenario):
        async def main():
            set_current_user(current_user_for(owner))
            store = LearningPathStore(owner.id)
            record = await store.create("Giải tích", PathState())
            outline = [
                module(
                    kp("mem", type=KnowledgeType.MEMORY),
                    kp("con", type=KnowledgeType.CONCEPT),
                )
            ]
            await store.mutate(record.id, lambda state: build_outline(state, record.id, outline))
            try:
                return await scenario(store, record.id)
            finally:
                await dispose_engine()

        return asyncio.run(main())

    return run


async def _call(tool, path_id, mode="study", turn="t1", **kwargs):
    return await tool.execute(
        **kwargs, _path_id=path_id, _learning_mode=mode, _session_id="", _turn_id=turn
    )


def test_an_explanation_opens_a_concept_gate(tutor):
    async def scenario(store, path_id):
        refused = await _call(
            MasteryAssessTool(), path_id, mode="outline", knowledge_point_id="con"
        )
        assert not refused.success and "mastery_mode" in refused.content
        wrong_type = await _call(
            MasteryAssessTool(), path_id, knowledge_point_id="mem", passed=True
        )
        assert "mastery_quiz + mastery_grade" in wrong_type.content

        failed = json.loads(
            (
                await _call(
                    MasteryAssessTool(),
                    path_id,
                    knowledge_point_id="con",
                    passed=False,
                    feedback="Nhầm giới hạn với giá trị hàm",
                )
            ).content
        )
        assert failed["mastered"] is False and failed["next"]["knowledge_point_id"] == "mem"
        passed = json.loads(
            (
                await _call(
                    MasteryAssessTool(), path_id, turn="t2", knowledge_point_id="con", passed=True
                )
            ).content
        )
        assert passed["mastered"] is True and passed["mastery"] == 1.0
        rows = await store.assessments(path_id)
        assert [(r.kind, r.result) for r in rows] == [
            ("qualitative", "partial"),
            ("qualitative", "correct"),
        ]
        assert rows[0].user_answer == "Nhầm giới hạn với giá trị hàm"

    tutor(scenario)


def test_a_wrong_key_is_corrected_and_a_bad_question_voided(tutor):
    async def scenario(store, path_id):
        await _call(
            MasteryQuizTool(),
            path_id,
            knowledge_point_id="mem",
            question="Đạo hàm của x²?",
            expected_answer="x",
        )
        graded = json.loads((await _call(MasteryGradeTool(), path_id, answer="2x")).content)
        assert graded["is_correct"] is False

        refused = await _call(MasteryRepairQuestionTool(), path_id, action="correct", reason="Sai")
        assert not refused.success and "expected_answer" in refused.content
        corrected = json.loads(
            (
                await _call(
                    MasteryRepairQuestionTool(),
                    path_id,
                    action="correct",
                    expected_answer="2x",
                    reason="Đáp án sai",
                )
            ).content
        )
        assert corrected["is_correct"] is True and corrected["mastery"] == 0.5
        voided = json.loads(
            (
                await _call(
                    MasteryRepairQuestionTool(),
                    path_id,
                    action="void",
                    reason="Đề mơ hồ",
                    question_id=graded["question_id"],
                )
            ).content
        )
        assert voided["action"] == "void" and voided["mastery"] == 0.0
        [row] = await store.assessments(path_id)
        assert row.voided and row.void_reason == "Đề mơ hồ"

    tutor(scenario)


def test_a_point_is_left_for_later_without_being_mastered(tutor):
    async def scenario(store, path_id):
        deferred = json.loads(
            (await _call(MasteryDeferObjectiveTool(), path_id, reason="để sau")).content
        )
        assert deferred["knowledge_point_id"] == "mem" and deferred["mastered"] is False
        assert deferred["next"]["knowledge_point_id"] == "con"
        point = deferred["map"]["modules"][0]["knowledge_points"][0]
        assert point["deferred"] is True
        unknown = await _call(MasteryDeferObjectiveTool(), path_id, knowledge_point_id="x")
        assert not unknown.success

    tutor(scenario)
