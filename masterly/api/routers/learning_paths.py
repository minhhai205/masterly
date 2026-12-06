"""Learning paths: list, create, open, rename and delete.

The outline itself is designed with the tutor in the path's conversations.
"""

from __future__ import annotations

from typing import Any, Literal
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from masterly.learning import policy
from masterly.learning.assessing import (
    point_report,
    reset_progress,
    review_plan,
    set_desired_retention,
)
from masterly.learning.ledger import AssessmentLedger
from masterly.learning.scheduler import MAX_DESIRED_RETENTION, MIN_DESIRED_RETENTION
from masterly.learning.edits import rename
from masterly.learning.models import PathState, TopicSource, TopicSourceKind
from masterly.learning.naming import provisional_name, suggest_path_name
from masterly.services.attachments import AttachmentRecord, get_attachment_store
from masterly.services.attachments.cleanup import discard_unused
from masterly.services.learning_paths import (
    PathAnswering,
    PathNotFound,
    PathRecord,
    get_path_store,
)
from masterly.services.session.store import get_session_store


router = APIRouter()

# Kept by the path alone: an upload made for it, or a copy of a conversation.
_OWN_KINDS = (TopicSourceKind.FILE, TopicSourceKind.CHAT)


class SourceChoice(BaseModel):
    """A file uploaded for the path (its attachment id), a knowledge base
    (its id), whole or one ``document`` in it, or one of the learner's notes."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["file", "knowledge_base", "note"]
    id: str = Field(min_length=1, max_length=64)
    document: str = Field(default="", max_length=64)


class CreatePath(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal: str = Field(min_length=1, max_length=2_000)
    emoji: str = Field(default="🧭", max_length=16)
    sources: list[SourceChoice] = Field(default_factory=list, max_length=16)


class RenamePath(BaseModel):
    """An empty name gives the path back its derived name."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="", max_length=200)


class SetMode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["outline", "study"]


class ReviewSettings(BaseModel):
    """The path's recall target; a higher one schedules reviews sooner."""

    model_config = ConfigDict(extra="forbid")

    desired_retention: float = Field(
        ge=MIN_DESIRED_RETENTION, le=MAX_DESIRED_RETENTION, allow_inf_nan=False
    )


