"""What a learning path holds: its outline, who it is for, and its sources.

The whole of it is ``learning_paths.state``; the goal and the status are columns
of their own. Graded answers live in ``assessments``; the state keeps only what
was computed from them.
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


__all__ = [
    "KnowledgePoint",
    "KnowledgeType",
    "LearnerProfile",
    "LearningModule",
    "PathState",
    "TopicSource",
    "TopicSourceKind",
]
