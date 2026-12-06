"""Notes on PostgreSQL, in folders, limited to the account's own workspaces.

A note is one row of ``notes``. Its folder is a path of names ("a/b"); the
workspace keeps the folder paths of its notes so that an empty folder still
shows. A note's title is "" until the learner names it; until then it is shown
by the first line of its content.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any
import uuid

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from masterly.db import get_session_factory
from masterly.db.models import Note, Session, Workspace
from masterly.services.knowledge.store import KnowledgeError, clean_folder

MAX_TITLE = 200
MAX_CONTENT = 600_000
MAX_FOLDERS = 500
MAX_FOLDER_DEPTH = 5
PREVIEW = 160
# The start of a note read for its shown title and preview in a list.
_HEAD = 2_000


class NoteError(ValueError):
    """A refused change; ``code`` is what the page translates."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class NoteRecord:
    id: str
    workspace_id: str
    session_id: str | None
    folder: str
    title: str
    heading: str
    preview: str
    revision: int
    created_at: float
    updated_at: float
    content: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "workspace_id": self.workspace_id,
            "session_id": self.session_id,
            "folder": self.folder,
            "title": self.title,
            "heading": self.heading,
            "preview": self.preview,
            "revision": self.revision,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        if self.content is not None:
            out["content"] = self.content
        return out


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def _epoch(value: datetime | None) -> float:
    return value.timestamp() if value is not None else 0.0


def folder_path(path: str) -> str:
    """A folder path of plain names joined by "/"; "" is the top."""
    try:
        return clean_folder(path)
    except KnowledgeError as exc:
        raise NoteError(exc.code) from exc


def _ancestors(path: str) -> list[str]:
    parts = path.split("/")
    return ["/".join(parts[: i + 1]) for i in range(len(parts))] if path else []


