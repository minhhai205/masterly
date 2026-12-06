"""Reading which option a reply picks."""

from __future__ import annotations

import pytest

from masterly.learning.models import PendingOption, PendingQuestion
from masterly.learning.pending import (
    is_readable_choice_answer,
    option_label_intent,
    parse_options,
    public_pending_question,
    resolve_answer,
    resolve_choice_submission,
)

OPTIONS = {"A": "Hà Nội", "B": "Huế", "C": "Sài Gòn"}


@pytest.mark.parametrize(
    ("reply", "label"),
    [
        ("C", "C"),
        ("c.", "C"),
        ("B: Huế", "B"),
        ("Huế", "B"),
        ("chọn C", "C"),
        ("tôi chọn câu B", "B"),
        ("đáp án là A", "A"),
        ("em nghĩ là C", "C"),
        ("the answer is C", "C"),
        ("I'd pick B", "B"),
    ],
)
def test_a_reply_that_picks_one_option_is_read(reply, label):
    assert resolve_choice_submission(reply, OPTIONS) == label
    assert is_readable_choice_answer(reply, OPTIONS) is True


@pytest.mark.parametrize(
    "reply",
    ["tại sao B sai?", "B là gì", "why is B wrong", "A or B", "ABC", "", "không biết"],
)
def test_a_question_or_an_ambiguous_reply_is_not_a_pick(reply):
    assert is_readable_choice_answer(reply, OPTIONS) is False


def test_a_letter_inside_a_vietnamese_word_is_not_a_label():
    assert resolve_choice_submission("có lẽ câu B", OPTIONS) == "B"


def test_options_keep_their_labels_or_get_them_by_position():
    assert parse_options(["A. red", "B. blue"]) == {"A": "red", "B": "blue"}
    assert parse_options(["red", "blue"]) == {"A": "red", "B": "blue"}
    # A formula is not option X.
    assert option_label_intent(["x - 1 = 0", "x + 1 = 0"]) is None
    assert parse_options(["x - 1 = 0", "x + 1 = 0"]) == {"A": "x - 1 = 0", "B": "x + 1 = 0"}


def test_an_expected_answer_resolves_to_its_label():
    assert resolve_answer("b", OPTIONS) == "B"
    assert resolve_answer("C: Sài Gòn", OPTIONS) == "C"
    assert resolve_answer("Huế", OPTIONS) == "B"
    assert resolve_answer("Đà Nẵng", OPTIONS) == ""


def test_the_public_question_hides_the_answer():
    pending = PendingQuestion(
        question_id="q1",
        knowledge_point_id="kp1",
        prompt="Pick the blue option",
        question_type="choice",
        expected_answer="B",
        explanation="Blue is B",
        options=[PendingOption(label="A", body="red"), PendingOption(label="B", body="blue")],
    )
    assert public_pending_question(pending).to_dict() == {
        "question_id": "q1",
        "prompt": "Pick the blue option",
        "question_type": "choice",
        "options": [
            {"id": "A", "label": "A", "body": "red"},
            {"id": "B", "label": "B", "body": "blue"},
        ],
    }
    short = PendingQuestion(question_id="q2", knowledge_point_id="kp1", expected_answer="x")
    assert public_pending_question(short).to_dict()["options"] == []
