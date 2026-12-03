"""Posing, grading and repairing questions on a path, and judging explanations.

Pure rules over a :class:`PathState` and its :class:`AssessmentLedger`; the store
runs them under the path's lock and saves both together. A question lives in
``state.active_question`` until it is graded; the graded answer becomes one
ledger row, and the point's mastery and review schedule are computed again.
"""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any
import uuid

from masterly.learning.grading import classify_error, grade_answer
from masterly.learning.ledger import Assessment, AssessmentLedger
from masterly.learning.mastery import compute_mastery
from masterly.learning.models import (
    ActiveQuestion,
    DeferredObjective,
    KnowledgeType,
    PathState,
    PendingQuestion,
    QuestionStatus,
)
from masterly.learning.pending import is_readable_choice_answer, resolve_choice_submission
from masterly.learning.policy import (
    QUALITATIVE_TYPES,
    display_mastery,
    find_knowledge_point,
    gate_kind,
    gate_threshold,
    is_mastered,
    next_objective,
    objective_status,
)
from masterly.learning.scheduler import (
    ReviewInputs,
    SpacedRepetitionScheduler,
    review_sort_key,
    validate_desired_retention,
)

_NOTE_LIMIT = 500


class QuestionError(RuntimeError):
    """A question, answer or explanation the path cannot take."""


class NoPendingQuestion(QuestionError):
    """Nothing is waiting for an answer."""


class StaleQuestion(QuestionError):
    """The answer is for a question that is no longer the pending one."""

    def __init__(self, submitted_id: str, current_id: str) -> None:
        super().__init__(
            f"Question {submitted_id!r} is no longer pending; answer {current_id!r} instead"
        )
        self.submitted_id = submitted_id
        self.current_id = current_id


class UnreadableAnswer(QuestionError):
    """A reply to a choice question that does not pick exactly one option."""


@dataclass(frozen=True)
class GradeOutcome:
    question_id: str
    knowledge_point_id: str
    is_correct: bool
    #: The question had been graded already; this is the stored result.
    replayed: bool
    assessment_id: str


def _scheduler() -> SpacedRepetitionScheduler:
    return SpacedRepetitionScheduler()


def knowledge_types(state: PathState) -> dict[str, KnowledgeType]:
    return {kp.id: kp.type for module in state.modules for kp in module.knowledge_points}


def review_inputs(state: PathState, ledger: AssessmentLedger) -> ReviewInputs:
    return ReviewInputs(
        repetition_states=state.repetition_states,
        knowledge_types=knowledge_types(state),
        error_kp_ids=ledger.error_kp_ids(),
    )


def rebuild_review_queue(
    state: PathState,
    ledger: AssessmentLedger,
    scheduler: SpacedRepetitionScheduler | None = None,
    *,
    now: float | None = None,
) -> None:
    state.review_queue = (scheduler or _scheduler()).build_review_queue(
        review_inputs(state, ledger), now=now
    )


def set_desired_retention(
    state: PathState,
    ledger: AssessmentLedger,
    desired_retention: float,
    *,
    now: float | None = None,
) -> bool:
    """Change the path's recall target and reschedule every review; ``False`` if unchanged."""
    desired = validate_desired_retention(desired_retention)
    if state.desired_retention == desired and all(
        repetition.desired_retention == desired for repetition in state.repetition_states.values()
    ):
        return False
    scheduler = _scheduler()
    types = knowledge_types(state)
    for kp_id, repetition in state.repetition_states.items():
        scheduler.retarget(repetition, types.get(kp_id, KnowledgeType.MEMORY), desired)
    state.desired_retention = desired
    rebuild_review_queue(state, ledger, scheduler, now=now)
    return True


