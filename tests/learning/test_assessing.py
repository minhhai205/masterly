"""Posing, answering, grading and repairing questions; judging explanations."""

from __future__ import annotations

import pytest

from masterly.learning.assessing import (
    NoPendingQuestion,
    QuestionError,
    StaleQuestion,
    UnreadableAnswer,
    abandon_active_question,
    defer_objective,
    grade_question,
    mark_question_awaiting,
    point_report,
    record_qualitative,
    record_question_answer,
    register_question,
    repair_question,
    reset_progress,
    review_plan,
    set_desired_retention,
)
from masterly.learning.edits import replace_modules
from masterly.learning.ledger import AssessmentLedger
from masterly.learning.models import (
    KnowledgeType,
    PathState,
    PendingOption,
    PendingQuestion,
    QuestionStatus,
)
from tests.learning.helpers import kp, module

DAY = 86400.0
START = 1_700_000_000.0


def _state() -> PathState:
    return PathState(
        modules=[
            module(
                kp("mem", type=KnowledgeType.MEMORY),
                kp("con", type=KnowledgeType.CONCEPT),
                kp("pro", type=KnowledgeType.PROCEDURE),
            )
        ]
    )


def _short(question_id: str = "q1", kp_id: str = "mem", expected: str = "photosynthesis"):
    return PendingQuestion(
        question_id=question_id,
        knowledge_point_id=kp_id,
        module_id="m0",
        prompt="What makes sugar from light?",
        expected_answer=expected,
        explanation="Plants do it.",
    )


def _choice(question_id: str = "q1", kp_id: str = "mem", expected: str = "B"):
    return PendingQuestion(
        question_id=question_id,
        knowledge_point_id=kp_id,
        prompt="Thủ đô cũ?",
        question_type="choice",
        expected_answer=expected,
        options=[PendingOption(label="A", body="Hà Nội"), PendingOption(label="B", body="Huế")],
    )


def _ask_and_grade(state, ledger, question, answer, *, now):
    register_question(state, question)
    return grade_question(state, ledger, answer=answer, now=now)


def test_a_question_waits_until_graded_and_cannot_be_replaced():
    state = _state()
    active, created = register_question(state, _short(), session_id="s1", turn_id="t1")
    assert created and active.status == QuestionStatus.REGISTERED
    again, created = register_question(state, _short("q2", expected="other"))
    assert not created and again.question.question_id == "q1"
    assert state.active_question.question.expected_answer == "photosynthesis"

    with pytest.raises(QuestionError):
        register_question(PathState(), _short())


def test_the_reply_is_kept_before_grading_and_graded_once():
    state, ledger = _state(), AssessmentLedger()
    register_question(state, _short())
    assert mark_question_awaiting(state).status == QuestionStatus.AWAITING_INPUT
    record_question_answer(state, "photosynthesis", session_id="s1", turn_id="t2")
    # A later reply does not replace a kept one.
    record_question_answer(state, "no idea")
    assert state.active_question.user_answer == "photosynthesis"

    outcome = grade_question(state, ledger, answer="ignored", question_id="q1", now=START)
    assert outcome.is_correct and not outcome.replayed
    assert state.active_question is None
    [row] = ledger.rows()
    assert (row.kind, row.result, row.user_answer, row.session_id) == (
        "quiz",
        "correct",
        "photosynthesis",
        "s1",
    )
    assert row.explanation == "Plants do it." and row.attempt_count == 1
    # One answer caps mastery at a half.
    assert state.mastery_levels["mem"] == 0.5
    assert "mem" in state.repetition_states and state.review_queue[0].knowledge_point_id == "mem"

    replay = grade_question(state, ledger, answer="wrong", question_id="q1", now=START + 5)
    assert replay.replayed and replay.is_correct and len(ledger.rows()) == 1


def test_grading_another_question_than_the_pending_one_is_refused():
    state, ledger = _state(), AssessmentLedger()
    register_question(state, _short())
    with pytest.raises(StaleQuestion):
        grade_question(state, ledger, answer="x", question_id="q-old")
    with pytest.raises(NoPendingQuestion):
        grade_question(_state(), ledger, answer="x")


