"""What to do next with a concept, and what its next question is to find out.

The rules are read from the top and the first that fits decides. The model never
chooses: it teaches, asks and explains what these rules say.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .evidence import CORRECT, INCORRECT, Answer, Standing

# Misconceptions one question aims at.
MAX_AIMED = 2
WRITTEN_TYPES = ("short", "open")
ALL_TYPES = ("choice", "short", "open")


def next_step(state: Standing, ideas: int, *, has_base: bool) -> str:
    """"teach", "ask", "explain", "reteach", "probe", "set_aside" or "passed"."""
    if state.passed(ideas):
        return "passed"
    if state.last is None:
        return "teach"
    if state.last.result == CORRECT:
        return "ask"
    if state.stuck:
        return "set_aside"
    if state.wrong_in_a_row >= 2 and has_base:
        return "probe"
    return "reteach" if state.last.unknown else "explain"


@dataclass(frozen=True)
class Aim:
    """What a question asks about: ideas by number, and misconceptions to look into."""

    ideas: tuple[int, ...]
    misconceptions: tuple[str, ...] = field(default=())
    types: tuple[str, ...] = ALL_TYPES


def _open_misconceptions(answers: list[Answer]) -> list[tuple[str, tuple[int, ...]]]:
    """Those shown and not asked about with success since, newest first."""
    found: dict[str, tuple[int, ...]] = {}
    for answer in answers:
        if answer.result == CORRECT and answer.counts:
            found = {
                text: ideas for text, ideas in found.items() if not set(ideas) & set(answer.ideas)
            }
        wrong = tuple(idea for idea in answer.ideas if idea not in answer.right)
        for text in answer.misconceptions:
            found[text] = wrong or answer.ideas
    return list(found.items())[::-1]


def aim(answers: list[Answer], state: Standing, ideas: int, *, written: bool = False) -> Aim:
    """The next question on a concept: the last mistake, then a misconception not
    looked into again, then what was not answered right yet. *written* leaves out
    multiple choice, as after a wrong choice, where the options left give it away."""
    last = state.last
    if last is not None and last.type == "choice" and last.result == INCORRECT and not last.unknown:
        written = True
    types = WRITTEN_TYPES if written else ALL_TYPES
    every = tuple(range(1, ideas + 1))
    if last is not None and last.result != CORRECT:
        missed = tuple(idea for idea in last.ideas if idea not in last.right) or last.ideas
        return Aim(missed or every, last.misconceptions[:MAX_AIMED], types)
    since = _open_misconceptions(answers)[:MAX_AIMED]
    if since:
        asked = tuple(sorted({idea for _, about in since for idea in about}))
        return Aim(asked or every, tuple(text for text, _ in since), types)
    waiting = tuple(idea for idea in every if idea not in state.right)
    return Aim(waiting or every, (), types)


__all__ = ["ALL_TYPES", "Aim", "WRITTEN_TYPES", "aim", "next_step"]
