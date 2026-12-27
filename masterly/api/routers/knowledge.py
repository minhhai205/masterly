"""Knowledge bases: create and list them, upload, organise and delete documents.

Refusals carry a code in ``detail`` that the page translates.
"""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from masterly.multi_user.context import get_current_user
from masterly.services.attachments.store import max_upload_bytes
from masterly.services.knowledge.concepts import get_concept_reader
from masterly.services.knowledge.processing import (
    current_embedding,
    get_document_queue,
    store_for,
)
from masterly.services.knowledge.store import (
    BaseRecord,
    DocumentRecord,
    KnowledgeError,
    KnowledgeStore,
)
from masterly.services.learning_paths.paths import PathStore

router = APIRouter()

MAX_FILES = 20
_STATUS = {
    "too_large": 413,
    "unsupported": 415,
    "name_taken": 409,
    "folder_taken": 409,
    "needs_reprocess": 409,
    "not_failed": 409,
    "embedding_not_set": 409,
}
# Opened in the page rather than downloaded; served so that nothing in them runs.
_PREVIEW = {
    "pdf": "application/pdf",
    "txt": "text/plain",
    "md": "text/plain",
    "markdown": "text/plain",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}


class CreateBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    workspace_id: str | None = Field(default=None, max_length=64)


class FolderPath(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1000)


class MoveFolder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1000)
    into: str = Field(default="", max_length=1000)


class MoveDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    folder: str = Field(default="", max_length=1000)


def _store() -> KnowledgeStore:
    return store_for(get_current_user())


def _refused(exc: KnowledgeError) -> HTTPException:
    return HTTPException(status_code=_STATUS.get(exc.code, 422), detail=exc.code)


def _current_model() -> str | None:
    embedding = current_embedding()
    return embedding[0] if embedding else None


def _base_out(base: BaseRecord, current: str | None) -> dict:
    return {
        **base.to_dict(),
        # Chunks of another embedding model than the group's: search cannot
        # compare them until the base is processed again.
        "needs_reprocess": bool(base.embedding_model and current and base.embedding_model != current),
    }


def _stop(document_id: str) -> None:
    """Nothing works on a document that is going away."""
    get_document_queue().cancel(document_id)
    get_concept_reader().cancel(document_id)


async def _own_base(store: KnowledgeStore, base_id: str) -> BaseRecord:
    base = await store.get_base(base_id)
    if base is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return base


async def _own_document(store: KnowledgeStore, base_id: str, document_id: str) -> DocumentRecord:
    document = await store.get_document(document_id)
    if document is None or document.library_id != base_id:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.get("")
async def list_bases(workspace_id: str | None = None):
    """The workspace's document libraries."""
    try:
        bases = await _store().list_bases(workspace_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Workspace not found") from exc
    current = _current_model()
    return {
        "bases": [_base_out(base, current) for base in bases],
        "embedding_ready": current is not None,
    }


@router.post("", status_code=201)
async def create_base(body: CreateBase):
    try:
        base = await _store().create_base(body.name, body.workspace_id)
    except KnowledgeError as exc:
        raise _refused(exc) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Workspace not found") from exc
    return _base_out(base, _current_model())


@router.get("/{base_id}")
async def get_base(base_id: str):
    """One base with its documents, for the page to show and to poll while processing."""
    store = _store()
    base = await _own_base(store, base_id)
    documents = await store.list_documents(base_id) or []
    # Named on the page before a document is deleted: a path loses its sources with it.
    used_by = await PathStore(store.account_id).paths_using([document.id for document in documents])
    current = _current_model()
    return {
        "base": _base_out(base, current),
        "documents": [
            {**document.to_dict(), "used_by": used_by.get(document.id, [])}
            for document in documents
        ],
        "embedding_ready": current is not None,
    }


@router.delete("/{base_id}")
async def delete_base(base_id: str):
    try:
        gone = await _store().delete_base(base_id)
    except KnowledgeError as exc:
        raise _refused(exc) from exc
    if gone is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    for document in gone:
        _stop(document.id)
    return {"deleted": True}


@router.post("/{base_id}/reprocess")
async def reprocess(base_id: str):
    """Process every document again with the group's current embedding model."""
    store = _store()
    await _own_base(store, base_id)
    current = _current_model()
    if current is None:
        raise HTTPException(status_code=409, detail="embedding_not_set")
    await store.set_embedding_model(base_id, current)
    user = get_current_user()
    queue = get_document_queue()
    for document in await store.list_documents(base_id) or []:
        queue.schedule(document.id, user)
    return {"reprocessing": True}


@router.post("/{base_id}/folders")
async def add_folder(base_id: str, body: FolderPath):
    try:
        base = await _store().add_folder(base_id, body.path)
    except KnowledgeError as exc:
        raise _refused(exc) from exc
    if base is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return _base_out(base, _current_model())


@router.post("/{base_id}/folders/move")
async def move_folder(base_id: str, body: MoveFolder):
    try:
        base = await _store().move_folder(base_id, body.path, body.into)
    except KnowledgeError as exc:
        raise _refused(exc) from exc
    if base is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return _base_out(base, _current_model())


@router.post("/{base_id}/documents", status_code=201)
async def upload(
    base_id: str,
    files: list[UploadFile] = File(...),
    folder: str = Form(""),
    paths: list[str] | None = Form(None),
):
    """Keep the files and process them in the background.

    *paths*, when given, is each file's path inside a picked folder, so the
    folder's structure is kept under *folder*. Each file is taken or refused
    on its own; the refused come back with their code. Without an embedding
    model nothing could be processed, so nothing is taken.
    """
    store = _store()
    base = await _own_base(store, base_id)
    current = _current_model()
    if current is None:
        raise HTTPException(status_code=409, detail="embedding_not_set")
    if base.embedding_model and base.embedding_model != current:
        raise HTTPException(status_code=409, detail="needs_reprocess")
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=413, detail="too_many_files")
    if paths is not None and len(paths) != len(files):
        raise HTTPException(status_code=422, detail="paths")

    user = get_current_user()
    queue = get_document_queue()
    added, refused = [], []
    for index, upload_file in enumerate(files):
        name = upload_file.filename or ""
        where = folder
        if paths is not None:
            parts = paths[index].replace("\\", "/").strip("/").split("/")
            name = parts[-1] or name
            where = "/".join([folder, *parts[:-1]])
        data = await upload_file.read(max_upload_bytes() + 1)
        try:
            result = await store.add_document(base_id, name, data, where)
        except KnowledgeError as exc:
            refused.append({"name": name, "code": exc.code})
            continue
        if result is None:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        document, replaced = result
        if replaced is not None:
            _stop(replaced.id)
        queue.schedule(document.id, user)
        added.append(document.to_dict())
    return {"documents": added, "refused": refused}


