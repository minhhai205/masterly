"""The tutor's tools over a real learning path."""

from __future__ import annotations

import asyncio
import json

import pytest

from masterly.capabilities.learning_path.tools import (
    MasteryBuildTool,
    MasteryProfileTool,
    MasteryReviseTool,
    MasteryStatusTool,
)
from masterly.db.engine import dispose_engine
from masterly.learning.models import PathState, TopicSource, TopicSourceKind
from masterly.multi_user.context import current_user_for, set_current_user
from masterly.services.knowledge.chat import ChatKnowledge
from masterly.services.knowledge.store import BaseRecord, DocumentRecord
from masterly.services.learning_paths import LearningPathStore
from tests.conftest import new_owner

OUTLINE = [
    {
        "name": "Limits",
        "objective": "Compute simple limits.",
        "knowledge_points": [
            {"name": "What a limit is", "type": "concept", "client_ref": "idea"},
            {"name": "Limit laws", "type": "procedure", "prerequisite_refs": ["idea"]},
        ],
    },
    {"title": "Derivatives", "objectives": ["slope_of_a_curve", {"name": "Power rule", "type": "memory"}]},
]


@pytest.fixture
def tutor(needs_db):
    owner = new_owner()

    def run(scenario):
        async def main():
            set_current_user(current_user_for(owner))
            store = LearningPathStore(owner.id)
            record = await store.create("Learn calculus for my exam", PathState(name="Calculus"))
            try:
                return await scenario(store, record.id)
            finally:
                await dispose_engine()

        return asyncio.run(main())

    return run


async def _call(tool, path_id, learning_mode="outline", **kwargs):
    result = await tool.execute(
        **kwargs, _path_id=path_id, _learning_mode=learning_mode, _session_id="", _turn_id=""
    )
    return result, json.loads(result.content) if result.success else result.content


def test_a_new_path_asks_for_intake_and_a_first_draft(tutor):
    async def scenario(store, path_id):
        result, status = await _call(MasteryStatusTool(), path_id)
        assert status["status"] == "empty" and status["intake_needed"] is True
        assert status["goal"] == "Learn calculus for my exam" and status["path_name"] == "Calculus"
        assert "first draft" in status["message"] and status["mode"] == "outline"
        assert result.metadata["mastery_status"]["path_id"] == path_id

        _, recorded = await _call(
            MasteryProfileTool(), path_id, prior_knowledge="Algebra", time_budget="2 tuần"
        )
        assert recorded["updated_fields"] == ["prior_knowledge", "time_budget"]
        assert recorded["intake_needed"] is False
        refused, message = await _call(MasteryProfileTool(), path_id)
        assert not refused.success and "at least one" in message
        refused, message = await _call(MasteryProfileTool(), path_id, teaching_strategy="later")
        assert not refused.success

    tutor(scenario)


def test_building_reads_loose_shapes_and_keeps_the_name(tutor):
    async def scenario(store, path_id):
        _, built = await _call(MasteryBuildTool(), path_id, modules=OUTLINE, path_name="Other name")
        assert built["status"] == "built" and built["path_name"] == "Calculus"
        assert built["modules_added"] == 2 and built["knowledge_points_added"] == 4
        record = await store.get(path_id)
        first, second = record.state.modules
        assert first.objective == "Compute simple limits." and second.name == "Derivatives"
        assert [kp.id for kp in first.knowledge_points] == [f"{path_id}_m0_kp0", f"{path_id}_m0_kp1"]
        assert first.knowledge_points[1].prerequisite_ids == [first.knowledge_points[0].id]
        assert second.knowledge_points[0].name == "Slope Of A Curve"

        _, status = await _call(MasteryStatusTool(), path_id)
        assert status["status"] == "active" and status["next"]["action"] == "probe"
        assert status["map"]["counts"]["total"] == 4

        _, appended = await _call(
            MasteryBuildTool(),
            path_id,
            mode="append",
            modules=[{"name": "Integrals", "objective": "x", "knowledge_points": ["Area under a curve"]}],
        )
        assert appended["map"]["counts"]["total"] == 5
        assert (await store.get(path_id)).state.modules[2].id == f"{path_id}_m2"

        bad, message = await _call(MasteryBuildTool(), path_id, modules=[{"name": "x"}])
        assert not bad.success and "could not read any objective" in message
        bad, message = await _call(
            MasteryBuildTool(),
            path_id,
            modules=[{"name": "A", "knowledge_points": [{"name": "One", "prerequisite_refs": ["nope"]}]}],
        )
        assert not bad.success and "unknown prerequisite" in message
        assert (await store.get(path_id)).state.modules[2].name == "Integrals"

    tutor(scenario)