def derive_title(content: str) -> str:
    """The first heading, or else the first line, of *content*; "" when empty."""
    for raw in (content or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            stripped = line.lstrip("#").strip()
            if stripped:
                return stripped[:120]
            continue
        return line[:120]
    return ""


def build_preview(content: str, limit: int = PREVIEW) -> str:
    cleaned = "  ".join(line.strip() for line in (content or "").splitlines() if line.strip())
    return cleaned if len(cleaned) <= limit else cleaned[:limit].rstrip() + "…"


def _record(row: Note, content: str, *, full: bool) -> NoteRecord:
    return NoteRecord(
        id=str(row.id),
        workspace_id=str(row.workspace_id),
        session_id=str(row.session_id) if row.session_id else None,
        folder=row.folder,
        title=row.title,
        heading=derive_title(content),
        preview=build_preview(content),
        revision=row.revision,
        created_at=_epoch(row.created_at),
        updated_at=_epoch(row.updated_at),
        content=content if full else None,
    )


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _clean_title(title: str) -> str:
    title = " ".join(str(title or "").split())
    if len(title) > MAX_TITLE:
        raise NoteError("title_too_long")
    return title


def _check_content(content: str) -> str:
    if len(content) > MAX_CONTENT:
        raise NoteError("too_long")
    return content


class NoteStore:
    """The notes of one account."""

    def __init__(self, account_id: str | uuid.UUID) -> None:
        resolved = _uuid(account_id)
        if resolved is None:
            raise ValueError(f"Not an account id: {account_id!r}")
        self.account_id = resolved

    @asynccontextmanager
    async def _db(self) -> AsyncIterator[AsyncSession]:
        async with get_session_factory()() as db, db.begin():
            yield db

    def _my_workspaces(self):
        return select(Workspace.id).where(Workspace.account_id == self.account_id)

    async def _workspace(
        self, db: AsyncSession, workspace_id: str | None, *, lock: bool = False
    ) -> Workspace:
        query = select(Workspace).where(Workspace.account_id == self.account_id)
        wanted = _uuid(workspace_id) if workspace_id else None
        if workspace_id and wanted is None:
            raise LookupError("No such workspace")
        query = query.where(Workspace.id == wanted) if wanted else query.where(Workspace.is_default)
        if lock:
            query = query.with_for_update()
        found = await db.scalar(query)
        if found is None:
            raise LookupError("No such workspace")
        return found

    async def _note_row(self, db: AsyncSession, note_id: Any, *, lock: bool = False) -> Note | None:
        nid = _uuid(note_id)
        if nid is None:
            return None
        query = select(Note).where(Note.id == nid, Note.workspace_id.in_(self._my_workspaces()))
        if lock:
            query = query.with_for_update()
        return await db.scalar(query)

    @staticmethod
    def _keep_folder(workspace: Workspace, folder: str) -> None:
        if not folder:
            return
        folders = set(workspace.note_folders or []) | set(_ancestors(folder))
        if len(folders) > MAX_FOLDERS:
            raise NoteError("too_many_folders")
        workspace.note_folders = sorted(folders)

    # --- listing ------------------------------------------------------------

    async def list_notes(
        self, workspace_id: str | None = None, query: str = ""
    ) -> tuple[list[str], list[NoteRecord]]:
        """The workspace's folders and notes, the last changed first.

        With *query*, only the notes whose title or content holds it, each with
        its preview taken around the first place it appears.
        """
        query = " ".join(query.split())
        async with self._db() as db:
            workspace = await self._workspace(db, workspace_id)
            head = func.left(Note.content, _HEAD).label("head")
            statement = (
                select(Note, head)
                .where(Note.workspace_id == workspace.id)
                .order_by(Note.updated_at.desc(), Note.id)
            )
            if query:
                pattern = f"%{_escape_like(query)}%"
                statement = statement.add_columns(Note.content).where(
                    or_(
                        Note.title.ilike(pattern, escape="\\"),
                        Note.content.ilike(pattern, escape="\\"),
                    )
                )
            rows = (await db.execute(statement)).all()
            notes = []
            for row in rows:
                record = _record(row[0], row[1], full=False)
                if query:
                    record = _with_match(record, row[2], query)
                notes.append(record)
            return sorted(workspace.note_folders or []), notes

    async def get(self, note_id: str) -> NoteRecord | None:
        async with self._db() as db:
            row = await self._note_row(db, note_id)
            return _record(row, row.content, full=True) if row else None

    # --- writing ------------------------------------------------------------

    async def create(
        self,
        *,
        title: str = "",
        content: str = "",
        folder: str = "",
        workspace_id: str | None = None,
        session_id: str | None = None,
    ) -> NoteRecord:
        title, content, folder = _clean_title(title), _check_content(content), folder_path(folder)
        async with self._db() as db:
            workspace = await self._workspace(db, workspace_id, lock=bool(folder))
            origin = None
            if session_id:
                origin = await db.scalar(
                    select(Session.id).where(
                        Session.id == _uuid(session_id), Session.workspace_id == workspace.id
                    )
                )
                if origin is None:
                    raise NoteError("no_session")
            self._keep_folder(workspace, folder)
            row = Note(
                workspace_id=workspace.id,
                session_id=origin,
                folder=folder,
                title=title,
                content=content,
            )
            db.add(row)
            await db.flush()
            await db.refresh(row)
            return _record(row, row.content, full=True)

    async def update(
        self,
        note_id: str,
        *,
        title: str | None = None,
        content: str | None = None,
        revision: int | None = None,
    ) -> NoteRecord | None:
        """Change the title, the content or both.

        With *revision*, the change is refused (``changed``) when the note is
        no longer at that revision: someone else wrote it in between.
        """
        if title is not None:
            title = _clean_title(title)
        if content is not None:
            content = _check_content(content)
        async with self._db() as db:
            row = await self._note_row(db, note_id, lock=True)
            if row is None:
                return None
            if revision is not None and row.revision != revision:
                raise NoteError("changed")
            changed = False
            if title is not None and title != row.title:
                row.title, changed = title, True
            if content is not None and content != row.content:
                row.content, changed = content, True
            if changed:
                row.revision += 1
                await db.flush()
                await db.refresh(row)
            return _record(row, row.content, full=True)

    async def move(self, note_id: str, folder: str) -> NoteRecord | None:
        folder = folder_path(folder)
        async with self._db() as db:
            row = await self._note_row(db, note_id, lock=True)
            if row is None:
                return None
            if row.folder != folder:
                workspace = await self._workspace(db, str(row.workspace_id), lock=True)
                self._keep_folder(workspace, folder)
                row.folder = folder
                await db.flush()
                await db.refresh(row)
            return _record(row, row.content, full=True)

    async def delete(self, note_id: str) -> bool:
        async with self._db() as db:
            row = await self._note_row(db, note_id, lock=True)
            if row is None:
                return False
            await db.delete(row)
            return True

    # --- folders ------------------------------------------------------------

    async def add_folder(self, path: str, workspace_id: str | None = None) -> list[str]:
        path = folder_path(path)
        if not path:
            raise NoteError("bad_folder")
        async with self._db() as db:
            workspace = await self._workspace(db, workspace_id, lock=True)
            self._keep_folder(workspace, path)
            return sorted(workspace.note_folders)

    async def move_folder(
        self, path: str, into: str, workspace_id: str | None = None
    ) -> list[str]:
        """Put folder *path*, with all it holds, inside folder *into* ("" = the top)."""
        path, into = folder_path(path), folder_path(into)
        if not path:
            raise NoteError("bad_folder")
        if into == path or into.startswith(path + "/"):
            raise NoteError("into_itself")
        name = path.rsplit("/", 1)[-1]
        return await self._relocate(path, f"{into}/{name}" if into else name, workspace_id, into)

    async def rename_folder(
        self, path: str, name: str, workspace_id: str | None = None
    ) -> list[str]:
        path, name = folder_path(path), folder_path(name)
        if not path or not name or "/" in name:
            raise NoteError("bad_folder")
        parent = path.rsplit("/", 1)[0] if "/" in path else ""
        return await self._relocate(path, f"{parent}/{name}" if parent else name, workspace_id, parent)

    async def _relocate(
        self, path: str, target: str, workspace_id: str | None, parent: str
    ) -> list[str]:
        async with self._db() as db:
            workspace = await self._workspace(db, workspace_id, lock=True)
            folders = set(workspace.note_folders or [])
            if path not in folders:
                raise NoteError("no_folder")
            if target == path:
                return sorted(folders)
            if target in folders:
                raise NoteError("folder_taken")

            def moved(folder: str) -> str:
                if folder == path or folder.startswith(path + "/"):
                    return target + folder[len(path) :]
                return folder

            if any(len(moved(f).split("/")) > MAX_FOLDER_DEPTH for f in folders):
                raise NoteError("bad_folder")
            workspace.note_folders = sorted({moved(f) for f in folders} | set(_ancestors(parent)))
            await db.execute(
                update(Note)
                .where(
                    Note.workspace_id == workspace.id,
                    (Note.folder == path) | Note.folder.startswith(path + "/", autoescape=True),
                )
                .values(folder=func.concat(target, func.substr(Note.folder, len(path) + 1)))
            )
            return sorted(workspace.note_folders)

    async def delete_folder(self, path: str, workspace_id: str | None = None) -> int:
        """Delete folder *path* with its folders and notes; how many notes went."""
        path = folder_path(path)
        if not path:
            raise NoteError("bad_folder")
        async with self._db() as db:
            workspace = await self._workspace(db, workspace_id, lock=True)
            folders = set(workspace.note_folders or [])
            if path not in folders:
                raise NoteError("no_folder")
            inside = (Note.folder == path) | Note.folder.startswith(path + "/", autoescape=True)
            rows = list(
                await db.scalars(select(Note).where(Note.workspace_id == workspace.id, inside))
            )
            for row in rows:
                await db.delete(row)
            workspace.note_folders = sorted(
                f for f in folders if f != path and not f.startswith(path + "/")
            )
            return len(rows)


def _with_match(record: NoteRecord, content: str, query: str) -> NoteRecord:
    """*record* with its preview cut around where *query* first appears in *content*."""
    at = content.lower().find(query.lower())
    if at < 0:
        return record
    start = max(0, at - PREVIEW // 3)
    piece = build_preview(content[start:], PREVIEW)
    return replace(record, preview=("…" if start else "") + piece)
