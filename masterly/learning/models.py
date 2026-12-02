"""What a learning path holds: its outline, who it is for, and its sources.

The whole of it is ``learning_paths.state``; the goal and the status are columns
of their own. Graded answers live in ``assessments``; the state keeps only what
was computed from them (mastery, the review schedule) and the one question still
waiting for an answer.
"""

from __future__ import annotations

from enum import StrEnum
import time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeType(StrEnum):
    """Decides how a knowledge point is checked: by questions or by explanation."""

    MEMORY = "memory"
    CONCEPT = "concept"
    PROCEDURE = "procedure"
    DESIGN = "design"


class ErrorType(StrEnum):
    """Why an answer was wrong. Grading assigns only the coarse two."""

    KNOWLEDGE_STRUCTURAL = "structural"
    UNDERSTANDING_DEVIATION = "deviation"
    APPLICATION_ERROR = "application"
    METACOGNITIVE = "metacognitive"


class KnowledgePoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    type: KnowledgeType
    module_id: str
    # Points to learn first. Not an order: the outline order is the order.
    prerequisite_ids: list[str] = Field(default_factory=list)
    # Sources this point is built from (never the goal itself).
    topic_source_ids: list[str] = Field(default_factory=list)


class LearningModule(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    order: int
    # What the module is for, in one sentence: what the learner can do after it.
    # A revision of the module may only reshape its points within this sentence.
    objective: str = ""
    knowledge_points: list[KnowledgePoint] = Field(default_factory=list)


class TopicSourceKind(StrEnum):
    """What a path can be built from."""

    GOAL = "goal"
    #: A file uploaded for the path; ``source_id`` is its attachment id.
    FILE = "file"
    #: A past conversation, copied when chosen; ``source_id`` is the attachment
    #: id of the copy, ``metadata.session_id`` the conversation.
    CHAT = "chat"
    #: A document library or one document in it; searched, not read whole.
    KNOWLEDGE_BASE = "knowledge_base"
    #: A note the learner wrote.
    NOTE = "note"


class TopicSource(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    kind: TopicSourceKind
    source_id: str = ""
    label: str
    excerpt: str = ""
    position: int = 0
    available: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: float = Field(default_factory=time.time)


class LearnerProfile(BaseModel):
    """What only the learner knows, asked before the outline is designed.

    Free text: "two weeks, an hour each evening" is a better answer than an
    option to pick. Empty means not asked yet.
    """

    model_config = ConfigDict(extra="ignore")

    #: What they can already do: where the outline starts.
    prior_knowledge: str = ""
    #: What "done" means to them.
    target_level: str = ""
    #: How much time they have: sizes the outline.
    time_budget: str = ""
    #: How they want it taught.
    preferences: str = ""
    #: Ask before teaching a new point, or teach first.
    teaching_strategy: Literal["probe_first", "teach_first"] = "probe_first"
    notes: str = ""
    updated_at: float = Field(default_factory=time.time)

    def is_empty(self) -> bool:
        return not any(
            (
                self.prior_knowledge.strip(),
                self.target_level.strip(),
                self.time_budget.strip(),
                self.preferences.strip(),
                self.teaching_strategy != "probe_first",
                self.notes.strip(),
            )
        )


class PendingOption(BaseModel):
    """One choice of a question: the label the learner picks and its text."""

    model_config = ConfigDict(extra="ignore")

    label: str
    body: str


class PendingQuestion(BaseModel):
    """A question posed to the learner.

    The expected answer, the explanation and the difficulty stay on the server:
    grading reads them here, so the model never has to recall them, and the
    learner's card never shows them.
    """

    model_config = ConfigDict(extra="ignore")

    question_id: str
    knowledge_point_id: str
    module_id: str = ""
    prompt: str = ""
    #: ``choice``, ``short`` or ``open``.
    question_type: str = "short"
    expected_answer: str = ""
    options: list[PendingOption] = Field(default_factory=list)
    explanation: str = ""
    difficulty: str = ""
    created_at: float = Field(default_factory=time.time)

    @property
    def choice_map(self) -> dict[str, str]:
        """``{label: body}``, what grading compares on."""
        return {option.label: option.body for option in self.options}


class QuestionStatus(StrEnum):
    #: Posed, the card not shown yet.
    REGISTERED = "registered"
    #: The card is in front of the learner.
    AWAITING_INPUT = "awaiting_input"
    #: The learner replied; grading has not run yet.
    ANSWERED = "answered"


class ActiveQuestion(BaseModel):
    """The one question of the path still waiting to be graded."""

    model_config = ConfigDict(extra="ignore")

    question: PendingQuestion
    status: QuestionStatus = QuestionStatus.REGISTERED
    session_id: str = ""
    turn_id: str = ""
    user_answer: str = ""
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)


class RepetitionState(BaseModel):
    """How well one point is remembered and when to review it."""

    model_config = ConfigDict(extra="ignore")

    interval_index: int = 0
    consecutive_correct: int = 0
    consecutive_wrong: int = 0
    next_review_at: float
    difficulty: float = 0.3
    #: Days until recall falls to ``exp(-1)``.
    stability: float = 0.0
    retrievability: float = 1.0
    desired_retention: float = 0.9
    review_count: int = 0
    lapse_count: int = 0
    last_review_at: float | None = None
    #: When ``next_review_at`` was last computed.
    last_scheduled_at: float | None = None
    scheduled_after_failure: bool = False


class ReviewTask(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    knowledge_point_id: str
    knowledge_type: KnowledgeType
    due_at: float
    #: 1 for a point with an open mistake, then by knowledge type.
    priority: int
    state: RepetitionState
    forgetting_risk: float = 0.0
    reason: str = ""


class DeferredObjective(BaseModel):
    """A point the learner asked to leave for now; it is not mastered."""

    model_config = ConfigDict(extra="ignore")

    knowledge_point_id: str
    note: str = ""
    created_at: float = Field(default_factory=time.time)


class LearningEvidence(BaseModel):
    """One graded answer as the review schedule reads it.

    Built from an ``assessments`` row each time, never stored on its own.
    """

    model_config = ConfigDict(extra="ignore")

    evidence_id: str = ""
    question_id: str = ""
    knowledge_point_id: str
    timestamp: float = Field(default_factory=time.time)
    assessment_type: Literal["quiz", "qualitative", "review"] = "quiz"
    result: Literal["correct", "incorrect", "partial"] = "incorrect"
    #: 0..1; when absent it is derived from the result.
    quality: float | None = None
    hints_used: int = 0
    attempt_count: int = 1
    session_id: str = ""
    turn_id: str = ""


class PathState(BaseModel):
    """One learning path as ``learning_paths.state`` holds it."""

    model_config = ConfigDict(extra="ignore")

    #: The name shown everywhere; empty means derived (``policy.path_display_name``).
    name: str = ""
    emoji: str = "🧭"
    learner_profile: LearnerProfile | None = None
    sources: list[TopicSource] = Field(default_factory=list)
    modules: list[LearningModule] = Field(default_factory=list)
    #: Recency-weighted accuracy of each graded point (questions).
    mastery_levels: dict[str, float] = Field(default_factory=dict)
    #: Points judged by explanation: passed or not.
    qualitative_mastery: dict[str, bool] = Field(default_factory=dict)
    #: The question waiting for an answer; graded ones are ``assessments`` rows.
    active_question: ActiveQuestion | None = None
    repetition_states: dict[str, RepetitionState] = Field(default_factory=dict)
    #: Every scheduled point, highest forgetting risk first.
    review_queue: list[ReviewTask] = Field(default_factory=list)
    deferred_objectives: dict[str, DeferredObjective] = Field(default_factory=dict)
    #: The recall the review schedule aims for.
    desired_retention: float = Field(default=0.9, ge=0.7, le=0.99, allow_inf_nan=False)


__all__ = [
    "ActiveQuestion",
    "DeferredObjective",
    "ErrorType",
    "KnowledgePoint",
    "KnowledgeType",
    "LearnerProfile",
    "LearningEvidence",
    "LearningModule",
    "PathState",
    "PendingOption",
    "PendingQuestion",
    "QuestionStatus",
    "RepetitionState",
    "ReviewTask",
    "TopicSource",
    "TopicSourceKind",
]