def review_plan(
    state: PathState, ledger: AssessmentLedger | None = None, *, now: float | None = None
) -> list[dict[str, Any]]:
    """Every scheduled review as the learner sees it now, due ones first by forgetting risk.

    Built afresh for the moment of reading, without saving: forgetting risk grows
    with time, so a stored queue would show yesterday's numbers.
    """
    moment = time.time() if now is None else now
    scheduler = _scheduler()
    inputs = ReviewInputs(
        repetition_states={
            kp_id: repetition.model_copy(deep=True)
            for kp_id, repetition in state.repetition_states.items()
        },
        knowledge_types=knowledge_types(state),
        error_kp_ids=ledger.error_kp_ids() if ledger is not None else set(),
    )
    names = {kp.id: kp.name for module in state.modules for kp in module.knowledge_points}
    tasks = scheduler.build_review_queue(inputs, now=moment)
    tasks.sort(key=lambda task: review_sort_key(task, now=moment))
    return [
        {
            "knowledge_point_id": task.knowledge_point_id,
            "knowledge_point_name": names.get(task.knowledge_point_id, ""),
            "knowledge_type": task.knowledge_type.value,
            "due_at": task.due_at,
            "due": task.due_at <= moment,
            "forgetting_risk": round(task.forgetting_risk, 3),
            "retrievability": round(scheduler.retrievability(task.state, now=moment), 3),
            "desired_retention": task.state.desired_retention,
            "lapse_count": task.state.lapse_count,
            "recent_failure": bool(
                task.state.consecutive_wrong or task.knowledge_point_id in inputs.error_kp_ids
            ),
        }
        for task in tasks
        if task.knowledge_point_id in names
    ]


def calculate_mastery(ledger: AssessmentLedger, kp_id: str) -> float:
    return compute_mastery([row.is_correct for row in ledger.answers(kp_id)])


# -- the pending question ---------------------------------------------------


def register_question(
    state: PathState, pending: PendingQuestion, *, session_id: str = "", turn_id: str = ""
) -> tuple[ActiveQuestion, bool]:
    """Pose *pending*, or return the question already pending and ``False``.

    A second question never replaces one waiting for its answer, so its
    expected answer cannot be overwritten.
    """
    if state.active_question is not None:
        return state.active_question, False
    kp, _, _ = find_knowledge_point(state, pending.knowledge_point_id)
    if kp is None:
        raise QuestionError(
            f"Unknown objective {pending.knowledge_point_id!r}; refresh mastery_status"
        )
    active = ActiveQuestion(question=pending, session_id=session_id, turn_id=turn_id)
    state.active_question = active
    state.deferred_objectives.pop(pending.knowledge_point_id, None)
    return active, True


def _pending(state: PathState, question_id: str) -> ActiveQuestion | None:
    active = state.active_question
    if active is None:
        return None
    if question_id and active.question.question_id != question_id:
        raise StaleQuestion(question_id, active.question.question_id)
    return active


def mark_question_awaiting(
    state: PathState, *, question_id: str = "", session_id: str = "", turn_id: str = ""
) -> ActiveQuestion | None:
    """The card of the pending question is in front of the learner."""
    active = _pending(state, question_id)
    if active is not None and active.status == QuestionStatus.REGISTERED:
        active.status = QuestionStatus.AWAITING_INPUT
        active.session_id = session_id or active.session_id
        active.turn_id = turn_id or active.turn_id
        active.updated_at = time.time()
    return active


def record_question_answer(
    state: PathState,
    answer: str,
    *,
    question_id: str = "",
    session_id: str = "",
    turn_id: str = "",
) -> ActiveQuestion | None:
    """Keep the learner's reply before the tutor sees it, so it survives the turn.

    A reply already kept stays, except an unreadable reply to a choice
    question, which a readable one replaces.
    """
    active = _pending(state, question_id)
    if active is None:
        return None
    incoming = str(answer or "")
    if active.status in (QuestionStatus.REGISTERED, QuestionStatus.AWAITING_INPUT):
        active.status = QuestionStatus.ANSWERED
        active.user_answer = incoming
    elif active.question.question_type == "choice":
        options = active.question.choice_map
        if not is_readable_choice_answer(
            active.user_answer, options
        ) and is_readable_choice_answer(incoming, options):
            active.user_answer = incoming
        else:
            return active
    else:
        return active
    active.session_id = session_id or active.session_id
    active.turn_id = turn_id or active.turn_id
    active.updated_at = time.time()
    return active


