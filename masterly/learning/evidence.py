"""How well a concept is known, worked out from the answers given about it.

Bayesian Knowledge Tracing: every answer moves the probability that the concept is
known. ``q`` is what the answers so far prove and decides whether the concept is
passed; ``p`` adds what answering may have taught and is where the next answer
starts from. An open answer counts by the share of its ideas that are right.

Everything is worked out again from the stored answers, so dropping a question or
grading it again only takes running through them once more.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

# Where a concept starts, and the chance that one answer teaches it.
START = 0.10
LEARNED = 0.10
THRESHOLD = 0.95
# How likely a right answer is from someone who knows and someone who does not.
_RIGHT = {"choice": (0.90, 0.25), "short": (0.90, 0.10), "open": (0.90, 0.10)}

# Times the learner is helped with a concept before it is left for later.
MAX_HELPS = 3
# More questions than this before passing count as a struggle.
MANY_QUESTIONS = 7

PRACTICE, FINAL, REVIEW, PROBE = "practice", "final", "review", "probe"
CORRECT, PARTIAL, INCORRECT = "correct", "partial", "incorrect"


@dataclass(frozen=True)
class Answer:
    """One graded question about a concept."""

    id: str
    purpose: str
    type: str
    result: str
    # The ideas asked for and those answered right, numbered from 1.
    ideas: tuple[int, ...]
    right: frozenset[int] = frozenset()
    misconceptions: tuple[str, ...] = ()
    # The learner was helped before answering, or said they did not know.
    assisted: bool = False
    unknown: bool = False
    review_no: int | None = None

    @property
    def counts(self) -> bool:
        """What was right thanks to help proves nothing; a wrong answer always counts."""
        return not self.assisted or self.result == INCORRECT

    @property
    def share(self) -> float:
        if self.type != "open":
            return 1.0 if self.result == CORRECT else 0.0
        return len(self.right & set(self.ideas)) / len(self.ideas) if self.ideas else 0.0


def updated(p: float, kind: str, share: float) -> tuple[float, float]:
    """(q, p) after an answer whose *share* was right."""
    knows, guesses = _RIGHT[kind]
    if_right = p * knows / (p * knows + (1 - p) * guesses)
    if_wrong = p * (1 - knows) / (p * (1 - knows) + (1 - p) * (1 - guesses))
    q = share * if_right + (1 - share) * if_wrong
    return q, q + share * (1 - q) * LEARNED


def review_rating(answers: list[Answer]) -> str | None:
    """What one review of a concept shows: "good", "hard" or "again"; None while a
    second question is still to come."""
    first = answers[0]
    if first.assisted or first.result == INCORRECT:
        return "again"
    if first.result == CORRECT:
        return "good"
    if len(answers) < 2:
        return None
    second = answers[1]
    return "hard" if second.result == CORRECT and not second.assisted else "again"


@dataclass
class Standing:
    """Where the learner stands on a concept."""

    p: float = START
    q: float = START
    right: set[int] = field(default_factory=set)
    # Since the last pass, slip or time it was left for later.
    helps: int = 0
    wrong_in_a_row: int = 0
    questions: int = 0
    # Said "I don't know" on the way, so it had to be taught again.
    taught_again: bool = False
    # The last question of a part went wrong: one right answer is needed again.
    needs_proof: bool = False
    # Helped as often as it goes and still wrong.
    stuck: bool = False
    last: Answer | None = None

    def passed(self, ideas: int) -> bool:
        return (
            self.q >= THRESHOLD
            and not self.needs_proof
            and self.right >= set(range(1, ideas + 1))
        )

    @property
    def struggled(self) -> bool:
        return self.taught_again or self.questions > MANY_QUESTIONS

    def _start_over(self) -> None:
        self.helps = self.wrong_in_a_row = self.questions = 0
        self.taught_again = self.stuck = False


def standing(answers: Iterable[Answer], ideas: int) -> Standing:
    """Run through *answers*, oldest first."""
    state = Standing()
    reviews: dict[int, list[Answer]] = {}
    for answer in answers:
        if state.stuck or state.passed(ideas):
            state._start_over()
        if answer.counts:
            state.q, state.p = updated(state.p, answer.type, answer.share)
            state.right |= answer.right & set(answer.ideas)
        state.last = answer
        if answer.purpose == REVIEW:
            group = reviews.setdefault(answer.review_no or 0, [])
            group.append(answer)
            if review_rating(group) == "again":
                state = Standing(last=answer)  # forgotten: what came before proves nothing now
            continue
        if answer.purpose == PROBE:
            continue
        state.questions += 1
        if answer.result == CORRECT:
            state.wrong_in_a_row = 0
            if answer.counts:
                state.needs_proof = False
            continue
        if answer.purpose == FINAL:
            state._start_over()
            state.needs_proof = True
        state.taught_again = state.taught_again or answer.unknown
        state.wrong_in_a_row = state.wrong_in_a_row + 1 if answer.result == INCORRECT else 0
        if state.helps >= MAX_HELPS:
            state.stuck = True
        else:
            state.helps += 1
    return state


def final_done(answers: Iterable[Answer]) -> bool:
    """Whether the part's last question on the concept was answered right, and nothing wrong since."""
    done = False
    for answer in answers:
        if answer.purpose == PROBE or not answer.counts:
            continue
        if answer.result != CORRECT:
            done = False
        elif answer.purpose == FINAL:
            done = True
    return done


__all__ = [
    "Answer",
    "CORRECT",
    "FINAL",
    "INCORRECT",
    "MAX_HELPS",
    "PARTIAL",
    "PRACTICE",
    "PROBE",
    "REVIEW",
    "START",
    "Standing",
    "THRESHOLD",
    "final_done",
    "review_rating",
    "standing",
    "updated",
]
