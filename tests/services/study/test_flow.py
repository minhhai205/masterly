"""Studying a path turn by turn: what each answer leads to."""

from __future__ import annotations

from datetime import timedelta

import pytest

from masterly.services.study.flow import StudyError, answered
from masterly.services.study.reviews import due, progress
from tests.services.study.helpers import KEY, Study, a_path


@pytest.fixture
def study(monkeypatch):
    def make(**parts):
        return Study(monkeypatch, a_path(**parts))

    return make


def test_a_concept_is_taught_asked_about_and_passed(study):
    s = study(Một={"A": 2, "B": 1})
    assert s.turn() == "teach"
    assert s.status("A") == "learning" and s.question.ideas == [1, 2]
    assert "ý 1" in s.step.brief and s.card["can_defer"]
    # Going on without answering leaves the question open and writes no other.
    assert s.turn() == "question" and s.count == 1
    assert s.answer() == "ask"
    assert s.grade["result"] == "correct" and s.concept("A").mastery > 0.5
    assert s.answer() == "ask"
    # Three in a row prove it; the next concept is taught in the same turn.
    assert s.answer() == "teach"
    assert s.status("A") == "passed" and s.concept("A").next_review_at is not None
    assert s.step.concept.name == "B" and any('"A"' in note for note in s.flow.notes)


def test_a_mistake_is_explained_and_asked_about_again(study):
    s = study(Một={"A": 3})
    s.turn()
    assert s.answer("yes", "missing", "wrong", misconception="tưởng là hàng đợi") == "explain"
    assert s.grade["result"] == "incorrect"
    assert "tưởng là hàng đợi" in s.step.brief
    assert s.step.asks[0].aim.ideas == (2, 3)
    assert s.step.asks[0].aim.misconceptions == ("tưởng là hàng đợi",)
    assert s.answer("yes", "missing") == "explain" and s.grade["result"] == "partial"
    assert s.turn("unknown") == "reteach"
    assert s.grade["response"] is None and s.grade["can_regrade"] is False


def test_wrong_twice_looks_at_what_it_builds_on(study):
    s = study(Một={"A": 1, "B": ("A",)})
    s.turn()
    s.until("teach")
    while s.step.concept.name != "B":
        s.answer()
    s.answer("wrong")
    assert s.answer("wrong") == "probe"
    assert s.step.concept.name == "A" and s.question.purpose == "probe"
    assert s.question.type != "choice"
    # The base is not solid either: it is gone over and asked about once more.
    assert s.answer("wrong") == "remedial"
    assert s.answer() == "explain" and s.step.concept.name == "B"
    assert any("return to" in note for note in s.flow.notes)
    # Not asked about a second time; the next wrong answer is explained, then it is enough.
    assert s.answer("wrong") == "explain"
    assert s.answer("wrong") == "set_aside"
    assert s.status("B") == "later" and s.question.status == "done"
    assert s.turn() == "final" and [ask.concept.name for ask in s.step.asks] == ["A"]


def test_a_part_ends_with_a_question_on_every_concept_passed(study):
    s = study(Một={"A": 1, "B": 1}, Hai={"C": 1})
    s.turn()
    s.until("final")
    assert (s.card["number"], s.card["total"]) == (1, 2) and s.card["purpose"] == "final"
    # One of them wrong: that one is practised again and has a last question of its own.
    assert s.answer("wrong") == "question" and s.card["number"] == 2
    assert s.answer() == "explain" and s.step.concept.name == "A" and s.status("A") == "learning"
    s.until("final")
    assert [ask.concept.name for ask in s.step.asks] == ["A"]
    assert s.answer() == "part_done"
    assert s.path.parts[0].status == "passed" and not s.step.asks
    assert s.turn() == "teach" and s.step.concept.name == "C"
    s.until("path_done")
    assert progress(s.path, s.now)["finished"]


def test_help_before_answering_makes_a_right_answer_prove_nothing(study):
    s = study(Một={"A": 1})
    s.turn()
    before = s.concept("A").mastery
    assert s.turn("hint") == "hint"
    # The card comes again under the hint.
    assert KEY not in s.step.brief and s.step.card is s.question and s.card["assisted"]
    s.answer()
    assert s.grade["result"] == "correct" and s.concept("A").mastery == pytest.approx(before)