def abandon_active_question(state: PathState) -> bool:
    """Drop the pending question so the path can move on; whether there was one.

    Only on the learner's word: a pending question normally carries over to
    the next turn.
    """
    if state.active_question is None:
        return False
    state.active_question = None
    return True


# -- grading ----------------------------------------------------------------


def _answer_to_grade(active: ActiveQuestion, answer: str) -> tuple[str, str]:
    """``(reply to keep, answer to grade)``; raises :class:`UnreadableAnswer`."""
    question = active.question
    incoming = str(answer or "")
    if question.question_type != "choice":
        reply = active.user_answer if active.status == QuestionStatus.ANSWERED else incoming
        return reply, reply
    options = question.choice_map
    candidates = (
        [active.user_answer, incoming] if active.status == QuestionStatus.ANSWERED else [incoming]
    )
    for reply in candidates:
        if is_readable_choice_answer(reply, options):
            return reply, resolve_choice_submission(reply, options)
    raise UnreadableAnswer("The reply does not pick exactly one option; ask the learner again")


def grade_question(
    state: PathState,
    ledger: AssessmentLedger,
    *,
    answer: str = "",
    question_id: str = "",
    session_id: str = "",
    turn_id: str = "",
    now: float | None = None,
) -> GradeOutcome:
    """Grade the pending question and record it.

    Grading a question again returns its stored result and records nothing.
    With no expected answer the reply is graded wrong, never right.
    """
    if question_id:
        graded = [row for row in ledger.for_question(question_id) if not row.voided]
        active = state.active_question
        if graded and (active is None or active.question.question_id != question_id):
            row = graded[-1]
            return GradeOutcome(question_id, row.knowledge_point_id, row.is_correct, True, row.id)
    active = _pending(state, question_id)
    if active is None:
        raise NoPendingQuestion("No question is awaiting an answer")
    reply, graded_answer = _answer_to_grade(active, answer)
    question = active.question
    row = _apply_grade(
        state,
        ledger,
        question,
        graded_answer,
        session_id=session_id or active.session_id,
        turn_id=turn_id or active.turn_id,
        now=now,
    )
    state.active_question = None
    return GradeOutcome(
        question.question_id, question.knowledge_point_id, row.is_correct, False, row.id
    )


def _apply_grade(
    state: PathState,
    ledger: AssessmentLedger,
    question: PendingQuestion,
    user_answer: str,
    *,
    session_id: str,
    turn_id: str,
    now: float | None,
) -> Assessment:
    kp_id = question.knowledge_point_id
    is_correct = bool(question.expected_answer) and grade_answer(
        user_answer, question.expected_answer, question.question_type
    )
    # A right answer to a question this learner got wrong before is weaker evidence.
    retrying = ledger.question_open(question.question_id)
    already_scheduled = kp_id in state.repetition_states
    moment = time.time() if now is None else now
    row = ledger.add(
        Assessment(
            knowledge_point_id=kp_id,
            session_id=session_id,
            turn_id=turn_id,
            kind="review" if already_scheduled else "quiz",
            result="correct" if is_correct else "incorrect",
            question_id=question.question_id,
            module_id=question.module_id,
            prompt=question.prompt,
            question_type=question.question_type,
            options=list(question.options),
            expected_answer=question.expected_answer,
            explanation=question.explanation,
            difficulty=question.difficulty,
            user_answer=user_answer,
            quality=(0.6 if retrying else 1.0) if is_correct else 0.0,
            attempt_count=len(ledger.answers(kp_id)) + 1,
            error_type="" if is_correct else classify_error(user_answer).value,
            created_at=moment,
        )
    )
    state.deferred_objectives.pop(kp_id, None)
    state.mastery_levels[kp_id] = calculate_mastery(ledger, kp_id)
    kp_type = knowledge_types(state).get(kp_id)
    if kp_type is not None:
        scheduler = _scheduler()
        repetition = state.repetition_states.get(kp_id) or scheduler.get_initial_state(
            kp_type, desired_retention=state.desired_retention
        )
        state.repetition_states[kp_id] = repetition
        scheduler.schedule_review(repetition, kp_type, row.evidence())
        rebuild_review_queue(state, ledger, scheduler)
    return row


