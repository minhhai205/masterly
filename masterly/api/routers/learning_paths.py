"""Learning paths: list, create, open, rename and delete.

The outline itself is designed with the tutor in the path's conversations.
"""

from __future__ import annotations

import logging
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
from masterly.learning.edits import (
    MAX_ENTRY_NAME_LEN,
    MAX_MODULE_OBJECTIVE_LEN,
    MAX_MODULES,
    OutlineError,
    edit_outline,
    rename,
)
from masterly.learning.models import KnowledgeType, PathState, TopicSource, TopicSourceKind
from masterly.learning.relations import ObjectiveRelationError
from masterly.learning.naming import provisional_name, suggest_path_name
from masterly.services.attachments import AttachmentError, AttachmentRecord, get_attachment_store
from masterly.services.attachments.conversation import ConversationNotFound, copy_conversation
from masterly.services.learning_paths import (
    PathAnswering,
    PathNotFound,
    PathRecord,
    StaleRevision,
    get_path_store,
)
from masterly.services.session.store import get_session_store

logger = logging.getLogger(__name__)

router = APIRouter()

# Kept by the path alone: an upload made for it, a copy of a conversation.
_OWN_KINDS = (TopicSourceKind.FILE, TopicSourceKind.CHAT)


class SourceChoice(BaseModel):
    """A file uploaded for the path (its attachment id), a past conversation, or
    a knowledge base (its id), whole or one ``document`` in it."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["file", "chat", "knowledge_base"]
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


class PointEdit(BaseModel):
    """A knowledge point as edited; a new one has no id, or one the path never had."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default="", max_length=200)
    name: str = Field(max_length=MAX_ENTRY_NAME_LEN)
    type: KnowledgeType = KnowledgeType.CONCEPT
    prerequisite_ids: list[str] = Field(default_factory=list, max_length=50)
    topic_source_ids: list[str] = Field(default_factory=list, max_length=50)


class ModuleEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default="", max_length=200)
    name: str = Field(max_length=MAX_ENTRY_NAME_LEN)
    objective: str = Field(default="", max_length=MAX_MODULE_OBJECTIVE_LEN)
    knowledge_points: list[PointEdit] = Field(default_factory=list, max_length=50)


class SetMode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["outline", "study", "review"]


class ReviewSettings(BaseModel):
    """The path's recall target; a higher one schedules reviews sooner."""

    model_config = ConfigDict(extra="forbid")

    desired_retention: float = Field(
        ge=MIN_DESIRED_RETENTION, le=MAX_DESIRED_RETENTION, allow_inf_nan=False
    )


class EditOutline(BaseModel):
    """The whole outline as the learner left it, and the revision it was read at."""

    model_config = ConfigDict(extra="forbid")

    revision: int = Field(ge=1)
    modules: list[ModuleEdit] = Field(min_length=1, max_length=MAX_MODULES)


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
    """The path's sources in the order chosen; a conversation is copied as it reads now.

    A knowledge base is kept by reference: the tutor searches it as it is then.
    A document of a base also chosen whole adds nothing. Refuses with 422 and a
    code in ``detail``, leaving no copy behind.
    """
    store = get_attachment_store()
    sources: list[TopicSource] = []
    copies: list[AttachmentRecord] = []
    whole = {choice.id for choice in choices if choice.kind == "knowledge_base" and not choice.document}
    try:
        for choice in choices:
            if choice.kind == "knowledge_base":
                if choice.document and choice.id in whole:
                    continue
                source = await _knowledge_source(choice)
            elif choice.kind == "file":
                record = await store.get(choice.id)
                if record is None:
                    raise HTTPException(status_code=422, detail="attachment_not_found")
                if record.kind != "document":
                    raise HTTPException(status_code=422, detail="not_a_document")
                source = _attachment_source(record)
            else:
                try:
                    record = await copy_conversation(choice.id)
                except ConversationNotFound as exc:
                    raise HTTPException(status_code=422, detail="conversation_not_found") from exc
                except AttachmentError as exc:
                    raise HTTPException(status_code=422, detail=exc.code) from exc
                copies.append(record)
                source = _attachment_source(record)
            key = (source.kind, source.source_id, source.metadata.get("document_id"))
            if all((item.kind, item.source_id, item.metadata.get("document_id")) != key for item in sources):
                source.position = len(sources) + 1
                sources.append(source)
    except Exception:
        for copy in copies:
            await store.delete(copy)
        raise
    return sources


def _attachment_source(record: AttachmentRecord) -> TopicSource:
    chat = record.kind == "conversation"
    return TopicSource(
        id=f"source_{uuid.uuid4().hex}",
        kind=TopicSourceKind.CHAT if chat else TopicSourceKind.FILE,
        source_id=record.id,
        label=record.name,
        metadata={"session_id": record.session_id} if chat else {},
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


@router.put("/{path_id}/outline")
async def edit_path_outline(path_id: str, body: EditOutline):
    """Save an outline edited by hand.

    Refused with 409 when the path changed since it was read (``stale``) or one of
    its conversations is being answered (``path_busy``): the tutor may be changing
    the same outline. A point renamed or retyped starts afresh.
    """
    raw = [module.model_dump(mode="json") for module in body.modules]
    try:
        record, _ = await get_path_store().mutate(
            path_id,
            lambda state: edit_outline(state, path_id, raw),
            expected_revision=body.revision,
            unless_answering=True,
        )
    except PathNotFound as exc:
        raise HTTPException(status_code=404, detail="Learning path not found") from exc
    except StaleRevision as exc:
        raise HTTPException(status_code=409, detail="stale") from exc
    except PathAnswering as exc:
        raise HTTPException(status_code=409, detail="path_busy") from exc
    except (OutlineError, ObjectiveRelationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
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
    await _discard_unused([*own, *attached], record.id)
    return {"deleted": True}


async def _discard_unused(ids: list[str], path_id: str) -> None:
    """Attachments kept for a deleted path or its conversations, unless a question
    elsewhere came with one too."""
    attachments = get_attachment_store()
    sessions = get_session_store()
    for attachment_id in dict.fromkeys(ids):
        try:
            kept = await attachments.get(attachment_id)
            if kept is not None and not await sessions.uses_attachment(kept.id):
                await attachments.delete(kept)
        except Exception:
            logger.warning("Could not discard attachment %s of path %s", attachment_id, path_id)
