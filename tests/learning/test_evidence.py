"""What the answers prove: the probability known, when a concept is passed, when to stop."""

from __future__ import annotations

import pytest

from masterly.learning.evidence import Answer, final_done, review_rating, standing, updated


def ans(result="correct", kind="open", ideas=(1,), right=None, **more):
    if right is None:
        right = ideas if result == "correct" else ()
    more.setdefault("purpose", "practice")
    return Answer(id="q", type=kind, result=result, ideas=tuple(ideas), right=frozenset(right), **more)


def test_right_answers_raise_what_is_known_and_wrong_ones_lower_it():
    q, p = updated(0.1, "short", 1.0)
    assert q == pytest.approx(0.5, abs=0.001) and p == pytest.approx(0.55, abs=0.001)
    # A choice can be guessed, so it proves less.
    assert updated(0.1, "choice", 1.0)[0] == pytest.approx(0.2857, abs=0.001)
    assert updated(0.5, "short", 0.0)[0] == pytest.approx(0.1, abs=0.001)
    half = updated(0.5, "open", 0.5)[0]
    assert updated(0.5, "open", 0.0)[0] < half < updated(0.5, "open", 1.0)[0]


def test_passing_takes_enough_proof_and_every_idea():
    twice = [ans(ideas=(1,)), ans(ideas=(1,))]
    assert not standing(twice, 1).passed(1)
    thrice = [*twice, ans(ideas=(1,))]
    assert standing(thrice, 1).passed(1)
    # The probability is there, one idea was never asked about.
    assert not standing(thrice, 2).passed(2)
    assert standing([*thrice, ans(ideas=(2,))], 2).passed(2)


def test_what_was_right_with_help_proves_nothing_but_wrong_counts():
    assert standing([ans(assisted=True)], 1).p == pytest.approx(0.1)
    assert standing([ans("partial", ideas=(1, 2), right=(1,), assisted=True)], 2).right == set()
    known = [ans(), ans()]
    assert standing([*known, ans("incorrect", assisted=True)], 1).p < standing(known, 1).p


def test_after_three_helps_a_wrong_answer_leaves_it_for_later():
    wrong = [ans("incorrect")] * 3
    assert standing(wrong, 1).helps == 3 and not standing(wrong, 1).stuck
    assert standing([*wrong, ans("incorrect")], 1).stuck
    assert not standing([*wrong, ans()], 1).stuck
    # Taken up again, it is helped afresh.
    again = standing([*wrong, ans("incorrect"), ans("incorrect")], 1)
    assert not again.stuck and again.helps == 1


def test_wrong_twice_in_a_row_is_counted_apart_from_partly_right():
    assert standing([ans("incorrect"), ans("incorrect")], 1).wrong_in_a_row == 2
    assert standing([ans("incorrect"), ans("partial", ideas=(1, 2), right=(1,))], 2).wrong_in_a_row == 0


def test_a_wrong_last_question_of_the_part_asks_for_new_proof():
    passed = [ans(), ans(), ans()]
    slip = [*passed, ans("incorrect", purpose="final")]
    assert not standing(slip, 1).passed(1)
    # The probability may still be high: one right answer is needed all the same.
    assert standing([*slip, ans(), ans()], 1).passed(1)
    assert not final_done(slip)
    assert not final_done([*slip, ans()])
    assert final_done([*slip, ans(), ans(purpose="final")])


def test_forgetting_in_a_review_starts_the_proof_again():
    passed = [ans(), ans(), ans()]
    forgot = standing([*passed, ans("incorrect", purpose="review", review_no=1)], 1)
    assert forgot.p == pytest.approx(0.1) and forgot.right == set()
    kept = standing([*passed, ans(purpose="review", review_no=1)], 1)
    assert kept.passed(1)


@pytest.mark.parametrize(
    "answers, rating",
    [
        ([ans(purpose="review")], "good"),
        ([ans("incorrect", purpose="review")], "again"),
        ([ans(purpose="review", assisted=True)], "again"),
        ([ans("partial", purpose="review")], None),
        ([ans("partial", purpose="review"), ans(purpose="review")], "hard"),
        ([ans("partial", purpose="review"), ans("partial", purpose="review")], "again"),
    ],
)
def test_what_a_review_shows(answers, rating):
    assert review_rating(answers) == rating


def test_a_probe_moves_the_probability_but_not_the_count_of_helps():
    probed = standing([ans("incorrect", purpose="probe")], 1)
    assert probed.helps == 0 and probed.questions == 0 and probed.p < 0.12
