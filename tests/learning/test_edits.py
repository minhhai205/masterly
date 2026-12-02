"""Changing an outline keeps each point's progress only while it is the same point."""

from __future__ import annotations

import pytest

from masterly.learning.edits import build_outline, record_learner_profile, rename
from masterly.learning.models import KnowledgeType, PathState
from masterly.learning.relations import ObjectiveRelationError, RelationRefs
from tests.learning.helpers import kp, module, source

PATH = "p1"


def _seeded() -> PathState:
    state = PathState(sources=[source()])
    build_outline(
        state,
        PATH,
        [module(kp("a", name="Limits"), kp("b", name="Derivatives", type=KnowledgeType.MEMORY))],
    )
    state.mastery_levels = {"a": 0.5, "b": 0.95}
    state.qualitative_mastery = {"a": True}
    return state


def test_a_rebuilt_outline_keeps_the_ids_of_the_same_points():
    state = _seeded()
    identity = build_outline(
        state,
        PATH,
        [
            module(
                kp("x", name="derivatives", type=KnowledgeType.MEMORY),
                kp("y", name="Integrals"),
            )
        ],
    )
    points = state.modules[0].knowledge_points
    assert points[0].id == "b" and identity.preserved == ["b"]
    assert points[1].id == "y" and identity.minted == ["y"]
    assert identity.dropped == ["a"]
    # What belonged to the point that left goes with it.
    assert state.mastery_levels == {"b": 0.95} and state.qualitative_mastery == {}


def test_a_new_point_never_takes_an_id_that_held_progress():
    state = _seeded()
    build_outline(state, PATH, [module(kp("a", name="Something else entirely"))])
    new_id = state.modules[0].knowledge_points[0].id
    assert new_id != "a" and new_id.startswith("m0_kp_")
    assert state.mastery_levels == {}


def test_same_name_and_type_twice_is_not_matched():
    state = _seeded()
    build_outline(state, PATH, [module(kp("x", name="Limits"), kp("z", name="Limits"))])
    ids = [point.id for point in state.modules[0].knowledge_points]
    assert "a" not in ids and len(set(ids)) == 2


def test_reordering_keeps_progress():
    state = _seeded()
    build_outline(
        state,
        PATH,
        [module(kp("b", name="Derivatives", type=KnowledgeType.MEMORY), kp("a", name="Limits"))],
        identity_mode="explicit",
    )
    assert [p.id for p in state.modules[0].knowledge_points] == ["b", "a"]
    assert state.mastery_levels == {"a": 0.5, "b": 0.95}


def test_appended_modules_get_their_ids_and_resolve_references():
    state = _seeded()
    identity = build_outline(
        state,
        PATH,
        [module(kp("draft"), module_id="draft_m", name="Next")],
        append=True,
        relation_refs={
            "draft": RelationRefs(
                client_ref="next", prerequisite_refs=["a"], topic_source_refs=["source_notes"]
            )
        },
    )
    appended = state.modules[1]
    assert appended.id == "p1_m1" and appended.order == 1
    point = appended.knowledge_points[0]
    assert point.id == "p1_m1_kp0" and identity.minted == [point.id]
    assert point.prerequisite_ids == ["a"] and point.topic_source_ids == ["source_notes"]


def test_an_inconsistent_change_leaves_the_outline_as_it_was():
    state = _seeded()
    before = state.model_dump()
    with pytest.raises(ObjectiveRelationError, match="unknown prerequisite ref"):
        build_outline(
            state,
            PATH,
            [module(kp("draft"), module_id="draft_m")],
            append=True,
            relation_refs={"draft": RelationRefs(prerequisite_refs=["missing"])},
        )
    with pytest.raises(ObjectiveRelationError, match="ambiguous"):
        build_outline(
            state,
            PATH,
            [module(kp("x", name="One"), kp("y", name="Two"))],
            relation_refs={
                "x": RelationRefs(client_ref="same"),
                "y": RelationRefs(client_ref="same"),
            },
        )
    assert state.model_dump() == before


def test_building_names_only_a_path_without_a_name():
    state = PathState()
    build_outline(state, PATH, [module(kp("a"))], name="  Calculus  ")
    assert state.name == "Calculus"
    build_outline(state, PATH, [module(kp("a"))], name="Something else")
    assert state.name == "Calculus"
    assert rename(state, "  ") == "" and state.name == ""


def test_the_profile_is_merged_and_reports_what_changed():
    state = PathState()
    assert record_learner_profile(state, {"prior_knowledge": "Some algebra", "time_budget": "2 weeks"}) == [
        "prior_knowledge",
        "time_budget",
    ]
    assert record_learner_profile(state, {"time_budget": "2 weeks", "notes": None, "x": "y"}) == []
    assert record_learner_profile(state, {"teaching_strategy": "teach_first"}) == ["teaching_strategy"]
    profile = state.learner_profile
    assert profile.prior_knowledge == "Some algebra" and profile.teaching_strategy == "teach_first"
    with pytest.raises(ValueError, match="teaching_strategy"):
        record_learner_profile(state, {"teaching_strategy": "random"})
    assert record_learner_profile(state, {"notes": "x" * 2000}) == ["notes"]
    assert len(state.learner_profile.notes) == 600
