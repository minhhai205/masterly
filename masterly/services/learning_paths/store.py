"""Learning paths on PostgreSQL: one row of ``learning_paths`` each.

The outline, the learner profile, the sources and the computed mastery are one
JSON document in ``state``; ``revision`` grows with every write. A change reads
the row under a lock, applies itself and writes back in one transaction, so two
changes to one path never overwrite each other. Graded answers are rows of
``assessments``: a change that grades loads them all with the path and saves
both together, and a point that leaves the outline takes its rows with it. Every
read and write is limited to the account's own workspaces.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, TypeVar
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from masterly.db import get_session_factory
from masterly.db.models import Assessment as AssessmentRow
from masterly.db.models import LearningPath, Message, Session, Turn, Workspace
from masterly.learning.ledger import Assessment, AssessmentLedger
from masterly.learning.models import PathState

T = TypeVar("T")


class PathNotFound(LookupError):
    """No such path among the account's own."""


class StaleRevision(RuntimeError):
    """The path changed since the caller read it."""

    def __init__(self, current: int) -> None:
        super().__init__(f"The path is at revision {current}")
        self.current = current


class PathAnswering(RuntimeError):
    """A conversation of the path is being answered; its tutor may change the outline."""

    def __init__(self, session_id: str) -> None:
        super().__init__(f"The path is being answered in {session_id}")
        self.session_id = session_id


@dataclass(frozen=True)
class PathRecord:
    id: str
    workspace_id: str
    goal: str
    status: str
    state: PathState
    revision: int
    created_at: float
    updated_at: float
    session_count: int = 0


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def _epoch(value: datetime | None) -> float:
    return value.timestamp() if value is not None else 0.0


# Fields of a ledger row kept in the ``question`` and ``detail`` columns.
_QUESTION_FIELDS = (
    "question_id",
    "module_id",
    "prompt",
    "question_type",
    "options",
    "expected_answer",
    "explanation",
    "difficulty",
    "user_answer",
)
_DETAIL_FIELDS = (
    "turn_id",
    "quality",
    "attempt_count",
    "error_type",
    "voided",
    "void_reason",
    "corrected",
)


def _point_ids(state: PathState) -> set[str]:
    return {kp.id for module in state.modules for kp in module.knowledge_points}


def _from_row(row: AssessmentRow) -> Assessment:
    return Assessment.model_validate(
        {
            **(row.question or {}),
            **(row.detail or {}),
            "id": row.id.hex,
            "knowledge_point_id": row.knowledge_point_id,
            "session_id": str(row.session_id) if row.session_id else "",
            "kind": row.kind,
            "result": row.result,
            "created_at": _epoch(row.created_at),
        }
    )


def _columns(entry: Assessment) -> dict[str, Any]:
    data = entry.model_dump(mode="json")
    return {
        "knowledge_point_id": entry.knowledge_point_id,
        "session_id": _uuid(entry.session_id) if entry.session_id else None,
        "kind": entry.kind,
        "result": entry.result,
        "question": {key: data[key] for key in _QUESTION_FIELDS},
        "detail": {key: data[key] for key in _DETAIL_FIELDS},
        "created_at": datetime.fromtimestamp(entry.created_at, tz=UTC),
    }


def _record(row: LearningPath, session_count: int = 0) -> PathRecord:
    return PathRecord(
        id=str(row.id),
        workspace_id=str(row.workspace_id),
        goal=row.goal,
        status=row.status,
        state=PathState.model_validate(row.state or {}),
        revision=row.revision,
        created_at=_epoch(row.created_at),
        updated_at=_epoch(row.updated_at),
        session_count=session_count,
    )