def test_revising_one_module(tutor):
    async def scenario(store, path_id):
        await _call(MasteryBuildTool(), path_id, modules=OUTLINE)
        module_id = f"{path_id}_m0"
        first, second = f"{module_id}_kp0", f"{module_id}_kp1"

        blocked, message = await _call(MasteryReviseTool(), path_id, module_id=module_id, remove=[first])
        assert not blocked.success and "still required by" in message

        await store.mutate(path_id, lambda state: state.mastery_levels.update({second: 0.95}))
        refused, message = await _call(
            MasteryReviseTool(), path_id, module_id=module_id, rewrite=[{"knowledge_point_id": second, "name": "New"}]
        )
        assert not refused.success and "already mastered" in message

        _, revised = await _call(
            MasteryReviseTool(),
            path_id,
            module_id=module_id,
            rewrite=[{"knowledge_point_id": first, "name": "Limits, informally"}],
            add=[{"name": "One-sided limits", "type": "concept"}],
        )
        assert revised["progress_reset"] == ["What a limit is"]
        points = revised["knowledge_points"]
        assert [p["name"] for p in points] == ["Limits, informally", "Limit laws", "One-sided limits"]
        new_first = points[0]["id"]
        assert new_first != first and points[1]["id"] == second
        # The point that required the old one now requires its rewrite.
        assert points[1]["prerequisite_ids"] == [new_first]
        assert (await store.get(path_id)).state.mastery_levels == {second: 0.95}

        missing, message = await _call(MasteryReviseTool(), path_id, module_id="nope", add=["x"])
        assert not missing.success and "Revise one of" in message
        empty, message = await _call(MasteryReviseTool(), path_id, module_id=module_id)
        assert not empty.success and "at least one of" in message

    tutor(scenario)


def test_outline_tools_refuse_outside_outline_mode_and_without_a_path(tutor):
    async def scenario(store, path_id):
        refused, message = await _call(MasteryBuildTool(), path_id, learning_mode="study", modules=OUTLINE)
        assert not refused.success and "'outline'" in message
        assert (await store.get(path_id)).state.modules == []
        nothing = await MasteryStatusTool().execute()
        assert not nothing.success
        gone = await MasteryStatusTool().execute(_path_id="00000000-0000-0000-0000-000000000000")
        assert not gone.success

    tutor(scenario)


def test_status_says_how_each_source_is_read(tutor):
    class Shelf:
        def name_of(self, record_id):
            return {"a" * 32: "at-1"}.get(record_id, "")

    async def scenario(store, path_id):
        def add(state):
            state.sources = [
                TopicSource(id="source_goal", kind=TopicSourceKind.GOAL, label="Learning goal"),
                TopicSource(id="s1", kind=TopicSourceKind.FILE, source_id="a" * 32, label="notes.md"),
                TopicSource(id="s2", kind=TopicSourceKind.FILE, source_id="b" * 32, label="gone.pdf"),
                TopicSource(id="s3", kind=TopicSourceKind.KNOWLEDGE_BASE, source_id="k1", label="Toán"),
                TopicSource(
                    id="s4",
                    kind=TopicSourceKind.KNOWLEDGE_BASE,
                    source_id="k1",
                    label="a.pdf",
                    metadata={"document_id": "d-a.pdf", "path": "Chương 1/a.pdf"},
                ),
                TopicSource(
                    id="s5",
                    kind=TopicSourceKind.KNOWLEDGE_BASE,
                    source_id="k1",
                    label="deleted.pdf",
                    metadata={"document_id": "d-deleted.pdf"},
                ),
                TopicSource(id="s6", kind=TopicSourceKind.KNOWLEDGE_BASE, source_id="k2", label="Gone"),
            ]

        await store.mutate(path_id, add)
        knowledge = ChatKnowledge(
            None,
            [BaseRecord("k1", "w", "Toán", False, "m", [], 0.0)],
            {"k1": [DocumentRecord("d-a.pdf", "k1", "Chương 1", "a.pdf", "", 1, "ready", "", 100, 0, "", 0, 0)]},
        )
        _, status = await _call(
            MasteryStatusTool(), path_id, _attachments=Shelf(), _knowledge=knowledge
        )
        rows = status["sources"]
        assert [(s["id"], s.get("read_as"), s["available"]) for s in rows[:2]] == [
            ("s1", "at-1", True),
            ("s2", "", False),
        ]
        assert [(s["id"], s["search_in"], s["available"]) for s in rows[2:]] == [
            ("s3", "Toán", True),
            ("s4", "Toán", True),
            ("s5", "", False),
            ("s6", "", False),
        ]
        assert rows[3]["only_document"] == "Chương 1/a.pdf" and "only_document" not in rows[2]

    tutor(scenario)
