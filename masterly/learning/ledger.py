"""The graded answers of one path, as the grading rules read and write them.

Each :class:`Assessment` is one ``assessments`` row. The store loads every row of
the path into an :class:`AssessmentLedger` under the path's lock, the rules
change the ledger in memory, and the store writes back what changed in the same
transaction. Mistakes still open, mastery and the review schedule are all
computed from these rows.
"""

from __future__ import annotations

import time
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

from masterly.learning.models import LearningEvidence, PendingOption

AssessmentKind = Literal["quiz", "qualitative", "review"]
AssessmentResult = Literal["correct", "incorrect", "partial"]


class Assessment(BaseModel):
    """One graded answer: to a question (``quiz``, ``review``) or of an explanation."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    knowledge_point_id: str
    session_id: str = ""
    turn_id: str = ""
    kind: AssessmentKind = "quiz"
    result: AssessmentResult = "incorrect"
    # The question, as posed (empty for an explanation).
    question_id: str = ""
    module_id: str = ""
    prompt: str = ""
    question_type: str = ""
    options: list[PendingOption] = Field(default_factory=list)
    expected_answer: str = ""
    explanation: str = ""
    difficulty: str = ""
    #: The learner's answer, or for an explanation the tutor's account of it.
    user_answer: str = ""
    # How it was graded.
    quality: float = 0.0
    #: Answers on this point so far, this one included.
    attempt_count: int = 1
    error_type: str = ""
    #: Taken back: the question was wrong. Kept for the record, counted nowhere.
    voided: bool = False
    void_reason: str = ""
    corrected: bool = False
    created_at: float = Field(default_factory=time.time)

    @property
    def is_correct(self) -> bool:
        return self.result == "correct"

    @property
    def graded_by_question(self) -> bool:
        return self.kind in ("quiz", "review")

    def evidence(self) -> LearningEvidence:
        return LearningEvidence(
            evidence_id=self.id,
            question_id=self.question_id,
            knowledge_point_id=self.knowledge_point_id,
            timestamp=self.created_at,
            assessment_type=self.kind,
            result=self.result,
            quality=self.quality,
            attempt_count=self.attempt_count,
            session_id=self.session_id,
            turn_id=self.turn_id,
        )


class AssessmentLedger:
    """The rows of one path, in the order they were recorded."""

    def __init__(self, rows: list[Assessment] | None = None) -> None:
        self._rows: list[Assessment] = list(rows or [])
        self._loaded: dict[str, dict] = {row.id: row.model_dump() for row in self._rows}

    def rows(self) -> list[Assessment]:
        return list(self._rows)

    def find(self, assessment_id: str) -> Assessment | None:
        return next((row for row in self._rows if row.id == assessment_id), None)

    def for_point(self, kp_id: str) -> list[Assessment]:
        return [row for row in self._rows if row.knowledge_point_id == kp_id]

    def for_question(self, question_id: str) -> list[Assessment]:
        if not question_id:
            return []
        return [row for row in self._rows if row.question_id == question_id]

    def add(self, row: Assessment) -> Assessment:
        self._rows.append(row)
        return row

    def remove_points(self, kp_ids: set[str]) -> None:
        self._rows = [row for row in self._rows if row.knowledge_point_id not in kp_ids]

    # -- what the rules read --------------------------------------------------

    def counted(self, kp_id: str) -> list[Assessment]:
        """The rows of *kp_id* that count: not taken back."""
        return [row for row in self.for_point(kp_id) if not row.voided]

    def answers(self, kp_id: str) -> list[Assessment]:
        """The counted answers to questions on *kp_id*."""
        return [row for row in self.counted(kp_id) if row.graded_by_question]

    def evidence(self, kp_id: str) -> list[LearningEvidence]:
        return [row.evidence() for row in self.counted(kp_id)]

    def question_open(self, question_id: str) -> bool:
        """Whether the last counted answer to *question_id* was wrong."""
        answered = [row for row in self.for_question(question_id) if not row.voided]
        return bool(answered) and not answered[-1].is_correct

    def open_mistakes(self) -> list[Assessment]:
        """The last wrong answer of every question not yet answered right."""
        latest: dict[str, Assessment] = {}
        for row in self._rows:
            if row.voided or not row.graded_by_question or not row.question_id:
                continue
            latest[row.question_id] = row
        return [row for row in latest.values() if not row.is_correct]

    def error_kp_ids(self) -> set[str]:
        return {row.knowledge_point_id for row in self.open_mistakes()}

    # -- what the store writes back ------------------------------------------

    def changes(self) -> tuple[list[Assessment], list[Assessment], list[str]]:
        """``(added, changed, removed ids)`` since the ledger was loaded."""
        current = {row.id for row in self._rows}
        added = [row for row in self._rows if row.id not in self._loaded]
        changed = [
            row
            for row in self._rows
            if row.id in self._loaded and row.model_dump() != self._loaded[row.id]
        ]
        removed = [row_id for row_id in self._loaded if row_id not in current]
        return added, changed, removed


__all__ = ["Assessment", "AssessmentKind", "AssessmentLedger", "AssessmentResult"]
