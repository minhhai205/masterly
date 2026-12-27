"""Which step comes next on a concept, and what its question is about."""

from __future__ import annotations

import pytest

from masterly.learning.evidence import standing
from masterly.learning.steps import aim, next_step
from tests.learning.test_evidence import ans

WRONG, RIGHT = ans("incorrect"), ans()


@pytest.mark.parametrize(
    "answers, has_base, step",
    [
        ([], False, "teach"),
        ([RIGHT], False, "ask"),
        ([RIGHT] * 3, False, "passed"),
        ([WRONG], True, "explain"),
        ([ans("incorrect", unknown=True)], True, "reteach"),
        ([WRONG] * 2, True, "probe"),
        ([WRONG] * 2, False, "explain"),
        ([WRONG] * 4, True, "set_aside"),
        ([WRONG] * 3 + [RIGHT], True, "ask"),
    ],
)
def test_the_next_step(answers, has_base, step):
    assert next_step(standing(answers, 1), 1, has_base=has_base) == step


def aimed(answers, ideas, **more):
    return aim(answers, standing(answers, ideas), ideas, **more)


def test_the_first_question_may_ask_about_everything():
    wanted = aimed([], 3)
    assert wanted.ideas == (1, 2, 3) and "choice" in wanted.types


def test_a_question_goes_after_the_last_mistake():
    slip = ans("partial", ideas=(1, 2, 3), right=(1,), misconceptions=("nhầm A", "nhầm B", "nhầm C"))
    wanted = aimed([slip], 3)
    assert wanted.ideas == (2, 3) and wanted.misconceptions == ("nhầm A", "nhầm B")


def test_after_a_wrong_choice_comes_a_question_to_write():
    assert "choice" not in aimed([ans("incorrect", "choice")], 1).types
    assert "choice" in aimed([ans("incorrect", "choice", unknown=True)], 1).types


def test_an_old_misconception_is_looked_into_before_what_was_never_asked():
    slip = ans("incorrect", "choice", ideas=(1,), misconceptions=("nhầm A",))
    later = [slip, ans(ideas=(2,))]
    assert aimed(later, 3).misconceptions == ("nhầm A",) and aimed(later, 3).ideas == (1,)
    cleared = [*later, ans(ideas=(1,))]
    assert aimed(cleared, 3).misconceptions == () and aimed(cleared, 3).ideas == (3,)