def test_no_expected_answer_is_graded_wrong_and_opens_a_mistake():
    state, ledger = _state(), AssessmentLedger()
    outcome = _ask_and_grade(state, ledger, _short(expected=""), "anything plausible", now=START)
    assert not outcome.is_correct
    assert ledger.rows()[0].error_type == "application"
    assert ledger.error_kp_ids() == {"mem"}
    blank = _ask_and_grade(state, ledger, _short("q2"), "", now=START + DAY)
    assert not blank.is_correct and ledger.rows()[1].error_type == "metacognitive"


def test_a_right_answer_after_a_wrong_one_closes_the_mistake_with_weaker_evidence():
    state, ledger = _state(), AssessmentLedger()
    _ask_and_grade(state, ledger, _short(), "wrong guess", now=START)
    assert ledger.error_kp_ids() == {"mem"}
    assert state.review_queue[0].priority == 1
    _ask_and_grade(state, ledger, _short(), "photosynthesis", now=START + DAY)
    assert ledger.error_kp_ids() == set()
    second = ledger.rows()[1]
    assert (second.kind, second.quality, second.attempt_count) == ("review", 0.6, 2)


def test_a_choice_reply_is_read_or_refused_never_graded_wrong():
    state, ledger = _state(), AssessmentLedger()
    register_question(state, _choice())
    record_question_answer(state, "tại sao A sai?")
    with pytest.raises(UnreadableAnswer):
        grade_question(state, ledger, answer="hmm")
    assert ledger.rows() == [] and state.active_question is not None

    # A readable reply replaces the unreadable one that was kept.
    record_question_answer(state, "em chọn câu B")
    assert state.active_question.user_answer == "em chọn câu B"
    outcome = grade_question(state, ledger, now=START)
    assert outcome.is_correct and ledger.rows()[0].user_answer == "B"


def test_mastery_needs_several_recent_right_answers():
    state, ledger = _state(), AssessmentLedger()
    for index in range(3):
        question = _short(f"q{index}")
        _ask_and_grade(state, ledger, question, "photosynthesis", now=START + index * DAY)
    assert state.mastery_levels["mem"] == 1.0


def test_voiding_a_question_takes_its_answers_out_of_mastery_and_schedule():
    state, ledger = _state(), AssessmentLedger()
    _ask_and_grade(state, ledger, _short("q1"), "photosynthesis", now=START)
    _ask_and_grade(state, ledger, _short("q2"), "wrong", now=START + DAY)
    assert state.mastery_levels["mem"] == pytest.approx(0.95 / 1.95)

    with pytest.raises(QuestionError):
        repair_question(state, ledger, "q2", action="void")
    details = repair_question(state, ledger, "q2", action="void", reason="Two answers were right")
    assert details["question_id"] == "q2" and details["is_correct"] is None
    assert ledger.rows()[1].voided and ledger.rows()[1].void_reason == "Two answers were right"
    assert state.mastery_levels["mem"] == 0.5
    assert state.repetition_states["mem"].review_count == 1
    assert ledger.error_kp_ids() == set()

    repair_question(state, ledger, "q1", action="void", reason="Bad question")
    assert "mem" not in state.repetition_states and state.review_queue == []


def test_correcting_the_key_grades_the_answers_again():
    state, ledger = _state(), AssessmentLedger()
    _ask_and_grade(state, ledger, _short(expected="glycolysis"), "photosynthesis", now=START)
    assert ledger.error_kp_ids() == {"mem"}
    details = repair_question(
        state, ledger, action="correct", expected_answer="photosynthesis", reason="Wrong key"
    )
    assert details["previous_is_correct"] is False and details["is_correct"] is True
    row = ledger.rows()[0]
    assert (row.result, row.quality, row.corrected) == ("correct", 1.0, True)
    assert state.mastery_levels["mem"] == 0.5 and ledger.error_kp_ids() == set()


