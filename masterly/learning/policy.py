"""Decisions over a learning path: what is mastered, what comes next, the whole map.

No model calls, no storage. What comes next is computed from what is mastered
each time, never kept as a cursor: a pending question first, then a review that
is due, then the first point in outline order that has not cleared its gate, so
a point proven early is simply skipped.
"""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any

from masterly.learning.models import KnowledgePoint, KnowledgeType, PathState, ReviewTask
from masterly.learning.pending import PublicPendingQuestion, public_pending_question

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


def due_reviews(state: PathState, *, now: float | None = None) -> list[ReviewTask]:
    """Reviews whose time has come, highest forgetting risk first."""
    from masterly.learning.scheduler import review_sort_key

    moment = time.time() if now is None else now
    due = [task for task in state.review_queue if task.due_at <= moment]
    due.sort(key=lambda task: review_sort_key(task, now=moment))
    return due


def upcoming_review(state: PathState, *, now: float | None = None) -> dict[str, Any] | None:
    """The soonest review not yet due, so the tutor can say when to come back."""
    moment = time.time() if now is None else now
    later = [task for task in state.review_queue if task.due_at > moment]
    if not later:
        return None
    task = min(later, key=lambda item: item.due_at)
    kp, _, _ = find_knowledge_point(state, task.knowledge_point_id)
    return {
        "knowledge_point_id": task.knowledge_point_id,
        "knowledge_point_name": kp.name if kp else "",
        "due_at": task.due_at,
        "in_days": round((task.due_at - moment) / 86400.0, 1),
    }


@dataclass(frozen=True)
class NextStep:
    """What to work on next. ``action`` guides the tutor; the point and its gate bind.

    ``answer_pending`` (a posed question waits for its answer), ``review`` (a
    review is due), ``probe`` (a new point: check first), ``teach`` (a new
    point, taught first as the learner asked), ``practice`` (questions below
    the gate), ``assess`` (an explanation still to judge), ``complete``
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
    forgetting_risk: float = 0.0
    pending_question: PublicPendingQuestion | None = None
    #: The conversation the pending question was posed in.
    session_id: str = ""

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
            "forgetting_risk": round(self.forgetting_risk, 3),
            "pending_question": (
                self.pending_question.to_dict() if self.pending_question is not None else None
            ),
            "session_id": self.session_id,
        }


def _pending_step(state: PathState) -> NextStep | None:
    active = state.active_question
    if active is None:
        return None
    pending = active.question
    kp, module_id, module_name = find_knowledge_point(state, pending.knowledge_point_id)
    return NextStep(
        action="answer_pending",
        module_id=module_id or pending.module_id,
        module_name=module_name,
        knowledge_point_id=pending.knowledge_point_id,
        knowledge_point_name=kp.name if kp else "",
        knowledge_point_type=kp.type.value if kp else "",
        status=objective_status(state, kp) if kp else "learning",
        gate=gate_kind(kp) if kp else "",
        mastery=display_mastery(state, kp) if kp else 0.0,
        threshold=gate_threshold(kp.type) if kp else 0.0,
        reason="A posed question is waiting for the learner's answer; grade it first.",
        pending_question=public_pending_question(pending),
        session_id=active.session_id,
    )


def _review_step(state: PathState, now: float | None) -> NextStep | None:
    deferred = set(state.deferred_objectives)
    for task in due_reviews(state, now=now):
        if task.knowledge_point_id in deferred:
            continue
        kp, module_id, module_name = find_knowledge_point(state, task.knowledge_point_id)
        if kp is None:
            continue
        return NextStep(
            action="review",
            module_id=module_id,
            module_name=module_name,
            knowledge_point_id=kp.id,
            knowledge_point_name=kp.name,
            knowledge_point_type=kp.type.value,
            status=objective_status(state, kp),
            gate=gate_kind(kp),
            mastery=display_mastery(state, kp),
            threshold=gate_threshold(kp.type),
            reason=task.reason or "This point is due for review.",
            forgetting_risk=task.forgetting_risk,
        )
    return None


def next_objective(state: PathState, *, now: float | None = None) -> NextStep:
    """A pending question, then a due review, then the first point not mastered.

    A deferred point comes only when nothing else is left.
    """
    step = _pending_step(state) or _review_step(state, now)
    if step is not None:
        return step
    teach_first = (
        state.learner_profile is not None
        and state.learner_profile.teaching_strategy == "teach_first"
    )
    deferred = set(state.deferred_objectives)
    deferred_fallback: NextStep | None = None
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
            step = NextStep(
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
            if kp.id in deferred:
                deferred_fallback = deferred_fallback or step
                continue
            return step
    if deferred_fallback is not None:
        return deferred_fallback
    return NextStep(action="complete", reason="Every point is mastered and no review is due.")


def map_summary(
    state: PathState, fallback_name: str = "", *, now: float | None = None
) -> dict[str, Any]:
    """The whole outline with the status of each point, for the tutor and the pages."""
    moment = time.time() if now is None else now
    counts = {"mastered": 0, "learning": 0, "new": 0, "total": 0}
    review_at = {task.knowledge_point_id: task.due_at for task in state.review_queue}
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
                    "deferred": kp.id in state.deferred_objectives,
                    "next_review_at": review_at.get(kp.id),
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
        "due_reviews": len(due_reviews(state, now=moment)),
        "next_review": upcoming_review(state, now=moment),
        "complete": counts["total"] > 0 and counts["mastered"] == counts["total"],
        "modules": modules_out,
    }


__all__ = [
    "QUALITATIVE_TYPES",
    "QUANTITATIVE_GATE",
    "NextStep",
    "display_mastery",
    "due_reviews",
    "find_knowledge_point",
    "gate_kind",
    "gate_threshold",
    "is_mastered",
    "map_summary",
    "next_objective",
    "objective_status",
    "path_display_name",
    "upcoming_review",
]
