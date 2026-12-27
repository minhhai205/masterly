"""Learning paths: create one, follow its building, review and agree to its outline,
and see how far the learner is on it. Studying itself goes on in its conversations.

Refusals carry a code in ``detail`` that the page translates.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from masterly.learning.naming import provisional_name, suggest_path_name
from masterly.multi_user.context import get_current_user
from masterly.services.attachments.store import max_upload_bytes
from masterly.services.knowledge.processing import (
    current_embedding,
    get_document_queue,
    store_for,
)
from masterly.services.knowledge.store import KnowledgeError
from masterly.services.learning_paths.building import get_path_builder, new_library
from masterly.services.learning_paths.paths import ArrangedPart, PathError, PathRecord, PathStore
from masterly.services.study.flow import answered
from masterly.services.study.reviews import progress
from masterly.services.study.store import StudyStore

router = APIRouter()

MAX_DOCUMENTS = 50
MAX_FILES = 20
# Where building begins; the builder moves it on.
FIRST_STAGE = "documents"
_STATUS = {
    "building": 409,
    "approved": 409,
    "changed": 409,
    "empty": 409,
    "embedding_not_set": 409,
    "too_large": 413,
    "unsupported": 415,
}


class CreatePath(BaseModel):
    """*documents* are documents of the account's libraries. With *build* false the
    path waits, for files to be uploaded to it, until it is told to build."""

    model_config = ConfigDict(extra="forbid")

    goal: str = Field(min_length=1, max_length=2_000)
    prior_knowledge: str = Field(default="", max_length=2_000)
    emoji: str = Field(default="🧭", max_length=16)
    documents: list[str] = Field(default_factory=list, max_length=MAX_DOCUMENTS)
    build: bool = True


class RenamePath(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)


class BuildPath(BaseModel):
    """What the learner changed since; *skip_failed* goes on without what could not be read."""

    model_config = ConfigDict(extra="forbid")

    goal: str | None = Field(default=None, min_length=1, max_length=2_000)
    prior_knowledge: str | None = Field(default=None, max_length=2_000)
    skip_failed: bool = False


class PartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    objective: str = Field(default="", max_length=500)
    concepts: list[str] = Field(default_factory=list, max_length=1_000)


class OutlineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int
    parts: list[PartIn] = Field(max_length=200)


class AddConcepts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int
    concepts: list[str] = Field(min_length=1, max_length=1_000)


class Approve(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int


class Reminders(BaseModel):
    model_config = ConfigDict(extra="forbid")

    on: bool


def _store() -> PathStore:
    return PathStore(get_current_user().id)


def _studies() -> StudyStore:
    return StudyStore(get_current_user().id)


def _refused(exc: PathError | KnowledgeError) -> HTTPException:
    return HTTPException(status_code=_STATUS.get(exc.code, 422), detail=exc.code)


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Learning path not found")


async def _own(store: PathStore, path_id: str) -> PathRecord:
    path = await store.get(path_id)
    if path is None:
        raise _not_found()
    return path


async def _detail(store: PathStore, path_id: str) -> dict[str, Any]:
    path = await _own(store, path_id)
    return {
        **path.to_dict(),
        "documents": [item.to_dict() for item in await store.documents(path_id)],
        "outline": await store.outline(path_id),
        "study": await _progress(path_id) if path.status == "active" else None,
    }


async def _progress(path_id: str) -> dict[str, Any] | None:
    studied = await _studies().load(path_id)
    return progress(studied) if studied else None


def _needs_embedding() -> None:
    """Documents cannot be read into a path without an embedding model."""
    if current_embedding() is None:
        raise HTTPException(status_code=409, detail="embedding_not_set")


@router.get("")
async def list_paths():
    paths = await _store().list_paths()
    counts = await _studies().overview()
    return {"paths": [{**path.to_dict(), "study": counts.get(path.id)} for path in paths]}


@router.post("", status_code=201)
async def create_path(body: CreatePath):
    goal = body.goal.strip()
    if not goal:
        raise HTTPException(status_code=422, detail="The goal is empty")
    user = get_current_user()
    store = _store()
    library = store_for(user)
    names = []
    for document_id in dict.fromkeys(body.documents):
        document = await library.get_document(document_id)
        if document is None:
            raise HTTPException(status_code=422, detail="document_not_found")
        names.append(document.file_name)
    if names:
        _needs_embedding()
    name = await suggest_path_name(goal, source_labels=names) or provisional_name(goal)
    path_id = await store.create(
        name=name,
        goal=goal,
        prior_knowledge=body.prior_knowledge.strip(),
        emoji=body.emoji.strip() or "🧭",
    )
    if names:
        await store.add_documents(path_id, body.documents)
    if body.build:
        await store.start_build(path_id, stage=FIRST_STAGE)
        get_path_builder().start(path_id, user)
    return await _detail(store, path_id)


@router.get("/{path_id}")
async def get_path(path_id: str):
    return await _detail(_store(), path_id)


@router.patch("/{path_id}")
async def rename_path(path_id: str, body: RenamePath):
    store = _store()
    name = " ".join(body.name.split())
    if not name:
        raise HTTPException(status_code=422, detail="The name is empty")
    if not await store.rename(path_id, name):
        raise _not_found()
    return await _detail(store, path_id)


@router.delete("/{path_id}")
async def delete_path(path_id: str):
    """The path goes with its outline; its documents stay in their libraries."""
    store = _store()
    await _own(store, path_id)
    get_path_builder().cancel(path_id)
    if not await store.delete(path_id):
        raise _not_found()
    return {"deleted": True}


@router.post("/{path_id}/documents", status_code=201)
async def upload_documents(
    path_id: str, files: list[UploadFile] = File(...), library_id: str = Form("")
):
    """Keep files in a library for the path, a new one unless *library_id* says
    which, and process them. Each is taken or refused on its own."""
    user = get_current_user()
    store = _store()
    path = await _own(store, path_id)
    if path.stage:
        raise HTTPException(status_code=409, detail="building")
    if path.status != "draft":
        raise HTTPException(status_code=409, detail="approved")
    _needs_embedding()
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=413, detail="too_many_files")
    library = store_for(user)
    if library_id and await library.get_base(library_id) is None:
        raise HTTPException(status_code=404, detail="Library not found")
    added, refused = [], []
    for upload in files:
        name = upload.filename or ""
        data = await upload.read(max_upload_bytes() + 1)
        try:
            if not library_id:
                library_id = await new_library(library, path.name, path.workspace_id)
            stored = await library.add_document(library_id, name, data)
        except KnowledgeError as exc:
            refused.append({"name": name, "code": exc.code})
            continue
        if stored is not None:
            document, replaced = stored
            if replaced is not None:
                get_document_queue().cancel(replaced.id)
            get_document_queue().schedule(document.id, user)
            added.append(document.id)
    await store.add_documents(path_id, added)
    return {"library_id": library_id, "documents": added, "refused": refused}


@router.post("/{path_id}/build", status_code=202)
async def build_path(path_id: str, body: BuildPath):
    """Build the path, or build it again: the outline it has is replaced once the
    new one is done."""
    user = get_current_user()
    store = _store()
    path = await _own(store, path_id)
    if path.stage:
        raise HTTPException(status_code=409, detail="building")
    documents = await store.documents(path_id)
    goal = (body.goal or "").strip() or path.goal
    if documents and all(item.source_url for item in documents) and goal != path.goal:
        # Found on the web for the goal it had: look again for the new one.
        await store.forget_documents(path_id)
        documents = []
    if documents:
        _needs_embedding()
    if not body.skip_failed:
        library = store_for(user)
        for item in documents:
            if item.status != "failed":
                continue
            try:
                await library.retry(item.id)
            except KnowledgeError as exc:
                raise _refused(exc) from exc
            get_document_queue().schedule(item.id, user)
    try:
        started = await store.start_build(
            path_id,
            goal=goal,
            prior_knowledge=None if body.prior_knowledge is None else body.prior_knowledge.strip(),
            stage=FIRST_STAGE,
        )
    except PathError as exc:
        raise _refused(exc) from exc
    if not started:
        raise _not_found()
    get_path_builder().start(path_id, user, skip_failed=body.skip_failed)
    return await _detail(store, path_id)


@router.post("/{path_id}/stop")
async def stop_building(path_id: str):
    store = _store()
    path = await _own(store, path_id)
    if path.stage:
        get_path_builder().cancel(path_id)
        await store.fail(path_id, "stopped")
    return await _detail(store, path_id)


@router.put("/{path_id}/outline")
async def arrange_outline(path_id: str, body: OutlineIn):
    """Make the outline of a draft what the learner made of it."""
    store = _store()
    parts = [
        ArrangedPart(part.id, " ".join(part.name.split()), part.objective.strip(), part.concepts)
        for part in body.parts
    ]
    if not all(part.name for part in parts):
        raise HTTPException(status_code=422, detail="bad_outline")
    try:
        if not await store.arrange(path_id, body.revision, parts):
            raise _not_found()
    except PathError as exc:
        raise _refused(exc) from exc
    return await _detail(store, path_id)


@router.post("/{path_id}/concepts")
async def add_concepts(path_id: str, body: AddConcepts):
    """Bring concepts that were left out into the outline, with what they need."""
    store = _store()
    try:
        if not await store.bring_in(path_id, body.revision, body.concepts):
            raise _not_found()
    except PathError as exc:
        raise _refused(exc) from exc
    return await _detail(store, path_id)


@router.post("/{path_id}/approve")
async def approve_path(path_id: str, body: Approve):
    store = _store()
    try:
        language = get_current_user().language
        if not await store.approve(path_id, body.revision, account_language=language):
            raise _not_found()
    except PathError as exc:
        raise _refused(exc) from exc
    return await _detail(store, path_id)


@router.get("/{path_id}/progress")
async def get_progress(path_id: str):
    """Where the learner stands on each concept, and what is due for review."""
    await _own(_store(), path_id)
    return await _progress(path_id)


@router.get("/{path_id}/concepts/{concept_id}/questions")
async def list_questions(path_id: str, concept_id: str):
    """The questions answered on a concept, newest first, as their cards showed them."""
    studied = await _studies().load(path_id)
    concept = studied.concept(concept_id) if studied else None
    if studied is None or concept is None:
        raise _not_found()
    return {"questions": answered(studied, concept)}


@router.put("/{path_id}/reminders")
async def set_reminders(path_id: str, body: Reminders):
    if not await _studies().set_reminders(path_id, body.on):
        raise _not_found()
    return await _progress(path_id)


@router.post("/{path_id}/start-over")
async def start_over(path_id: str):
    """Forget every answer and every review on the path; its outline and its
    conversations stay. Refused while one of them is being answered."""
    path = await _own(_store(), path_id)
    if path.status != "active":
        raise HTTPException(status_code=409, detail="not_approved")
    if not await _studies().start_over(path_id):
        raise HTTPException(status_code=409, detail="answering")
    return await _detail(_store(), path_id)
