"""Decisions over a learning path: what is mastered, what comes next, the whole map.

No model calls, no storage. What comes next is computed from what is mastered
each time, never kept as a cursor: the first point in outline order that has not
cleared its gate is the next one, so a point proven early is simply skipped.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from masterly.learning.models import KnowledgePoint, KnowledgeType, PathState

# Points checked by questions must reach this recency-weighted accuracy.
QUANTITATIVE_GATE: dict[KnowledgeType, float] = {
    KnowledgeType.MEMORY: 0.9,
    KnowledgeType.PROCEDURE: 0.9,
}
# Points with rarely one right answer are checked by the learner's own
# explanation, judged by the tutor.
QUALITATIVE_TYPES: frozenset[KnowledgeType] = frozenset(
    {KnowledgeType.CONCEPT, KnowledgeType.DESIGN}
)
# What a passed explanation shows as on the map.
_QUALITATIVE_PASS_DISPLAY = 1.0


def path_display_name(state: PathState, fallback: str = "") -> str:
    """The path's own name; without one the first module's, then *fallback*."""
    named = state.name.strip()
    if named:
        return named
    first_module = state.modules[0].name.strip() if state.modules else ""
    return first_module or fallback


def gate_threshold(kp_type: KnowledgeType) -> float:
    if kp_type in QUALITATIVE_TYPES:
        return _QUALITATIVE_PASS_DISPLAY
    return QUANTITATIVE_GATE.get(kp_type, 0.9)


def gate_kind(kp: KnowledgePoint) -> str:
    """``qualitative`` (explanation) or ``quantitative`` (questions)."""
    return "qualitative" if kp.type in QUALITATIVE_TYPES else "quantitative"


def is_mastered(state: PathState, kp: KnowledgePoint) -> bool:
    if kp.type in QUALITATIVE_TYPES:
        return bool(state.qualitative_mastery.get(kp.id, False))
    return state.mastery_levels.get(kp.id, 0.0) >= gate_threshold(kp.type)


def display_mastery(state: PathState, kp: KnowledgePoint) -> float:
    """0..1 for the map: a passed explanation shows full, otherwise the accuracy."""
    if kp.type in QUALITATIVE_TYPES and state.qualitative_mastery.get(kp.id):
        return _QUALITATIVE_PASS_DISPLAY
    return float(state.mastery_levels.get(kp.id, 0.0))


def objective_status(state: PathState, kp: KnowledgePoint) -> str:
    """``mastered``, ``learning`` (checked at least once) or ``new``."""
    if is_mastered(state, kp):
        return "mastered"
    seen = kp.id in state.mastery_levels or kp.id in state.qualitative_mastery
    return "learning" if seen else "new"


def find_knowledge_point(state: PathState, kp_id: str) -> tuple[KnowledgePoint | None, str, str]:
    """``(point, module id, module name)``, or ``(None, "", "")``."""
    for module in state.modules:
        for kp in module.knowledge_points:
            if kp.id == kp_id:
                return kp, module.id, module.name
    return None, "", ""


@dataclass(frozen=True)
class NextStep:
    """What to work on next. ``action`` guides the tutor; the point and its gate bind.

    ``probe`` (a new point: check first), ``teach``
    (a new point, taught first as the learner asked), ``practice`` (questions
    below the gate), ``assess`` (an explanation still to judge), ``complete``
    (nothing left, which is also what a path without an outline reports).
    """

    action: str
    module_id: str = ""
    module_name: str = ""
    knowledge_point_id: str = ""
    knowledge_point_name: str = ""
    knowledge_point_type: str = ""
    status: str = ""
    gate: str = ""
    mastery: float = 0.0
    threshold: float = 0.0
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "module_id": self.module_id,
            "module_name": self.module_name,
            "knowledge_point_id": self.knowledge_point_id,
            "knowledge_point_name": self.knowledge_point_name,
            "knowledge_point_type": self.knowledge_point_type,
            "status": self.status,
            "gate": self.gate,
            "mastery": round(self.mastery, 3),
            "threshold": round(self.threshold, 3),
            "reason": self.reason,
        }


def next_objective(state: PathState) -> NextStep:
    """The first point in outline order that has not cleared its gate."""
    teach_first = (
        state.learner_profile is not None
        and state.learner_profile.teaching_strategy == "teach_first"
    )
    for module in sorted(state.modules, key=lambda m: m.order):
        for kp in module.knowledge_points:
            if is_mastered(state, kp):
                continue
            status = objective_status(state, kp)
            gate = gate_kind(kp)
            if status == "new":
                action = "teach" if teach_first else "probe"
                reason = (
                    "New point: teach it before checking, as the learner asked."
                    if teach_first
                    else "New point: check first, so the learner can show they know it."
                )
            else:
                action = "assess" if gate == "qualitative" else "practice"
                reason = "The point is below its mastery gate; keep working on it."
            return NextStep(
                action=action,
                module_id=module.id,
                module_name=module.name,
                knowledge_point_id=kp.id,
                knowledge_point_name=kp.name,
                knowledge_point_type=kp.type.value,
                status=status,
                gate=gate,
                mastery=display_mastery(state, kp),
                threshold=gate_threshold(kp.type),
                reason=reason,
            )
    return NextStep(action="complete", reason="Every point is mastered.")


def map_summary(state: PathState, fallback_name: str = "") -> dict[str, Any]:
    """The whole outline with the status of each point, for the tutor and the pages."""
    counts = {"mastered": 0, "learning": 0, "new": 0, "total": 0}
    modules_out: list[dict[str, Any]] = []
    for module in sorted(state.modules, key=lambda m: m.order):
        points: list[dict[str, Any]] = []
        mastered = 0
        for kp in module.knowledge_points:
            status = objective_status(state, kp)
            counts[status] += 1
            counts["total"] += 1
            mastered += status == "mastered"
            points.append(
                {
                    "id": kp.id,
                    "name": kp.name,
                    "type": kp.type.value,
                    "prerequisite_ids": list(kp.prerequisite_ids),
                    "topic_source_ids": list(kp.topic_source_ids),
                    "status": status,
                    "mastery": round(display_mastery(state, kp), 3),
                }
            )
        modules_out.append(
            {
                "id": module.id,
                "name": module.name,
                "objective": module.objective,
                "order": module.order,
                "mastered": mastered,
                "total": len(module.knowledge_points),
                "knowledge_points": points,
            }
        )
    return {
        "name": path_display_name(state, fallback_name),
        "counts": counts,
        "complete": counts["total"] > 0 and counts["mastered"] == counts["total"],
        "modules": modules_out,
    }


__all__ = [
    "QUALITATIVE_TYPES",
    "QUANTITATIVE_GATE",
    "NextStep",
    "display_mastery",
    "find_knowledge_point",
    "gate_kind",
    "gate_threshold",
    "is_mastered",
    "map_summary",
    "next_objective",
    "objective_status",
    "path_display_name",
]
