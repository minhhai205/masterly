"""Conversations of the signed-in account: list, search, open, rename, archive,
restore, delete.

Every route reads through the account's own store, so an id from another
account answers 404 exactly like an id that never existed.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from masterly.services.session.provider_response_state import (
    redact_private_message_metadata as _redact_provider_state_metadata,
)
from masterly.services.session.search import MAX_SEARCH_QUERY_CHARS
from masterly.services.session.store import ActiveTurnConflict, get_session_store

router = APIRouter()


class OpenNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_id: str | None = Field(default=None, max_length=64)


class RenameSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=100)

MAX_EVENT_PAYLOAD = 1024 * 1024
_TRUNCATION_NOTICE = "\n\n[... content truncated]"
_TRUNCATABLE_EVENT_TYPES = ("tool_result", "observation")


def _redact_private_message_metadata(messages: list[dict[str, Any]]) -> None:
    """Remove provider-only state before session details cross the API."""
    _redact_provider_state_metadata(messages)


def _attach_orphaned_failed_turns(
    messages: list[dict[str, Any]], turns: list[dict[str, Any]]
) -> None:
    """Expose a failed turn beside its saved user row when no reply exists.

    A question without a turn id falls back to the first one written during the
    turn is the safe fallback. A failed preflight with no saved user row is
    deliberately omitted rather than attached to an unrelated question.
    """
    users = [
        (index, message) for index, message in enumerate(messages) if message.get("role") == "user"
    ]
    for turn in turns:
        turn_id = str(turn.get("turn_id") or turn.get("id") or "")
        started = float(turn.get("created_at") or 0)
        finished = float(turn.get("finished_at") or turn.get("updated_at") or 0)
        match = next(
            (
                (index, message)
                for index, message in users
                if str((message.get("metadata") or {}).get("turn_id") or "") == turn_id
            ),
            None,
        )
        if match is None:
            match = next(
                (
                    (index, message)
                    for index, message in users
                    if started <= float(message.get("created_at") or 0) <= finished
                ),
                None,
            )
        if match is None:
            continue
        _, user = match
        # A later retry may have answered this same question. Its real answer
        # wins; showing the earlier failure beside it would tell the learner
        # that the answered question is still broken.
        if any(
            message.get("role") == "assistant"
            and str(message.get("parent_message_id") or "") == str(user.get("id") or "")
            and float(message.get("created_at") or 0) >= started
            for message in messages
        ):
            continue
        metadata = user.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
            user["metadata"] = metadata
        previous = metadata.get("orphaned_failed_turn")
        if isinstance(previous, dict) and float(previous.get("finished_at") or 0) > finished:
            continue
        metadata["orphaned_failed_turn"] = {
            "turn_id": turn_id,
            "error": str(turn.get("error") or ""),
            "failure_code": str(turn.get("failure_code") or ""),
            "retryable": bool(turn.get("retryable")),
            "finished_at": finished,
        }


def _truncate_oversized_events(
    messages: list[dict[str, Any]], limit: int = MAX_EVENT_PAYLOAD
) -> None:
    """Cap oversized ``tool_result``/``observation`` payloads in place.

    The store returns each message's events as a parsed list, so this edits
    that list directly. Only what the page renders is affected.
    """

    def _cap(container: dict[str, Any], field: str) -> bool:
        value = container.get(field)
        if isinstance(value, str) and len(value) > limit:
            container[field] = value[:limit] + _TRUNCATION_NOTICE
            return True
        return False

    for msg in messages:
        events = msg.get("events")
        if not isinstance(events, list):
            continue
        for event in events:
            if not isinstance(event, dict) or event.get("type") not in _TRUNCATABLE_EVENT_TYPES:
                continue
            truncated = _cap(event, "content")
            tool_metadata = (event.get("metadata") or {}).get("tool_metadata")
            if isinstance(tool_metadata, dict):
                for field in ("content", "answer"):
                    truncated = _cap(tool_metadata, field) or truncated
            if truncated:
                event["_truncated"] = True


@router.get("")
async def list_sessions(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    workspace_id: str | None = Query(default=None),
    path_id: str | None = Query(default=None),
):
    """Conversations of a workspace (the default one when not given) outside any
    learning path, newest first; with ``path_id``, those of that path."""
    sessions = await get_session_store().list_sessions(
        limit=limit, offset=offset, workspace_id=workspace_id, path_id=path_id
    )
    return {"sessions": sessions}


@router.get("/search")
async def search_sessions(
    q: str = Query(..., min_length=1, max_length=MAX_SEARCH_QUERY_CHARS),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return await get_session_store().search_sessions(q, limit=limit, offset=offset)


@router.get("/archived")
async def list_archived_sessions(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    workspace_id: str | None = Query(default=None),
):
    """Archived conversations of a workspace, most recently archived first."""
    sessions = await get_session_store().list_archived_sessions(
        limit=limit, offset=offset, workspace_id=workspace_id
    )
    return {"sessions": sessions}


@router.post("/{session_id}/archive")
async def archive_session(session_id: str):
    """Put a conversation away. Refused while it is being answered."""
    try:
        found = await get_session_store().archive_session(session_id)
    except ActiveTurnConflict as exc:
        raise HTTPException(status_code=409, detail="The answer is still being written") from exc
    if not found:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"archived": True}


@router.patch("/{session_id}")
async def rename_session(session_id: str, body: RenameSession):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="The title is empty")
    store = get_session_store()
    if not await store.update_session_title(session_id, title):
        raise HTTPException(status_code=404, detail="Session not found")
    return {"title": title}


@router.put("/{session_id}/note")
async def remember_note(session_id: str, body: OpenNote):
    """The note last opened beside the conversation, opened again with it."""
    from masterly.multi_user.context import get_current_user
    from masterly.services.notes.store import NoteStore

    if body.note_id and await NoteStore(get_current_user().id).get(body.note_id) is None:
        raise HTTPException(status_code=404, detail="Note not found")
    if not await get_session_store().update_session_preferences(
        session_id, {"note_id": body.note_id}, touch=False
    ):
        raise HTTPException(status_code=404, detail="Session not found")
    return {"note_id": body.note_id}


@router.delete("/{session_id}")
async def delete_session(session_id: str):
    """Delete a conversation for good, with the attachments only it used.
    Refused while it is being answered."""
    from masterly.services.attachments.cleanup import discard_unused
    from masterly.services.learning_paths import get_path_store

    try:
        attached = await get_session_store().delete_conversation(session_id)
    except ActiveTurnConflict as exc:
        raise HTTPException(status_code=409, detail="The answer is still being written") from exc
    if attached is None:
        raise HTTPException(status_code=404, detail="Session not found")
    await discard_unused(attached, keep=await get_path_store().source_attachments())
    return {"deleted": True}


@router.post("/{session_id}/restore")
async def restore_session(session_id: str):
    if not await get_session_store().restore_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return {"archived": False}


@router.get("/{session_id}")
async def get_session(session_id: str):
    store = get_session_store()
    session = await store.get_session_with_messages(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    _attach_orphaned_failed_turns(
        session.get("messages", []), await store.list_orphaned_failed_turns(session_id)
    )
    _redact_private_message_metadata(session.get("messages", []))
    _truncate_oversized_events(session.get("messages", []))
    return session


@router.get("/{session_id}/messages/{message_id}/events")
async def get_message_events(
    session_id: str,
    message_id: str,
    after_seq: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=1000),
):
    trace = await get_session_store().get_message_trace(session_id, message_id, after_seq, limit)
    if trace is None:
        raise HTTPException(status_code=404, detail="Message not found")
    return trace