def test_a_choice_is_graded_without_the_model_and_a_wrong_one_checks_the_key(study):
    s = study(Một={"A": 1})
    s.type = "choice"
    s.turn()
    assert len(s.card["options"]) == 4 and "answer" not in s.card
    s.turn("answer", KEY)
    assert s.grade["result"] == "correct" and not s.model.prompts("checks")
    s.turn("answer", "Sai 2")
    assert s.grade["result"] == "incorrect" and s.grade["misconceptions"] == ["nhầm 2"]
    assert len(s.model.prompts("checks")) == 1
    # After a wrong choice the next question is one to write.
    assert s.question.type != "choice"


def test_a_faulty_question_is_dropped_and_does_not_count(study):
    s = study(Một={"A": 1})
    s.type = "short"
    s.turn()
    first = s.question
    s.model.answers["checks"] = [{"key_is_right": False, "why": "Đáp án tính sai"}]
    assert s.turn("answer", "9") == "teach"
    assert first.status == "void" and s.grade["why"] == "Đáp án tính sai"
    assert s.concept("A").mastery == pytest.approx(0.1) and s.question.id != first.id


def test_a_short_answer_right_in_other_words_is_right(study):
    s = study(Một={"A": 1})
    s.type = "short"
    s.turn()
    s.model.answers["checks"] = [{"key_is_right": True, "answer_is_right": True}]
    s.turn("answer", "LIFO")
    assert s.grade["result"] == "correct"


def test_an_unclear_answer_is_asked_about_once(study):
    s = study(Một={"A": 1})
    s.turn()
    assert s.answer("unsure", text="lấy cái trên") == "unclear"
    assert s.question.status == "waiting" and s.card["unclear"] == ["A ý 1"]
    assert s.grade["unclear"] == ["A ý 1"]
    s.answer("unsure", text="ý là cái vào sau")
    assert s.question.status == "waiting"  # the next one
    done = answered(s.path, s.concept("A"))[0]
    assert done["result"] == "incorrect" and done["response"] == "lấy cái trên\ný là cái vào sau"


def test_a_complaint_drops_a_wrong_question_even_after_passing(study):
    s = study(Một={"A": 1, "B": 1})
    s.turn()
    s.answer()
    s.answer()
    last = s.question
    s.answer()
    assert s.status("A") == "passed"
    s.model.answers["checks"] = [{"key_is_right": False, "why": "Hai đáp án đều đúng"}]
    s.turn("report", question_id=last.id)
    assert last.status == "void" and s.status("A") == "learning"
    assert s.concept("A").next_review_at is None


def test_a_complaint_that_does_not_hold_is_explained_and_changes_nothing(study):
    s = study(Một={"A": 1})
    s.turn()
    s.answer("wrong")
    mastery, wrong = s.concept("A").mastery, s.concept("A").questions[0]
    assert s.turn("report", "Tôi thấy sai", question_id=wrong.id) == "kept"
    assert "Tôi thấy sai" in s.step.brief and wrong.result == "incorrect"
    assert s.concept("A").mastery == mastery


def test_grading_again_replaces_the_result_once(study):
    s = study(Một={"A": 1})
    s.turn()
    s.answer("missing")
    first = s.concept("A").questions[0]
    assert s.grade["can_regrade"]
    s.model.answers["ideas"] = [{"idea": 1, "verdict": "yes"}]
    s.turn("regrade", "Tôi có nói rồi", question_id=first.id)
    assert first.result == "correct" and first.detail["previous"]["result"] == "incorrect"
    assert s.concept("A").mastery > 0.5
    asked = len(s.model.prompts("ideas"))
    s.turn("regrade", question_id=first.id)
    assert len(s.model.prompts("ideas")) == asked


def test_answering_twice_counts_once(study):
    s = study(Một={"A": 1})
    s.turn()
    first = s.question
    s.answer()
    mastery = s.concept("A").mastery
    s.turn("answer", "lần nữa", question_id=first.id)
    assert s.grade["question_id"] == first.id and s.concept("A").mastery == mastery


def test_leaving_a_concept_or_a_part_and_coming_back(study):
    s = study(Một={"A": 1, "B": 1}, Hai={"C": 1})
    s.turn()
    left = s.question
    assert s.turn("later", concept_id="A") == "teach" and s.step.concept.name == "B"
    assert s.status("A") == "later" and left.status == "skipped"
    assert s.turn("learn", concept_id="A") == "teach" and s.step.concept.name == "A"
    assert s.turn("later", part_id="Một") == "teach" and s.step.concept.name == "C"
    s.until("path_done")
    assert '"Một"' in s.step.brief and not progress(s.path, s.now)["finished"]
    assert s.turn("learn", part_id="Một") == "teach" and s.step.concept.name == "A"