def test_voiding_the_pending_question_drops_it():
    state, ledger = _state(), AssessmentLedger()
    register_question(state, _short())
    repair_question(state, ledger, action="void", reason="Ambiguous")
    assert state.active_question is None and ledger.rows() == []


def test_deferring_skips_a_point_without_mastering_it():
    state = _state()
    register_question(state, _short(kp_id="mem"))
    result = defer_objective(state, note="later")
    assert result == {"knowledge_point_id": "mem", "note": "later", "abandoned_question": True}
    assert state.active_question is None and "mem" in state.deferred_objectives
    with pytest.raises(QuestionError):
        defer_objective(state, "missing")

    # Answering a deferred point brings it back.
    ledger = AssessmentLedger()
    _ask_and_grade(state, ledger, _short("q2", kp_id="mem"), "photosynthesis", now=START)
    assert "mem" not in state.deferred_objectives


def test_an_explanation_is_judged_once_per_turn():
    state, ledger = _state(), AssessmentLedger()
    with pytest.raises(QuestionError):
        record_qualitative(state, ledger, "mem", passed=True)
    assert record_qualitative(
        state,
        ledger,
        "con",
        passed=False,
        evidence="Mixed up terms",
        session_id="s1",
        turn_id="t1",
        now=START,
    )
    assert state.qualitative_mastery["con"] is False and state.mastery_levels["con"] == 0.0
    assert not record_qualitative(state, ledger, "con", passed=True, session_id="s1", turn_id="t1")
    assert record_qualitative(
        state, ledger, "con", passed=True, session_id="s1", turn_id="t2", now=START + DAY
    )
    rows = ledger.rows()
    assert [(row.kind, row.result) for row in rows] == [
        ("qualitative", "partial"),
        ("qualitative", "correct"),
    ]
    assert state.qualitative_mastery["con"] is True and state.mastery_levels["con"] == 1.0
    assert state.repetition_states["con"].review_count == 2


def test_abandoning_drops_only_a_pending_question():
    state = _state()
    assert abandon_active_question(state) is False
    register_question(state, _short())
    assert abandon_active_question(state) is True and state.active_question is None


def test_a_point_leaving_the_outline_takes_its_schedule_and_question():
    state, ledger = _state(), AssessmentLedger()
    _ask_and_grade(state, ledger, _short(kp_id="mem"), "photosynthesis", now=START)
    defer_objective(state, "pro")
    register_question(state, _short("q2", kp_id="mem"))
    replace_modules(state, [module(kp("con", type=KnowledgeType.CONCEPT), module_id="m9")])
    assert state.mastery_levels == {} and state.repetition_states == {}
    assert state.review_queue == [] and state.deferred_objectives == {}
    assert state.active_question is None


def test_a_pending_question_follows_its_point_to_another_module():
    state = _state()
    register_question(state, _short(kp_id="con"))
    moved = kp("con", type=KnowledgeType.CONCEPT, module_id="m9")
    replace_modules(state, [module(moved, module_id="m9")])
    assert state.active_question.question.module_id == "m9"


def test_a_higher_recall_target_brings_reviews_sooner_and_keeps_the_evidence():
    state, ledger = _state(), AssessmentLedger()
    for index in range(3):
        _ask_and_grade(
            state, ledger, _short(f"q{index}", kp_id="pro"), "photosynthesis",
            now=START + index * DAY,
        )
    before = state.repetition_states["pro"].next_review_at
    rows = len(ledger.rows())

    assert set_desired_retention(state, ledger, 0.97, now=START + 3 * DAY)
    sooner = state.repetition_states["pro"].next_review_at
    assert sooner < before
    assert state.desired_retention == 0.97
    assert state.review_queue[0].due_at == sooner and len(ledger.rows()) == rows
    assert not set_desired_retention(state, ledger, 0.97)

    set_desired_retention(state, ledger, 0.7)
    assert state.repetition_states["pro"].next_review_at > before
    with pytest.raises(ValueError):
        set_desired_retention(state, ledger, 0.5)