class LearningPathStore:
    """The learning paths of one account."""

    def __init__(self, account_id: str | uuid.UUID) -> None:
        resolved = _uuid(account_id)
        if resolved is None:
            raise ValueError(f"Not an account id: {account_id!r}")
        self.account_id = resolved

    @asynccontextmanager
    async def _db(self) -> AsyncIterator[AsyncSession]:
        async with get_session_factory()() as db, db.begin():
            yield db

    def _mine(self):
        return LearningPath.workspace_id.in_(
            select(Workspace.id).where(Workspace.account_id == self.account_id)
        )

    @staticmethod
    def _session_count():
        return (
            select(func.count(Session.id))
            .where(Session.path_id == LearningPath.id)
            .scalar_subquery()
        )

    async def list_paths(self, *, status: str = "active") -> list[PathRecord]:
        """Most recently changed first."""
        async with self._db() as db:
            rows = await db.execute(
                select(LearningPath, self._session_count())
                .where(self._mine(), LearningPath.status == status)
                .order_by(LearningPath.updated_at.desc())
            )
            return [_record(row, count) for row, count in rows.all()]

    async def get(self, path_id: str) -> PathRecord | None:
        pid = _uuid(path_id)
        if pid is None:
            return None
        async with self._db() as db:
            found = (
                await db.execute(
                    select(LearningPath, self._session_count()).where(
                        LearningPath.id == pid, self._mine()
                    )
                )
            ).first()
            return _record(*found) if found else None

    async def create(
        self,
        goal: str,
        state: PathState,
        *,
        workspace_id: str | None = None,
        path_id: str | None = None,
    ) -> PathRecord:
        """A new path in *workspace_id*, or in the account's default workspace."""
        async with self._db() as db:
            query = select(Workspace.id).where(Workspace.account_id == self.account_id)
            wanted = _uuid(workspace_id) if workspace_id else None
            query = query.where(Workspace.id == wanted) if wanted else query.where(Workspace.is_default)
            workspace = await db.scalar(query)
            if workspace is None:
                raise LookupError("No workspace of this account to hold the path")
            row = LearningPath(
                id=_uuid(path_id) or uuid.uuid4(),
                workspace_id=workspace,
                goal=goal.strip(),
                state=state.model_dump(mode="json"),
                revision=1,
            )
            db.add(row)
            await db.flush()
            await db.refresh(row)
            return _record(row)

    async def mutate(
        self,
        path_id: str,
        change: Callable[[PathState], T],
        *,
        expected_revision: int | None = None,
        unless_answering: bool = False,
    ) -> tuple[PathRecord, T]:
        """Apply *change* to the path's state and save it, under the row's lock.

        *change* may raise to leave the path as it was. With *expected_revision*,
        a path changed since then raises :class:`StaleRevision` instead. With
        *unless_answering*, a path with a turn under way raises
        :class:`PathAnswering`: a turn starts under the same lock, so none can
        begin until this change is saved.
        """
        return await self._locked(
            path_id,
            lambda state, _ledger: change(state),
            expected_revision=expected_revision,
            unless_answering=unless_answering,
            with_assessments=False,
        )

    async def assess(
        self,
        path_id: str,
        change: Callable[[PathState, AssessmentLedger], T],
        *,
        unless_answering: bool = False,
    ) -> tuple[PathRecord, T]:
        """Like :meth:`mutate`, with the path's graded answers to read and change.

        What *change* adds to or changes in the ledger is saved with the state,
        in the same transaction.
        """
        return await self._locked(
            path_id, change, with_assessments=True, unless_answering=unless_answering
        )

    async def assessments(self, path_id: str) -> list[Assessment]:
        """The graded answers of the path, oldest first; empty for a path not found."""
        pid = _uuid(path_id)
        if pid is None:
            return []
        async with self._db() as db:
            owned = await db.scalar(
                select(LearningPath.id).where(LearningPath.id == pid, self._mine())
            )
            if owned is None:
                return []
            return [_from_row(row) for row in await self._load_rows(db, pid)]

    @staticmethod
    async def _load_rows(db: AsyncSession, pid: uuid.UUID) -> list[AssessmentRow]:
        rows = await db.scalars(
            select(AssessmentRow)
            .where(AssessmentRow.path_id == pid)
            .order_by(AssessmentRow.created_at, AssessmentRow.id)
        )
        return list(rows)

    async def _locked(
        self,
        path_id: str,
        change: Callable[[PathState, AssessmentLedger], T],
        *,
        expected_revision: int | None = None,
        unless_answering: bool = False,
        with_assessments: bool,
    ) -> tuple[PathRecord, T]:
        pid = _uuid(path_id)
        async with self._db() as db:
            row = (
                await db.scalar(
                    select(LearningPath)
                    .where(LearningPath.id == pid, self._mine())
                    .with_for_update()
                )
                if pid
                else None
            )
            if row is None:
                raise PathNotFound(path_id)
            if expected_revision is not None and row.revision != expected_revision:
                raise StaleRevision(row.revision)
            if unless_answering:
                from masterly.services.session.store import ACTIVE_TURN_STATUSES

                busy = await db.scalar(
                    select(Turn.session_id)
                    .join(Session, Session.id == Turn.session_id)
                    .where(Session.path_id == row.id, Turn.status.in_(ACTIVE_TURN_STATUSES))
                    .limit(1)
                )
                if busy is not None:
                    raise PathAnswering(str(busy))
            state = PathState.model_validate(row.state or {})
            points_before = _point_ids(state)
            ledger = AssessmentLedger(
                [_from_row(item) for item in await self._load_rows(db, row.id)]
                if with_assessments
                else []
            )
            outcome = change(state, ledger)
            await self._save_ledger(db, row.id, ledger)
            gone = points_before - _point_ids(state)
            if gone:
                await db.execute(
                    delete(AssessmentRow).where(
                        AssessmentRow.path_id == row.id,
                        AssessmentRow.knowledge_point_id.in_(gone),
                    )
                )
            row.state = state.model_dump(mode="json")
            row.revision += 1
            await db.flush()
            await db.refresh(row)
            count = await db.scalar(
                select(func.count(Session.id)).where(Session.path_id == row.id)
            )
            return _record(row, count or 0), outcome

    @staticmethod
    async def _save_ledger(
        db: AsyncSession, pid: uuid.UUID, ledger: AssessmentLedger
    ) -> None:
        added, changed, removed = ledger.changes()
        for entry in added:
            db.add(AssessmentRow(id=uuid.UUID(entry.id), path_id=pid, **_columns(entry)))
        for entry in changed:
            found = await db.get(AssessmentRow, uuid.UUID(entry.id))
            if found is not None and found.path_id == pid:
                for key, value in _columns(entry).items():
                    setattr(found, key, value)
        if removed:
            await db.execute(
                delete(AssessmentRow).where(
                    AssessmentRow.path_id == pid,
                    AssessmentRow.id.in_([uuid.UUID(item) for item in removed]),
                )
            )

    async def delete(self, path_id: str) -> list[str]:
        """Remove the path with its conversations and everything in them.

        Refused with ``PathAnswering`` while one of them is being answered: the
        row lock is the one a turn takes to start, so none can start meanwhile.
        Returns the attachments their questions came with, for the caller to
        discard those nothing else uses. ``PathNotFound`` if it is not the
        account's.
        """
        from masterly.services.session.store import ACTIVE_TURN_STATUSES

        pid = _uuid(path_id)
        async with self._db() as db:
            found = (
                await db.scalar(
                    select(LearningPath.id)
                    .where(LearningPath.id == pid, self._mine())
                    .with_for_update()
                )
                if pid
                else None
            )
            if found is None:
                raise PathNotFound(path_id)
            busy = await db.scalar(
                select(Turn.session_id)
                .join(Session, Session.id == Turn.session_id)
                .where(Session.path_id == pid, Turn.status.in_(ACTIVE_TURN_STATUSES))
                .limit(1)
            )
            if busy is not None:
                raise PathAnswering(str(busy))
            attached = await db.scalars(
                select(Message.extra["attachments"])
                .join(Session, Session.id == Message.session_id)
                .where(Session.path_id == pid, Message.extra.has_key("attachments"))
            )
            attachments = list(
                dict.fromkeys(
                    str(item["id"])
                    for items in attached
                    if isinstance(items, list)
                    for item in items
                    if isinstance(item, dict) and item.get("id")
                )
            )
            await db.execute(delete(Session).where(Session.path_id == pid))
            await db.execute(delete(LearningPath).where(LearningPath.id == pid))
            return attachments


def get_path_store() -> LearningPathStore:
    """The learning paths of the signed-in account."""
    from masterly.multi_user.context import get_current_user

    return LearningPathStore(get_current_user().id)


__all__ = [
    "LearningPathStore",
    "PathAnswering",
    "PathNotFound",
    "PathRecord",
    "StaleRevision",
    "get_path_store",
]
