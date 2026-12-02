"""Small outlines for the learning tests."""

from __future__ import annotations

from masterly.learning.models import (
    KnowledgePoint,
    KnowledgeType,
    LearningModule,
    TopicSource,
    TopicSourceKind,
)


def kp(
    kp_id: str,
    *,
    name: str = "",
    type: KnowledgeType = KnowledgeType.CONCEPT,
    module_id: str = "m0",
    prerequisites: list[str] | None = None,
) -> KnowledgePoint:
    return KnowledgePoint(
        id=kp_id,
        name=name or f"Objective {kp_id}",
        type=type,
        module_id=module_id,
        prerequisite_ids=prerequisites or [],
    )


def module(*points: KnowledgePoint, module_id: str = "m0", name: str = "Foundations", order: int = 0):
    return LearningModule(id=module_id, name=name, order=order, knowledge_points=list(points))


def source(source_id: str = "source_notes", kind: TopicSourceKind = TopicSourceKind.FILE):
    return TopicSource(id=source_id, kind=kind, label=source_id)
