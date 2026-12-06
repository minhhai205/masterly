"""Notes: write, find and organise the learner's Markdown notes in folders.

Refusals carry a code in ``detail`` that the page translates.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from masterly.multi_user.context import get_current_user
from masterly.services.notes.store import MAX_CONTENT, MAX_TITLE, NoteError, NoteStore

router = APIRouter()

_STATUS = {"changed": 409, "folder_taken": 409, "no_folder": 404}


class NewNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="", max_length=MAX_TITLE * 2)
    content: str = Field(default="", max_length=MAX_CONTENT)
    folder: str = Field(default="", max_length=1000)
    workspace_id: str | None = Field(default=None, max_length=64)
    session_id: str | None = Field(default=None, max_length=64)


class NoteChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=MAX_TITLE * 2)
    content: str | None = Field(default=None, max_length=MAX_CONTENT)
    revision: int | None = None


class MoveNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    folder: str = Field(default="", max_length=1000)


class FolderPath(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1000)
    workspace_id: str | None = Field(default=None, max_length=64)


class MoveFolder(FolderPath):
    into: str = Field(default="", max_length=1000)


class RenameFolder(FolderPath):
    name: str = Field(min_length=1, max_length=200)


def _store() -> NoteStore:
    return NoteStore(get_current_user().id)


def _refused(exc: NoteError) -> HTTPException:
    return HTTPException(status_code=_STATUS.get(exc.code, 422), detail=exc.code)


def _no_workspace(exc: LookupError) -> HTTPException:
    return HTTPException(status_code=404, detail="Workspace not found")


_NOT_FOUND = HTTPException(status_code=404, detail="Note not found")


@router.get("")
async def list_notes(workspace_id: str | None = None, q: str = ""):
    """The folders and notes of the workspace; with *q*, the notes that hold it."""
    try:
        folders, notes = await _store().list_notes(workspace_id, q[:200])
    except LookupError as exc:
        raise _no_workspace(exc) from exc
    return {"folders": folders, "notes": [note.to_dict() for note in notes]}


@router.post("", status_code=201)
async def create_note(body: NewNote):
    try:
        note = await _store().create(
            title=body.title,
            content=body.content,
            folder=body.folder,
            workspace_id=body.workspace_id,
            session_id=body.session_id,
        )
    except NoteError as exc:
        raise _refused(exc) from exc
    except LookupError as exc:
        raise _no_workspace(exc) from exc
    return note.to_dict()


@router.post("/folders")
async def add_folder(body: FolderPath):
    try:
        folders = await _store().add_folder(body.path, body.workspace_id)
    except NoteError as exc:
        raise _refused(exc) from exc
    except LookupError as exc:
        raise _no_workspace(exc) from exc
    return {"folders": folders}


@router.post("/folders/move")
async def move_folder(body: MoveFolder):
    try:
        folders = await _store().move_folder(body.path, body.into, body.workspace_id)
    except NoteError as exc:
        raise _refused(exc) from exc
    except LookupError as exc:
        raise _no_workspace(exc) from exc
    return {"folders": folders}


@router.post("/folders/rename")
async def rename_folder(body: RenameFolder):
    try:
        folders = await _store().rename_folder(body.path, body.name, body.workspace_id)
    except NoteError as exc:
        raise _refused(exc) from exc
    except LookupError as exc:
        raise _no_workspace(exc) from exc
    return {"folders": folders}


@router.post("/folders/delete")
async def delete_folder(body: FolderPath):
    """Delete a folder with everything in it."""
    try:
        deleted = await _store().delete_folder(body.path, body.workspace_id)
    except NoteError as exc:
        raise _refused(exc) from exc
    except LookupError as exc:
        raise _no_workspace(exc) from exc
    return {"deleted": deleted}


@router.get("/{note_id}")
async def get_note(note_id: str):
    note = await _store().get(note_id)
    if note is None:
        raise _NOT_FOUND
    return note.to_dict()


@router.patch("/{note_id}")
async def update_note(note_id: str, body: NoteChange):
    try:
        note = await _store().update(
            note_id, title=body.title, content=body.content, revision=body.revision
        )
    except NoteError as exc:
        raise _refused(exc) from exc
    if note is None:
        raise _NOT_FOUND
    return note.to_dict()


@router.post("/{note_id}/move")
async def move_note(note_id: str, body: MoveNote):
    try:
        note = await _store().move(note_id, body.folder)
    except NoteError as exc:
        raise _refused(exc) from exc
    if note is None:
        raise _NOT_FOUND
    return note.to_dict()


@router.delete("/{note_id}")
async def delete_note(note_id: str):
    if not await _store().delete(note_id):
        raise _NOT_FOUND
    return {"deleted": True}
