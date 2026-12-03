"""How a posed question is put in front of the learner, and how its verdict is shown.

The card is built from the stored question, never restated beside it, so the
two cannot drift apart. It never carries the expected answer or the
explanation; :func:`build_grade_result` releases both once the question is graded.
"""

from __future__ import annotations

from typing import Any

from masterly.learning.ledger import AssessmentLedger
from masterly.learning.models import PendingQuestion
from masterly.learning.pending import public_pending_question

#: Tool-metadata key the posed card travels under.
QUESTION_CARD_KEY = "mastery_question"
#: Tool-metadata key the verdict travels under, so the card that asked can show it.
GRADE_META_KEY = "mastery_grade"


def attempt_number(ledger: AssessmentLedger, knowledge_point_id: str) -> int:
    """Which answer on this point the next one will be, counting from 1."""
    kp_id = str(knowledge_point_id or "")
    return len(ledger.answers(kp_id)) + 1 if kp_id else 1


def build_question_card(
    pending: PendingQuestion, *, objective_name: str = "", attempt: int = 1
) -> dict[str, Any]:
    public = public_pending_question(pending)
    return {
        "question_id": public.question_id,
        "prompt": public.prompt,
        "question_type": public.question_type,
        "objective": {"id": pending.knowledge_point_id, "name": str(objective_name or "")},
        "difficulty": str(pending.difficulty or ""),
        "attempt": max(1, int(attempt)),
        "options": [{"label": option.label, "body": option.body} for option in public.options],
        # A learner who can only tap a letter cannot say "I don't know" or show their work.
        "allow_free_text": True,
    }


def build_grade_result(
    *,
    question_id: str,
    is_correct: bool,
    learner_answer: str,
    correct_label: str,
    choice_options: dict[str, str],
    explanation: str,
) -> dict[str, Any]:
    """What the answered card shows: the verdict, the right option and why."""
    label = str(correct_label or "").strip()
    return {
        "question_id": str(question_id or ""),
        "is_correct": bool(is_correct),
        "learner_answer": str(learner_answer or ""),
        "correct_label": label,
        "correct_body": str(choice_options.get(label) or "") if label else "",
        "explanation": str(explanation or ""),
    }


__all__ = [
    "GRADE_META_KEY",
    "QUESTION_CARD_KEY",
    "attempt_number",
    "build_grade_result",
    "build_question_card",
]