def path_payload(record: PathRecord, ledger: AssessmentLedger | None = None) -> dict[str, Any]:
    """A path as the pages show it; *ledger* marks reviews of points with an open mistake."""
    state = record.state
    fallback = provisional_name(record.goal)
    profile = state.learner_profile
    return {
        "id": record.id,
        "name": policy.path_display_name(state, fallback),
        "goal": record.goal,
        "emoji": state.emoji,
        "status": record.status,
        "revision": record.revision,
        "sources": [source.model_dump(mode="json") for source in state.sources],
        "map": policy.map_summary(state, fallback),
        "next": policy.next_objective(state).to_dict(),
        "reviews": review_plan(state, ledger),
        "review_settings": {"desired_retention": state.desired_retention},
        # Null until intake has happened.
        "learner_profile": (
            profile.model_dump(mode="json") if profile and not profile.is_empty() else None
        ),
        "session_count": record.session_count,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


@router.get("")
async def list_paths():
    return {"paths": [path_payload(record) for record in await get_path_store().list_paths()]}


async def _kept_sources(choices: list[SourceChoice]) -> list[TopicSource]:
    """The path's sources in the order chosen.

    A knowledge base or a note is kept by reference: the tutor reads it as it
    is then. A document of a base also chosen whole adds nothing. Refuses with 422 and a
    code in ``detail``.
    """
    store = get_attachment_store()
    sources: list[TopicSource] = []
    whole = {choice.id for choice in choices if choice.kind == "knowledge_base" and not choice.document}
    for choice in choices:
        if choice.kind == "knowledge_base":
            if choice.document and choice.id in whole:
                continue
            source = await _knowledge_source(choice)
        elif choice.kind == "note":
            source = await _note_source(choice)
        else:
            record = await store.get(choice.id)
            if record is None:
                raise HTTPException(status_code=422, detail="attachment_not_found")
            if record.kind != "document":
                raise HTTPException(status_code=422, detail="not_a_document")
            source = _attachment_source(record)
        key = (source.kind, source.source_id, source.metadata.get("document_id"))
        if all((item.kind, item.source_id, item.metadata.get("document_id")) != key for item in sources):
            source.position = len(sources) + 1
            sources.append(source)
    return sources


def _attachment_source(record: AttachmentRecord) -> TopicSource:
    return TopicSource(
        id=f"source_{uuid.uuid4().hex}",
        kind=TopicSourceKind.FILE,
        source_id=record.id,
        label=record.name,
    )


async def _knowledge_source(choice: SourceChoice) -> TopicSource:
    """A knowledge base of the workspace the path is made in, or one document in it."""
    from masterly.multi_user.context import get_current_user
    from masterly.services.knowledge.chat import document_path
    from masterly.services.knowledge.processing import store_for

    store = store_for(get_current_user())
    base = next((item for item in await store.list_bases() if item.id == choice.id), None)
    if base is None:
        raise HTTPException(status_code=422, detail="knowledge_base_not_found")
    metadata: dict[str, Any] = {"knowledge_base": base.name}
    label = base.name
    if choice.document:
        document = await store.get_document(choice.document)
        if document is None or document.knowledge_base_id != base.id:
            raise HTTPException(status_code=422, detail="document_not_found")
        label = document.file_name
        metadata |= {"document_id": document.id, "path": document_path(document)}
    return TopicSource(
        id=f"source_{uuid.uuid4().hex}",
        kind=TopicSourceKind.KNOWLEDGE_BASE,
        source_id=base.id,
        label=label,
        metadata=metadata,
    )


async def _note_source(choice: SourceChoice) -> TopicSource:
    """One of the learner's notes."""
    from masterly.multi_user.context import get_current_user
    from masterly.services.notes.chat import note_name
    from masterly.services.notes.store import NoteStore

    note = await NoteStore(get_current_user().id).get(choice.id)
    if note is None:
        raise HTTPException(status_code=422, detail="note_not_found")
    return TopicSource(
        id=f"source_{uuid.uuid4().hex}",
        kind=TopicSourceKind.NOTE,
        source_id=note.id,
        label=note_name(note.title, note.heading),
    )


@router.post("", status_code=201)
async def create_path(body: CreatePath):
    """A path with a goal, its materials and no outline yet; the task model names it."""
    goal = body.goal.strip()
    if not goal:
        raise HTTPException(status_code=422, detail="The goal is empty")
    sources = await _kept_sources(body.sources)
    name = await suggest_path_name(
        goal, source_labels=[source.label for source in sources]
    ) or provisional_name(goal)
    goal_source = TopicSource(
        id="source_goal", kind=TopicSourceKind.GOAL, label="Learning goal", excerpt=goal
    )
    state = PathState(
        name=name, emoji=body.emoji.strip() or "🧭", sources=[goal_source, *sources]
    )
    record = await get_path_store().create(goal, state)
    return path_payload(record)


@router.get("/{path_id}")
async def get_path(path_id: str):
    store = get_path_store()
    record = await store.get(path_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Learning path not found")
    return path_payload(record, AssessmentLedger(await store.assessments(path_id)))


@router.get("/{path_id}/points/{kp_id}")
async def get_point(path_id: str, kp_id: str):
    """One knowledge point in full: its gate, every counted answer, its review."""
    store = get_path_store()
    record = await store.get(path_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Learning path not found")
    report = point_report(record.state, AssessmentLedger(await store.assessments(path_id)), kp_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Knowledge point not found")
    return {"revision": record.revision, "point": report}


@router.post("/{path_id}/reset")
async def reset_path(path_id: str):
    """Learn the path again from the start: the outline stays, the progress goes.

    Refused with 409 (``path_busy``) while one of its conversations is being
    answered, since that turn may be grading an answer on it.
    """

    def start_over(state: PathState, ledger: AssessmentLedger) -> AssessmentLedger:
        reset_progress(state, ledger)
        return ledger

    try:
        record, ledger = await get_path_store().assess(path_id, start_over, unless_answering=True)
    except PathNotFound as exc:
        raise HTTPException(status_code=404, detail="Learning path not found") from exc
    except PathAnswering as exc:
        raise HTTPException(status_code=409, detail="path_busy") from exc
    return path_payload(record, ledger)


@router.put("/{path_id}/review-settings")
async def update_review_settings(path_id: str, body: ReviewSettings):
    """Change how much the learner wants to remember; every review is rescheduled."""

    def retarget(state: PathState, ledger: AssessmentLedger) -> AssessmentLedger:
        set_desired_retention(state, ledger, body.desired_retention)
        return ledger

    try:
        record, ledger = await get_path_store().assess(path_id, retarget)
    except PathNotFound as exc:
        raise HTTPException(status_code=404, detail="Learning path not found") from exc
    return path_payload(record, ledger)


@router.patch("/{path_id}")
async def rename_path(path_id: str, body: RenamePath):
    try:
        record, _ = await get_path_store().mutate(path_id, lambda state: rename(state, body.name))
    except PathNotFound as exc:
        raise HTTPException(status_code=404, detail="Learning path not found") from exc
    return path_payload(record)


@router.put("/{path_id}/sessions/{session_id}/mode")
async def set_session_mode(path_id: str, session_id: str, body: SetMode):
    """Change what a conversation of the path is doing, from the learner's buttons.

    The rule is the tutor's ``mastery_mode`` rule, so a refusal (409) reads the
    same whoever asked.
    """
    from masterly.capabilities.learning_path.mode import admission_error

    record = await get_path_store().get(path_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Learning path not found")
    sessions = get_session_store()
    session = await sessions.get_session(session_id)
    if session is None or str(session.get("path_id") or "") != record.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    has_outline = any(module.knowledge_points for module in record.state.modules)
    refusal = admission_error(body.mode, has_outline=has_outline)
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)
    await sessions.update_session_preferences(session_id, {"learning_mode": body.mode})
    return {"session_id": session_id, "mode": body.mode}


@router.delete("/{path_id}")
async def delete_path(path_id: str):
    """The path goes with its conversations and what was kept for it alone.

    Refused while one of its conversations is being answered.
    """
    store = get_path_store()
    record = await store.get(path_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Learning path not found")
    try:
        attached = await store.delete(path_id)
    except PathNotFound as exc:
        raise HTTPException(status_code=404, detail="Learning path not found") from exc
    except PathAnswering as exc:
        raise HTTPException(status_code=409, detail="path_busy") from exc
    own = [
        source.source_id
        for source in record.state.sources
        if source.kind in _OWN_KINDS and source.source_id
    ]
    # Kept for the path or its conversations, unless a question elsewhere came
    # with one too.
    await discard_unused([*own, *attached])
    return {"deleted": True}