def recompute_objective(state: PathState, ledger: AssessmentLedger, kp_id: str) -> None:
    """Mastery and the review schedule of *kp_id* again from its counted rows."""
    if not kp_id:
        return
    state.mastery_levels[kp_id] = calculate_mastery(ledger, kp_id)
    scheduler = _scheduler()
    kp_type = knowledge_types(state).get(kp_id)
    events = ledger.evidence(kp_id)
    if kp_type is None or not events:
        state.repetition_states.pop(kp_id, None)
    else:
        state.repetition_states[kp_id] = scheduler.replay(
            kp_type, events, desired_retention=state.desired_retention
        )
    rebuild_review_queue(state, ledger, scheduler)


def repair_question(
    state: PathState,
    ledger: AssessmentLedger,
    question_id: str = "",
    *,
    action: str,
    expected_answer: str = "",
    reason: str = "",
) -> dict[str, Any]:
    """Take back a question (``void``) or fix its expected answer (``correct``).

    Without *question_id* it is the pending question, else the last one
    graded. Its answers are graded again and the point recomputed.
    """
    action_name = str(action or "").strip().lower()
    if action_name not in {"void", "correct"}:
        raise QuestionError("action must be 'void' or 'correct'")
    note = str(reason or "").strip()[:_NOTE_LIMIT]
    if not note:
        raise QuestionError("A reason is required so the repair can be audited")
    new_expected = str(expected_answer or "").strip()
    if action_name == "correct" and not new_expected:
        raise QuestionError("correcting a question requires the new expected_answer")

    active = state.active_question
    resolved_id = str(question_id or "").strip()
    if not resolved_id:
        if active is not None:
            resolved_id = active.question.question_id
        else:
            resolved_id = next(
                (
                    row.question_id
                    for row in reversed(ledger.rows())
                    if row.graded_by_question and not row.voided
                ),
                "",
            )
    if not resolved_id:
        raise NoPendingQuestion("No question is available to repair")
    pending = active if active is not None and active.question.question_id == resolved_id else None
    rows = ledger.for_question(resolved_id)
    if pending is None and not rows:
        raise NoPendingQuestion(f"No question {resolved_id!r} on this path")

    first = rows[0] if rows else None
    question = pending.question if pending is not None else None
    kp_id = question.knowledge_point_id if question else first.knowledge_point_id
    previous_expected = question.expected_answer if question else first.expected_answer
    question_type = (question.question_type if question else first.question_type) or "short"
    previous_is_correct = first.is_correct if first else None
    user_answer = (pending.user_answer if pending else "") or (first.user_answer if first else "")

    repaired_correct = previous_is_correct
    if action_name == "void":
        for row in rows:
            row.voided = True
            row.void_reason = note
        if pending is not None:
            state.active_question = None
        repaired_correct = None
        new_expected = previous_expected
    else:
        if pending is not None:
            pending.question.expected_answer = new_expected
        for row in rows:
            row.expected_answer = new_expected
            if row.voided:
                continue
            is_correct = grade_answer(row.user_answer, new_expected, question_type)
            row.result = "correct" if is_correct else "incorrect"
            row.quality = 1.0 if is_correct else 0.0
            row.error_type = "" if is_correct else classify_error(row.user_answer).value
            row.corrected = True
            repaired_correct = is_correct

    recompute_objective(state, ledger, kp_id)
    source = question or first
    return {
        "action": action_name,
        "question_id": resolved_id,
        "knowledge_point_id": kp_id,
        "module_id": source.module_id,
        "reason": note,
        "previous_expected": previous_expected,
        "expected_answer": new_expected,
        "previous_is_correct": previous_is_correct,
        "is_correct": repaired_correct,
        "user_answer": user_answer,
        "question_type": question_type,
        "prompt": source.prompt,
        "options": {option.label: option.body for option in source.options},
        "explanation": source.explanation,
        "difficulty": source.difficulty,
    }


