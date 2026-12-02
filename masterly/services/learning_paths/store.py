"""Learning paths on PostgreSQL: one row of ``learning_paths`` each.

The outline, the learner profile, the sources and the computed mastery are one
JSON document in ``state``; ``revision`` grows with every write. A change reads
the row under a lock, applies itself and writes back in one transaction, so two
changes to one path never overwrite each other. Every read and write is limited
to the account's own workspaces.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, TypeVar
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from masterly.db import get_session_factory
from masterly.db.models import LearningPath, Session, Turn, Workspace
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
            outcome = change(state)
            row.state = state.model_dump(mode="json")
            row.revision += 1
            await db.flush()
            await db.refresh(row)
            count = await db.scalar(
                select(func.count(Session.id)).where(Session.path_id == row.id)
            )
            return _record(row, count or 0), outcome

    async def delete(self, path_id: str) -> bool:
        """Remove the path; its conversations stay, as ordinary conversations."""
        pid = _uuid(path_id)
        if pid is None:
            return False
        async with self._db() as db:
            result = await db.execute(
                delete(LearningPath).where(LearningPath.id == pid, self._mine())
            )
            return bool(result.rowcount)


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
