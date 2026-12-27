"""A learning path as it is being studied: its concepts with the questions asked about each.

A turn reads the whole path once, works on it in memory and saves what changed in
one transaction. Every read and write is limited to the account's own paths.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from typing import Any
import uuid

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from masterly.db import get_session_factory
from masterly.db.models import (
    LearningPath,
    PathConcept,
    PathConceptPrerequisite,
    PathPart,
    Question,
    Session,
    Turn,
    Workspace,
)
from masterly.learning.evidence import START, Answer, Standing, standing
from masterly.learning.memory import Memory

# What a concept may be while its part goes on without it.
SETTLED = frozenset({"passed", "mastered", "known", "later"})
REVIEWABLE = frozenset({"passed", "mastered"})


def end_of_day(now: datetime) -> datetime:
    """Reviews go by the day: what falls due later today is due."""
    local = now.astimezone()
    return datetime.combine(local.date() + timedelta(days=1), time.min, tzinfo=local.tzinfo)


def new_id() -> str:
    return str(uuid.uuid4())


@dataclass
class StudyQuestion:
    concept_id: str
    purpose: str
    type: str
    prompt: str
    ideas: list[int]
    answer: str = ""
    explanation: str = ""
    # On a choice: [{"text", "misconception"}], in the order shown.
    options: list[dict[str, str]] = field(default_factory=list)
    quote: str = ""
    page: int | None = None
    status: str = "waiting"
    response: str | None = None
    assisted: bool = False
    result: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)
    review_no: int | None = None
    answered_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    id: str = field(default_factory=new_id)

    @property
    def right(self) -> list[int]:
        """The ideas answered right."""
        graded = self.detail.get("ideas")
        if self.type == "open" and isinstance(graded, list):
            return [item["idea"] for item in graded if item.get("verdict") == "yes"]
        return list(self.ideas) if self.result == "correct" else []

    @property
    def misconceptions(self) -> list[str]:
        return [text for text in self.detail.get("misconceptions") or [] if text]

    def graded(self) -> Answer:
        return Answer(
            id=self.id,
            purpose=self.purpose,
            type=self.type,
            result=self.result or "incorrect",
            ideas=tuple(self.ideas),
            right=frozenset(self.right),
            misconceptions=tuple(self.misconceptions),
            assisted=self.assisted,
            unknown=self.response is None,
            review_no=self.review_no,
        )


@dataclass
class StudyConcept:
    id: str
    part_id: str
    name: str
    status: str
    ideas: list[dict[str, Any]]
    mastery: float = START
    stability: float | None = None
    difficulty: float | None = None
    last_review_at: datetime | None = None
    next_review_at: datetime | None = None
    # What must be known first, and why: [(concept id, reason)].
    requires: list[tuple[str, str]] = field(default_factory=list)
    questions: list[StudyQuestion] = field(default_factory=list)

    @property
    def idea_texts(self) -> list[str]:
        """What to grasp of it; a concept without ideas is its own only one."""
        return [str(idea.get("text") or "") for idea in self.ideas] or [self.name]

    @property
    def answers(self) -> list[Answer]:
        done = [question for question in self.questions if question.status == "done"]
        done.sort(key=lambda question: question.answered_at or question.created_at)
        return [question.graded() for question in done]

    @property
    def standing(self) -> Standing:
        return standing(self.answers, len(self.idea_texts))

    @property
    def waiting(self) -> StudyQuestion | None:
        """The question put to the learner and not answered yet."""
        return next((question for question in self.questions if question.status == "waiting"), None)

    @property
    def memory(self) -> Memory | None:
        if self.stability is None or self.difficulty is None or self.last_review_at is None:
            return None
        return Memory(self.stability, self.difficulty, self.last_review_at)

    def remember(self, memory: Memory) -> None:
        self.stability, self.difficulty = memory.stability, memory.difficulty
        self.last_review_at, self.next_review_at = memory.last_review, memory.due

    def snapshot(self) -> dict[str, Any]:
        """What a graded answer may change, to undo it when the question turns out wrong."""
        return {
            "status": self.status,
            "stability": self.stability,
            "difficulty": self.difficulty,
            "last_review_at": self.last_review_at.isoformat() if self.last_review_at else None,
            "next_review_at": self.next_review_at.isoformat() if self.next_review_at else None,
        }

    def restore(self, before: dict[str, Any]) -> None:
        self.status = before.get("status") or self.status
        self.stability, self.difficulty = before.get("stability"), before.get("difficulty")
        for name in ("last_review_at", "next_review_at"):
            kept = before.get(name)
            setattr(self, name, datetime.fromisoformat(kept) if kept else None)


@dataclass
class StudyPart:
    id: str
    name: str
    objective: str
    status: str
    concepts: list[StudyConcept] = field(default_factory=list)


@dataclass
class StudyPath:
    id: str
    name: str
    goal: str
    prior_knowledge: str
    status: str
    stage: str
    review_reminders: bool
    parts: list[StudyPart] = field(default_factory=list)

    @property
    def concepts(self) -> list[StudyConcept]:
        """In learning order."""
        return [concept for part in self.parts for concept in part.concepts]

    def concept(self, concept_id: str | None) -> StudyConcept | None:
        return next((item for item in self.concepts if item.id == concept_id), None)

    def part(self, part_id: str | None) -> StudyPart | None:
        return next((item for item in self.parts if item.id == part_id), None)

    def question(self, question_id: str | None) -> tuple[StudyConcept, StudyQuestion] | None:
        for concept in self.concepts:
            for question in concept.questions:
                if question.id == question_id:
                    return concept, question
        return None


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


class StudyStore:
    """The paths of one account, for studying."""

    def __init__(self, account_id: str | uuid.UUID) -> None:
        resolved = _uuid(account_id)
        if resolved is None:
            raise ValueError(f"Not an account id: {account_id!r}")
        self.account_id = resolved

    @asynccontextmanager
    async def _db(self) -> AsyncIterator[AsyncSession]:
        async with get_session_factory()() as db, db.begin():
            yield db

    async def _row(self, db: AsyncSession, path_id: Any, *, lock: bool = False) -> LearningPath | None:
        query = select(LearningPath).where(
            LearningPath.id == _uuid(path_id),
            LearningPath.workspace_id.in_(
                select(Workspace.id).where(Workspace.account_id == self.account_id)
            ),
        )
        return await db.scalar(query.with_for_update() if lock else query)

    async def load(self, path_id: str) -> StudyPath | None:
        async with self._db() as db:
            row = await self._row(db, path_id)
            if row is None:
                return None
            parts = [
                StudyPart(str(part.id), part.name, part.objective, part.status)
                for part in await db.scalars(
                    select(PathPart).where(PathPart.path_id == row.id).order_by(PathPart.position)
                )
            ]
            by_part = {part.id: part for part in parts}
            concepts: dict[str, StudyConcept] = {}
            for item in await db.scalars(
                select(PathConcept)
                .where(PathConcept.part_id.in_([_uuid(part.id) for part in parts]))
                .order_by(PathConcept.position)
            ):
                concept = StudyConcept(
                    id=str(item.id),
                    part_id=str(item.part_id),
                    name=item.name,
                    status=item.status,
                    ideas=list(item.ideas or []),
                    mastery=item.mastery,
                    stability=item.stability,
                    difficulty=item.difficulty,
                    last_review_at=item.last_review_at,
                    next_review_at=item.next_review_at,
                )
                concepts[concept.id] = concept
                by_part[concept.part_id].concepts.append(concept)
            ids = [_uuid(concept_id) for concept_id in concepts]
            for need in await db.scalars(
                select(PathConceptPrerequisite).where(PathConceptPrerequisite.concept_id.in_(ids))
            ):
                concepts[str(need.concept_id)].requires.append((str(need.requires_id), need.reason))
            for item in await db.scalars(
                select(Question)
                .where(Question.concept_id.in_(ids))
                .order_by(Question.created_at, Question.id)
            ):
                concepts[str(item.concept_id)].questions.append(
                    StudyQuestion(
                        id=str(item.id),
                        concept_id=str(item.concept_id),
                        purpose=item.purpose,
                        type=item.type,
                        prompt=item.prompt,
                        options=list(item.options or []),
                        explanation=item.explanation,
                        answer=item.answer,
                        ideas=list(item.ideas or []),
                        quote=item.quote,
                        page=item.page,
                        status=item.status,
                        response=item.response,
                        assisted=item.assisted,
                        result=item.result,
                        detail=dict(item.detail or {}),
                        review_no=item.review_no,
                        answered_at=item.answered_at,
                        created_at=item.created_at,
                    )
                )
            return StudyPath(
                id=str(row.id),
                name=row.name,
                goal=row.goal,
                prior_knowledge=row.prior_knowledge,
                status=row.status,
                stage=row.stage,
                review_reminders=row.review_reminders,
                parts=parts,
            )

    async def save(
        self,
        path_id: str,
        *,
        questions: Iterable[StudyQuestion] = (),
        concepts: Iterable[StudyConcept] = (),
        parts: Iterable[StudyPart] = (),
    ) -> bool:
        """Write these as they now are; False when the path is gone. What was
        deleted meanwhile (a part, a concept) is left out."""
        async with self._db() as db:
            row = await self._row(db, path_id, lock=True)
            if row is None:
                return False
            mine = select(PathPart.id).where(PathPart.path_id == row.id)
            there = {
                str(concept_id)
                for concept_id in await db.scalars(
                    select(PathConcept.id).where(PathConcept.part_id.in_(mine))
                )
            }
            for part in parts:
                await db.execute(
                    update(PathPart)
                    .where(PathPart.id == _uuid(part.id), PathPart.path_id == row.id)
                    .values(status=part.status)
                )
            for concept in concepts:
                if concept.id in there:
                    await db.execute(
                        update(PathConcept)
                        .where(PathConcept.id == _uuid(concept.id))
                        .values(
                            status=concept.status,
                            mastery=min(1.0, max(0.0, concept.mastery)),
                            stability=concept.stability,
                            difficulty=concept.difficulty,
                            last_review_at=concept.last_review_at,
                            next_review_at=concept.next_review_at,
                        )
                    )
            for question in questions:
                if question.concept_id not in there:
                    continue
                stored = await db.get(Question, _uuid(question.id))
                if stored is None:
                    stored = Question(
                        id=_uuid(question.id),
                        concept_id=_uuid(question.concept_id),
                        created_at=question.created_at,
                    )
                    db.add(stored)
                for name in (
                    "purpose", "type", "prompt", "explanation", "answer", "ideas", "quote", "page",
                    "status", "response", "assisted", "result", "detail", "review_no", "answered_at",
                ):  # fmt: skip
                    setattr(stored, name, getattr(question, name))
                stored.options = question.options or None
            row.updated_at = func.now()
            return True

    async def overview(self, now: datetime | None = None) -> dict[str, dict[str, int]]:
        """How many concepts of each path under way are passed, and how many are due."""
        limit = end_of_day(now or datetime.now(UTC))
        passed = PathConcept.status.in_(REVIEWABLE)
        async with self._db() as db:
            rows = await db.execute(
                select(
                    LearningPath.id,
                    LearningPath.review_reminders,
                    func.count(PathConcept.id),
                    func.count(PathConcept.id).filter(passed),
                    func.count(PathConcept.id).filter(PathConcept.status == "known"),
                    func.count(PathConcept.id).filter(passed, PathConcept.next_review_at < limit),
                )
                .join(PathPart, PathPart.path_id == LearningPath.id)
                .join(PathConcept, PathConcept.part_id == PathPart.id)
                .join(Workspace, Workspace.id == LearningPath.workspace_id)
                .where(Workspace.account_id == self.account_id, LearningPath.status == "active")
                .group_by(LearningPath.id)
            )
            return {
                str(path_id): {
                    "total": total,
                    "passed": done,
                    "known": known,
                    "due": waiting if reminders else 0,
                }
                for path_id, reminders, total, done, known, waiting in rows.all()
            }

    async def start_over(self, path_id: str) -> bool:
        """Forget every answer and every schedule; the outline stays. False when the
        path is gone or one of its conversations is being answered."""
        from masterly.services.session.store import ACTIVE_TURN_STATUSES

        async with self._db() as db:
            row = await self._row(db, path_id, lock=True)
            if row is None or await db.scalar(
                select(Turn.id)
                .join(Session, Session.id == Turn.session_id)
                .where(Session.path_id == row.id, Turn.status.in_(ACTIVE_TURN_STATUSES))
                .limit(1)
            ):
                return False
            # What each conversation was in the middle of is no longer so.
            for session in await db.scalars(select(Session).where(Session.path_id == row.id)):
                session.preferences = {
                    key: value for key, value in (session.preferences or {}).items() if key != "study"
                }
                flag_modified(session, "updated_at")
            parts = select(PathPart.id).where(PathPart.path_id == row.id)
            concepts = select(PathConcept.id).where(PathConcept.part_id.in_(parts))
            await db.execute(delete(Question).where(Question.concept_id.in_(concepts)))
            await db.execute(
                update(PathConcept)
                .where(PathConcept.part_id.in_(parts))
                .values(
                    # What the learner said they know is asked about again, not taught.
                    status=case(
                        (PathConcept.status.in_(("claimed", "known")), "claimed"), else_="new"
                    ),
                    mastery=START,
                    stability=None,
                    difficulty=None,
                    last_review_at=None,
                    next_review_at=None,
                )
                .execution_options(synchronize_session=False)
            )
            await db.execute(
                update(PathPart).where(PathPart.path_id == row.id).values(status="new")
            )
            row.updated_at = func.now()
            return True

    async def set_reminders(self, path_id: str, on: bool) -> bool:
        async with self._db() as db:
            row = await self._row(db, path_id, lock=True)
            if row is None:
                return False
            row.review_reminders = on
            return True


__all__ = [
    "REVIEWABLE",
    "SETTLED",
    "StudyConcept",
    "StudyPart",
    "StudyPath",
    "StudyQuestion",
    "StudyStore",
    "end_of_day",
]