def defer_objective(state: PathState, kp_id: str = "", *, note: str = "") -> dict[str, Any]:
    """Leave a point for now, without counting it mastered.

    Without *kp_id* it is the point of the pending question, else the next one.
    A pending question on it is dropped.
    """
    target_id = str(kp_id or "").strip()
    if not target_id:
        active = state.active_question
        target_id = (
            active.question.knowledge_point_id
            if active is not None
            else next_objective(state).knowledge_point_id
        )
    kp, _, _ = find_knowledge_point(state, target_id)
    if kp is None:
        raise QuestionError(f"Unknown objective {target_id!r}")
    if is_mastered(state, kp):
        raise QuestionError(f"{kp.name!r} is already mastered, so there is nothing to defer")
    abandoned = False
    active = state.active_question
    if active is not None and active.question.knowledge_point_id == target_id:
        state.active_question = None
        abandoned = True
    text = str(note or "").strip()[:_NOTE_LIMIT]
    state.deferred_objectives[target_id] = DeferredObjective(
        knowledge_point_id=target_id, note=text
    )
    return {"knowledge_point_id": target_id, "note": text, "abandoned_question": abandoned}


# -- starting over -----------------------------------------------------------


def reset_progress(state: PathState, ledger: AssessmentLedger) -> None:
    """Start the path over: the outline stays, everything learned on it goes.

    Mastery, explanations judged, the review schedule, deferred points, the
    pending question and every graded answer are cleared; the recall target is
    the learner's setting and stays.
    """
    state.mastery_levels = {}
    state.qualitative_mastery = {}
    state.repetition_states = {}
    state.review_queue = []
    state.deferred_objectives = {}
    state.active_question = None
    ledger.remove_points({row.knowledge_point_id for row in ledger.rows()})


# -- one point, in full -------------------------------------------------------


def point_report(
    state: PathState, ledger: AssessmentLedger, kp_id: str, *, now: float | None = None
) -> dict[str, Any] | None:
    """Everything known about one point: its gate, every counted answer, its review.

    The map stays thin because the tutor reads it every turn; this is read only
    when the learner opens a point. Answers taken back are left out. ``None``
    when *kp_id* is not on the path.
    """
    kp, module_id, module_name = find_knowledge_point(state, kp_id)
    if kp is None:
        return None
    moment = time.time() if now is None else now
    rows = sorted(ledger.counted(kp_id), key=lambda row: row.created_at)
    attempts = [
        {
            "id": row.id,
            "kind": row.kind,
            "prompt": row.prompt,
            "question_type": row.question_type,
            "answer": row.user_answer,
            "result": row.result,
            "correct": row.is_correct,
            "error_type": row.error_type,
            "corrected": row.corrected,
            "at": row.created_at,
        }
        for row in rows
    ]
    answered = [row for row in rows if row.graded_by_question]
    by_question: dict[str, list[Assessment]] = {}
    for row in answered:
        if row.question_id:
            by_question.setdefault(row.question_id, []).append(row)
    errors = []
    for question_rows in by_question.values():
        wrong = [index for index, row in enumerate(question_rows) if not row.is_correct]
        if not wrong:
            continue
        last_wrong = question_rows[wrong[-1]]
        errors.append(
            {
                "question_id": last_wrong.question_id,
                "prompt": last_wrong.prompt,
                "error_type": last_wrong.error_type,
                "retries": len(question_rows) - wrong[0] - 1,
                "cleared": question_rows[-1].is_correct,
                "at": question_rows[wrong[0]].created_at,
            }
        )
    review = next(
        (item for item in review_plan(state, ledger, now=moment) if item["knowledge_point_id"] == kp_id),
        None,
    )
    repetition = state.repetition_states.get(kp_id)
    return {
        "id": kp.id,
        "name": kp.name,
        "type": kp.type.value,
        "module_id": module_id,
        "module_name": module_name,
        "status": objective_status(state, kp),
        "gate": gate_kind(kp),
        "mastered": is_mastered(state, kp),
        "mastery": round(display_mastery(state, kp), 3),
        "threshold": round(gate_threshold(kp.type), 3),
        "deferred": kp_id in state.deferred_objectives,
        "attempts": attempts,
        "answered_count": len(answered),
        "correct_count": sum(1 for row in answered if row.is_correct),
        "errors": errors,
        "review": (
            {
                "due_at": review["due_at"],
                "due": review["due"],
                "retrievability": review["retrievability"],
                "forgetting_risk": review["forgetting_risk"],
                "desired_retention": review["desired_retention"],
                "lapse_count": review["lapse_count"],
                "stability": round(repetition.stability, 2),
            }
            if review is not None and repetition is not None
            else None
        ),
    }


