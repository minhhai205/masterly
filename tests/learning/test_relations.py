"""Prerequisites and sources stay consistent on every outline."""

from __future__ import annotations

from random import Random

import pytest

from masterly.learning.models import KnowledgePoint, TopicSourceKind
from masterly.learning.relations import (
    ObjectiveRelationError,
    RelationRefs,
    normalize_refs,
    resolve_relation_refs,
    validate_objective_relations,
)
from tests.learning.helpers import kp, module, source


def test_points_without_relations_read_as_empty():
    point = KnowledgePoint.model_validate(
        {"id": "kp1", "name": "Plain", "type": "concept", "module_id": "m0"}
    )
    assert point.prerequisite_ids == [] and point.topic_source_ids == []


def test_validation_deduplicates_and_keeps_the_first_order():
    point = kp("kp1", prerequisites=["kp0", "", "kp0", "kp2"])
    point.topic_source_ids = ["source_notes", "source_talk", "source_notes"]
    validate_objective_relations(
        [module(kp("kp0"), point, kp("kp2", prerequisites=["kp0"]))],
        [source("source_notes"), source("source_talk", TopicSourceKind.CHAT)],
    )
    assert point.prerequisite_ids == ["kp0", "kp2"]
    assert point.topic_source_ids == ["source_notes", "source_talk"]


@pytest.mark.parametrize(
    "prerequisites, match",
    [(["missing"], "unknown prerequisite"), (["kp1"], "own prerequisite"), (["kp2"], "Prerequisite cycle")],
)
def test_validation_rejects_invalid_prerequisites(prerequisites, match):
    with pytest.raises(ObjectiveRelationError, match=match):
        validate_objective_relations(
            [module(kp("kp1", prerequisites=prerequisites), kp("kp2", prerequisites=["kp1"]))], []
        )


@pytest.mark.parametrize("sources", [[], [source("goal", TopicSourceKind.GOAL)]])
def test_validation_rejects_sources_outside_the_path(sources):
    point = kp("kp1")
    point.topic_source_ids = ["goal" if sources else "source_notes"]
    with pytest.raises(ObjectiveRelationError, match="unknown or goal topic source"):
        validate_objective_relations([module(point)], sources)


def test_random_acyclic_graphs_stay_valid_until_a_bad_edge_is_added():
    rng = Random(1290)
    for _ in range(12):
        ids = [f"kp{index}" for index in range(rng.randint(2, 16))]
        points = [
            kp(point_id, prerequisites=[e for e in ids[:index] if rng.random() < 0.25])
            for index, point_id in enumerate(ids)
        ]
        validate_objective_relations([module(*points)], [])
        assert all(
            p.prerequisite_ids == normalize_refs(p.prerequisite_ids, label="prerequisite")
            for p in points
        )
        with pytest.raises(ObjectiveRelationError, match="own prerequisite"):
            validate_objective_relations([module(kp(ids[-1], prerequisites=[ids[-1]]))], [])


def test_request_references_resolve_to_final_ids():
    second = kp("draft_b")
    refs = {
        "draft_b": RelationRefs(
            client_ref="second", prerequisite_refs=["draft_a", "draft_a"], topic_source_refs=["notes"]
        )
    }
    resolve_relation_refs(
        [module(kp("draft_a"), second)],
        refs,
        prerequisite_aliases={"draft_a": "final_a", "second": "final_b"},
        source_aliases={"notes": "source_notes"},
        sources=[source()],
    )
    assert second.prerequisite_ids == ["final_a"]
    assert second.topic_source_ids == ["source_notes"]