def test_the_review_plan_puts_due_points_first_and_marks_open_mistakes():
    state, ledger = _state(), AssessmentLedger()
    _ask_and_grade(state, ledger, _short("q1", kp_id="pro"), "photosynthesis", now=START)
    _ask_and_grade(state, ledger, _short("q2", kp_id="mem"), "wrong", now=START)
    plan = review_plan(state, ledger, now=START + 30 * DAY)
    assert {row["knowledge_point_id"] for row in plan} == {"pro", "mem"}
    assert all(row["due"] for row in plan)
    mistake = next(row for row in plan if row["knowledge_point_id"] == "mem")
    assert mistake["recent_failure"] and mistake["knowledge_point_name"] == "Objective mem"
    assert 0 <= mistake["retrievability"] <= 1 and mistake["desired_retention"] == 0.9

    later = review_plan(state, ledger, now=START)
    assert [row["due"] for row in later].count(False) >= 1


def test_a_point_report_shows_every_counted_answer_its_mistakes_and_its_review():
    state, ledger = _state(), AssessmentLedger()
    assert point_report(state, ledger, "nope") is None
    fresh = point_report(state, ledger, "mem", now=START)
    assert (fresh["status"], fresh["gate"], fresh["threshold"]) == ("new", "quantitative", 0.9)
    assert fresh["attempts"] == [] and fresh["review"] is None and fresh["errors"] == []

    _ask_and_grade(state, ledger, _short("q1"), "wrong guess", now=START)
    _ask_and_grade(state, ledger, _short("q1"), "photosynthesis", now=START + DAY)
    _ask_and_grade(state, ledger, _short("q2"), "wrong", now=START + 2 * DAY)
    repair_question(state, ledger, "q2", action="void", reason="Bad question")
    report = point_report(state, ledger, "mem", now=START + 3 * DAY)
    assert report["status"] == "learning" and report["module_name"]
    assert [(a["answer"], a["correct"]) for a in report["attempts"]] == [
        ("wrong guess", False),
        ("photosynthesis", True),
    ]
    assert report["attempts"][0]["prompt"] == "What makes sugar from light?"
    assert (report["answered_count"], report["correct_count"]) == (2, 1)
    assert report["errors"] == [
        {
            "question_id": "q1",
            "prompt": "What makes sugar from light?",
            "error_type": report["attempts"][0]["error_type"],
            "retries": 1,
            "cleared": True,
            "at": START,
        }
    ]
    review = report["review"]
    assert review["stability"] > 0 and 0 <= review["retrievability"] <= 1
    assert review["desired_retention"] == 0.9


def test_a_point_report_keeps_the_tutors_account_of_an_explanation():
    state, ledger = _state(), AssessmentLedger()
    record_qualitative(state, ledger, "con", passed=True, evidence="Clear, own words", now=START)
    report = point_report(state, ledger, "con", now=START)
    assert (report["gate"], report["mastered"], report["mastery"]) == ("qualitative", True, 1.0)
    assert [(a["kind"], a["answer"], a["correct"]) for a in report["attempts"]] == [
        ("qualitative", "Clear, own words", True)
    ]
    assert report["answered_count"] == 0 and report["errors"] == []


def test_starting_over_keeps_the_outline_and_the_recall_target_only():
    state, ledger = _state(), AssessmentLedger()
    _ask_and_grade(state, ledger, _short("q1"), "photosynthesis", now=START)
    record_qualitative(state, ledger, "con", passed=True, now=START)
    defer_objective(state, "pro")
    register_question(state, _short("q2"))
    set_desired_retention(state, ledger, 0.95, now=START)
    reset_progress(state, ledger)
    assert [kp.id for kp in state.modules[0].knowledge_points] == ["mem", "con", "pro"]
    assert state.mastery_levels == {} and state.qualitative_mastery == {}
    assert state.repetition_states == {} and state.review_queue == []
    assert state.deferred_objectives == {} and state.active_question is None
    assert ledger.rows() == [] and state.desired_retention == 0.95