# -- explanations ------------------------------------------------------------


def record_qualitative(
    state: PathState,
    ledger: AssessmentLedger,
    kp_id: str,
    *,
    passed: bool,
    evidence: str = "",
    session_id: str = "",
    turn_id: str = "",
    now: float | None = None,
) -> bool:
    """Judge the learner's explanation of a concept or design point.

    Pass or fail is the gate; the map's mastery follows it (full on a pass,
    at most 0.4 on a fail). One judgement per point per turn: recording it
    again changes nothing and returns ``False``.
    """
    kp, _, _ = find_knowledge_point(state, kp_id)
    if kp is None:
        raise QuestionError(f"Unknown objective {kp_id!r}; refresh mastery_status")
    if kp.type not in QUALITATIVE_TYPES:
        raise QuestionError(f"Objective {kp.name!r} must be graded with questions")
    row_id = ""
    if session_id or turn_id:
        row_id = uuid.uuid5(
            uuid.NAMESPACE_URL, f"masterly:qualitative:{session_id}:{turn_id}:{kp_id}"
        ).hex
        if ledger.find(row_id) is not None:
            return False
    state.qualitative_mastery[kp_id] = bool(passed)
    state.deferred_objectives.pop(kp_id, None)
    current = state.mastery_levels.get(kp_id, 0.0)
    state.mastery_levels[kp_id] = max(current, 1.0) if passed else min(current, 0.4)
    moment = time.time() if now is None else now
    row = Assessment(
        knowledge_point_id=kp_id,
        session_id=session_id,
        turn_id=turn_id,
        kind="qualitative",
        result="correct" if passed else "partial",
        user_answer=str(evidence or ""),
        quality=(1.0 if evidence else 0.9) if passed else 0.2,
        created_at=moment,
    )
    if row_id:
        row.id = row_id
    ledger.add(row)
    scheduler = _scheduler()
    repetition = state.repetition_states.get(kp_id) or scheduler.get_initial_state(
        kp.type, now=moment, desired_retention=state.desired_retention
    )
    state.repetition_states[kp_id] = repetition
    scheduler.schedule_review(repetition, kp.type, row.evidence(), now=moment)
    rebuild_review_queue(state, ledger, scheduler)
    return True


__all__ = [
    "GradeOutcome",
    "NoPendingQuestion",
    "QuestionError",
    "StaleQuestion",
    "UnreadableAnswer",
    "abandon_active_question",
    "calculate_mastery",
    "defer_objective",
    "grade_question",
    "knowledge_types",
    "mark_question_awaiting",
    "rebuild_review_queue",
    "review_plan",
    "set_desired_retention",
    "recompute_objective",
    "point_report",
    "record_qualitative",
    "reset_progress",
    "record_question_answer",
    "register_question",
    "repair_question",
    "review_inputs",
]