@router.get("/{base_id}/documents/{document_id}/file")
async def download(base_id: str, document_id: str, preview: bool = False):
    """The original; with *preview*, a PDF or text opens in the page instead."""
    store = _store()
    document = await _own_document(store, base_id, document_id)
    data = await store.read_original(document)
    if data is None:
        raise HTTPException(status_code=404, detail="File not found")
    inline = preview and document.ext in _PREVIEW
    media = _PREVIEW[document.ext] if inline else document.mime
    if media.startswith("text/"):
        media += "; charset=utf-8"
    headers = {
        "Content-Disposition": (
            f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(document.file_name)}"
        ),
        "Cache-Control": "private, max-age=3600",
        "X-Content-Type-Options": "nosniff",
    }
    if not inline or document.ext != "pdf":
        headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return Response(content=data, media_type=media, headers=headers)


@router.post("/{base_id}/documents/{document_id}/move")
async def move_document(base_id: str, document_id: str, body: MoveDocument):
    store = _store()
    await _own_document(store, base_id, document_id)
    try:
        document = await store.move_document(document_id, body.folder)
    except KnowledgeError as exc:
        raise _refused(exc) from exc
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document.to_dict()


@router.post("/{base_id}/documents/{document_id}/retry")
async def retry(base_id: str, document_id: str):
    store = _store()
    base = await _own_base(store, base_id)
    await _own_document(store, base_id, document_id)
    current = _current_model()
    if base.embedding_model and current and base.embedding_model != current:
        raise HTTPException(status_code=409, detail="needs_reprocess")
    try:
        document = await store.retry(document_id)
    except KnowledgeError as exc:
        raise _refused(exc) from exc
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    get_document_queue().schedule(document.id, get_current_user())
    return document.to_dict()


@router.get("/{base_id}/documents/{document_id}/concepts")
async def list_concepts(base_id: str, document_id: str):
    """The document's sections with the concepts found in each."""
    store = _store()
    document = await _own_document(store, base_id, document_id)
    return {
        "document": document.to_dict(),
        "sections": [section.to_dict() for section in await store.sections(document_id)],
    }


@router.post("/{base_id}/documents/{document_id}/concepts", status_code=202)
async def find_concepts(base_id: str, document_id: str):
    """Read the sections not read yet, or that failed, for the concepts they teach."""
    store = _store()
    document = await _own_document(store, base_id, document_id)
    if document.status != "ready":
        raise HTTPException(status_code=409, detail="not_ready")
    await store.report_concepts(document_id, 0)
    get_concept_reader().start(document_id, get_current_user())
    return {"reading": True}


@router.delete("/{base_id}/documents/{document_id}")
async def delete_document(base_id: str, document_id: str):
    """Delete a document: its chunks go with it, so nothing searches it any more."""
    store = _store()
    await _own_document(store, base_id, document_id)
    _stop(document_id)
    if await store.delete_document(document_id) is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"deleted": True}
