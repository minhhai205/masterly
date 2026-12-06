"""Notes: write, find and organise the learner's Markdown notes in folders.

Refusals carry a code in ``detail`` that the page translates.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
import json
import logging
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from masterly.multi_user.context import get_current_user
from masterly.services.attachments import AttachmentError, get_attachment_store
from masterly.services.notes import editing
from masterly.services.notes.chat import note_name
from masterly.services.notes.store import MAX_CONTENT, MAX_TITLE, NoteError, NoteStore

logger = logging.getLogger(__name__)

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


class SelectionEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_text: str = Field(max_length=editing.MAX_SELECTION)
    instruction: str = Field(default="", max_length=editing.MAX_INSTRUCTION)
    mode: editing.Mode = "rewrite"
    tools: list[editing.Source] = Field(default_factory=list, max_length=2)
    knowledge_base_id: str | None = Field(default=None, max_length=64)


class TextEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=editing.MAX_TEXT)
    instruction: str = Field(max_length=editing.MAX_INSTRUCTION)
    action: Literal["rewrite", "shorten", "expand"] = "rewrite"
    source: editing.Source | None = None
    knowledge_base_id: str | None = Field(default=None, max_length=64)


class AutoMark(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=editing.MAX_TEXT)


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


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/ai/edit-selection")
async def edit_selection(body: SelectionEdit):
    """Edit a selection, streamed: each step as ``stream``, then ``result`` or ``error``."""
    user = get_current_user()
    steps = editing.edit_selection(
        user, body.selected_text, body.instruction, body.mode, body.tools, body.knowledge_base_id
    )
    # The first step comes before the response starts, so a refused request
    # is an ordinary 422 rather than an error inside the stream.
    first: editing.EditEvent | str | Exception
    try:
        first = await anext(steps)
    except editing.EditRefused as exc:
        raise HTTPException(status_code=422, detail=exc.code) from exc
    except Exception as exc:
        first = exc

    async def events() -> AsyncIterator[str]:
        step = first
        try:
            while True:
                if isinstance(step, Exception):
                    raise step
                if isinstance(step, str):
                    yield _sse("result", {"edited_text": step})
                    return
                yield _sse("stream", step.to_dict())
                step = await anext(steps)
        except StopAsyncIteration:
            yield _sse("error", {"detail": "failed"})
        except Exception as exc:
            logger.warning("Editing a note selection failed: %s", type(exc).__name__)
            yield _sse("error", {"detail": "failed"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/ai/edit")
async def edit_text(body: TextEdit):
    """Edit a whole note as the instruction asks."""
    try:
        edited = await editing.edit_text(
            get_current_user(),
            body.text,
            body.instruction,
            body.action,
            body.source,
            body.knowledge_base_id,
        )
    except editing.EditRefused as exc:
        raise HTTPException(status_code=422, detail=exc.code) from exc
    except Exception as exc:
        logger.warning("Editing a note failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="failed") from exc
    return {"edited_text": edited}


@router.post("/ai/automark")
async def automark(body: AutoMark):
    """Mark the key terms and statements of a note."""
    try:
        marked = await editing.auto_mark(body.text)
    except editing.EditRefused as exc:
        raise HTTPException(status_code=422, detail=exc.code) from exc
    except Exception as exc:
        logger.warning("Marking a note failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="failed") from exc
    return {"marked_text": marked}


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


@router.post("/{note_id}/attachment", status_code=201)
async def attach_note(note_id: str):
    """A copy of the note as it is now, to attach to a question as a Markdown file."""
    note = await _store().get(note_id)
    if note is None:
        raise _NOT_FOUND
    content = note.content or ""
    if not content.strip():
        raise HTTPException(status_code=422, detail="empty")
    name = note_name(note.title, note.heading).replace("/", "-").replace("\\", "-")
    try:
        record = await get_attachment_store().add_file(f"{name}.md", content.encode())
    except AttachmentError as exc:
        raise HTTPException(status_code=422, detail=exc.code) from exc
    return record.to_dict()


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