def test_a_part_left_whole_is_owed_and_opens_again(study):
    s = study(Một={"A": 1})
    s.turn()
    assert s.turn("later", concept_id="A") == "path_done"
    assert s.path.parts[0].status == "later"
    assert s.turn("learn", part_id="Một") == "teach" and s.status("A") == "learning"


def test_what_the_learner_said_they_know_is_asked_about_not_taught(study):
    s = study(Biết={"A": 1, "B": 1}, Một={"C": 1})
    for name in ("A", "B"):
        s.concept(name).status = "claimed"
    assert s.turn() == "claimed" and s.step.brief == "" and s.question.type != "choice"
    assert s.answer() == "claimed" and s.status("A") == "known"
    # The one they do not have is taught like any other.
    assert s.answer("wrong") in ("teach", "explain") and s.status("B") == "learning"
    s.until("part_done")
    assert s.concept("A").next_review_at is None


def test_when_everything_claimed_is_known_the_part_is_skipped(study):
    s = study(Biết={"A": 1}, Một={"C": 1})
    s.concept("A").status = "claimed"
    s.turn()
    assert s.answer() == "teach" and s.step.concept.name == "C"
    assert s.path.parts[0].status == "known"


def learned(s):
    s.turn()
    s.until("path_done")


def test_reviews_keep_what_is_known_and_bring_back_what_is_forgotten(study):
    s = study(Một={"A": 1, "B": 2, "C": 1})
    learned(s)
    assert due(s.path, s.now) == []
    s.now += timedelta(days=3)
    assert len(due(s.path, s.now)) == 3
    dates = {name: s.concept(name).next_review_at for name in "ABC"}
    assert s.turn("review") == "review"
    assert (s.card["number"], s.card["total"], s.card["purpose"]) == (1, 3, "review")
    assert s.answer() == "review" and s.status("A") == "mastered"
    assert s.concept("A").next_review_at > dates["A"]

    # Partly right: a second question on what was missing, and nothing told before it.
    assert s.answer("yes", "missing") == "review"
    assert s.grade["withheld"] and "answer" not in s.grade
    assert s.question.ideas == [2] and s.card["number"] == 2
    s.answer()
    assert [g["question_id"] for g in s.flow.grades][-1] != s.flow.grades[0]["question_id"]
    assert "answer" in s.flow.grades[0] and s.status("B") == "mastered"

    # Forgotten: taught again and practised until it is passed, then the review is over.
    assert s.answer("wrong") == "reteach" and s.status("C") == "relearn"
    assert s.card["purpose"] == "practice" and s.card["reviewing"]
    s.until("review_done")
    assert s.status("C") == "passed" and s.concept("C").next_review_at is not None
    for name, word in (("A", "Remembered: A"), ("B", "with effort: B"), ("C", "again: C")):
        assert word in s.step.brief, name
    assert s.turn() == "path_done"


def test_a_review_can_go_over_everything_and_with_nothing_due_says_so(study):
    s = study(Một={"A": 1}, Hai={"B": 1})
    learned(s)
    assert s.turn("review") == "path_done" and any("nothing to review" in n for n in s.flow.notes)
    assert s.turn("review", scope="all") == "review" and s.card["total"] == 2
    assert s.turn("review", part_id="Hai") == "review" and s.step.concept.name == "B"
    assert s.turn("review", concept_id="A") in ("review", "question") and s.step.concept.name == "A"


def test_a_message_is_an_answer_a_wish_to_go_on_or_something_to_talk_about(study):
    s = study(Một={"A": 1})
    s.turn()
    s.model.answers["kinds"] = [{"kind": "help"}]
    assert s.turn("", message="Đỉnh là gì?") == "help" and s.step.free
    assert s.question.assisted and "never give away" in s.step.brief
    s.model.answers["kinds"] = [{"kind": "other"}]
    assert s.turn("", message="Chào") == "talk"
    s.model.answers["kinds"] = [{"kind": "continue"}]
    assert s.turn("", message="Tiếp đi") == "question"
    s.model.answers["kinds"] = [{"kind": "answer"}]
    s.model.answers["ideas"] = [{"idea": 1, "verdict": "yes"}]
    s.turn("", message="Vào sau ra trước")
    assert s.grade["response"] == "Vào sau ra trước"
    # Asked about afterwards, the tutor knows what was answered.
    s.model.answers["kinds"] = [{"kind": "help"}]
    s.turn("", message="Sao câu vừa rồi đúng?")
    assert "Vào sau ra trước" in s.step.brief


def test_a_draft_cannot_be_studied(study):
    s = study(Một={"A": 1})
    s.path.status = "draft"
    with pytest.raises(StudyError) as refused:
        s.turn()
    assert refused.value.error_code == "path_not_approved"
