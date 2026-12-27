"""Document libraries on PostgreSQL, their originals in the file store.

Every read and write is limited to the account's own workspaces. A document is
one row of ``documents`` and, once processed, its sections with the chunks cut
from them, and rows of ``document_images`` (the images the chat model read);
its original and those images sit in the file store under the account's prefix.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
import re
from typing import Any
import unicodedata
import uuid

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from masterly.db import get_session_factory
from masterly.db.models import (
    Chunk,
    Document,
    DocumentConcept,
    DocumentImage,
    DocumentLibrary,
    DocumentSection,
    Workspace,
)
from masterly.services.attachments.store import clean_name, max_upload_bytes
from masterly.storage import FileStorage, get_storage

# What a knowledge base takes, by extension.
DOCUMENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
    "markdown": "text/markdown; charset=utf-8",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}
MAX_NAME = 100
MAX_FOLDER_DEPTH = 5
MAX_FOLDERS = 500
# ``documents.stage`` of a ready document whose sections are being read for concepts.
CONCEPTS_STAGE = "concepts"


class KnowledgeError(ValueError):
    """A refused change; ``code`` is what the page translates."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class BaseRecord:
    id: str
    workspace_id: str
    name: str
    embedding_model: str
    folders: list[str]
    created_at: float
    documents: int = 0
    ready: int = 0
    processing: int = 0
    failed: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workspace_id": self.workspace_id,
            "name": self.name,
            "folders": self.folders,
            "embedding_model": self.embedding_model,
            "created_at": self.created_at,
            "documents": self.documents,
            "ready": self.ready,
            "processing": self.processing,
            "failed": self.failed,
        }


@dataclass(frozen=True)
class StoredImage:
    """An image of a document as kept: ``storage_key`` is "" for a scanned page."""

    kind: str
    page: int | None
    sha256: str
    storage_key: str
    mime: str
    size: int
    text: str


@dataclass(frozen=True)
class NewChunk:
    """A passage to be searched: a run of its section's text, or an image's."""

    content: str
    page_from: int | None = None
    page_to: int | None = None
    # The hash of the image its text was read from.
    image: str = ""


@dataclass(frozen=True)
class NewSection:
    title: str
    content: str
    page_from: int | None
    page_to: int | None
    chunks: list[NewChunk]


@dataclass(frozen=True)
class ConceptRecord:
    """A concept a section teaches or illustrates, with the quote that shows it."""

    id: str
    name: str
    role: str
    ideas: list[dict[str, Any]]
    page: int | None
    quote: str

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass(frozen=True)
class SectionRecord:
    id: str
    document_id: str
    ordinal: int
    title: str
    content: str
    page_from: int | None
    page_to: int | None
    concepts_status: str
    concepts: list[ConceptRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """As the page shows it: its text stays on the server."""
        return {
            "id": self.id,
            "title": self.title,
            "page_from": self.page_from,
            "page_to": self.page_to,
            "status": self.concepts_status,
            "concepts": [concept.to_dict() for concept in self.concepts],
        }


@dataclass(frozen=True)
class DocumentRecord:
    id: str
    library_id: str
    folder: str
    file_name: str
    storage_key: str
    size: int
    status: str
    stage: str
    progress: int
    pages: int
    error: str
    created_at: float
    updated_at: float
    notes: dict[str, int] = field(default_factory=dict)
    source_url: str = ""

    @property
    def ext(self) -> str:
        return extension(self.file_name)

    @property
    def mime(self) -> str:
        return DOCUMENT_TYPES.get(self.ext, "application/octet-stream")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "library_id": self.library_id,
            "folder": self.folder,
            "name": self.file_name,
            "size": self.size,
            "status": self.status,
            "stage": self.stage,
            "progress": self.progress,
            "pages": self.pages,
            "error": self.error,
            "notes": self.notes,
            "source_url": self.source_url,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class ChunkHit:
    """A chunk a search found, with where it comes from."""

    chunk_id: str
    document_id: str
    file_name: str
    content: str
    locator: dict[str, Any]
    score: float


# Keyword ranking (BM25, with the weights its usual implementations default to).
BM25_K1 = 1.5
BM25_B = 0.75
_CANDIDATES = """
    SELECT c.id, s.document_id, d.file_name, c.content, c.page_from, c.page_to,
           i.sha256 AS image, c.{columns}
    FROM chunks c JOIN document_sections s ON s.id = c.section_id
    JOIN documents d ON d.id = s.document_id
    LEFT JOIN document_images i ON i.id = c.image_id
    WHERE d.library_id = :base AND d.status = 'ready'
"""
_BY_MEANING = f"""
    WITH candidates AS ({_CANDIDATES.format(columns="embedding")})
    SELECT id, document_id, file_name, content, page_from, page_to, image,
           1 - (embedding <=> CAST(:vector AS vector)) AS score
    FROM candidates WHERE embedding IS NOT NULL
    ORDER BY embedding <=> CAST(:vector AS vector) LIMIT :limit
"""
# Each query word's weight (idf) is counted over the base's own chunks; a chunk
# scores the sum over the words it holds, damped by how often and against its length.
_BY_WORDS = f"""
    WITH words AS (
        SELECT DISTINCT lexeme FROM unnest(to_tsvector('simple', :query))
    ),
    candidates AS ({_CANDIDATES.format(columns="search_text, c.term_count")}),
    stats AS (
        SELECT count(*) AS total, greatest(avg(term_count), 1) AS average FROM candidates
    ),
    hits AS (
        SELECT c.id, w.lexeme, array_length(w.positions, 1) AS tf, c.term_count
        FROM candidates c, unnest(c.search_text) w
        WHERE w.lexeme IN (SELECT lexeme FROM words)
    ),
    spread AS (SELECT lexeme, count(*) AS df FROM hits GROUP BY lexeme),
    scored AS (
        SELECT hits.id,
               sum(
                   ln(1 + (stats.total - spread.df + 0.5) / (spread.df + 0.5))
                   * hits.tf * ({BM25_K1} + 1)
                   / (hits.tf + {BM25_K1} * (1 - {BM25_B} + {BM25_B} * hits.term_count / stats.average))
               ) AS score
        FROM hits JOIN spread USING (lexeme) CROSS JOIN stats
        GROUP BY hits.id
    )
    SELECT c.id, c.document_id, c.file_name, c.content, c.page_from, c.page_to, c.image,
           scored.score
    FROM scored JOIN candidates c ON c.id = scored.id
    ORDER BY scored.score DESC, c.id LIMIT :limit
"""


def _locator(
    file_name: str, page_from: int | None, page_to: int | None, image: str | None
) -> dict[str, Any]:
    """Where a chunk is: {"page" or "slide", and "…_end" when it runs on, "image"}."""
    kind = "slide" if extension(file_name) == "pptx" else "page"
    where: dict[str, Any] = {}
    if page_from is not None:
        where[kind] = page_from
        if page_to is not None and page_to != page_from:
            where[f"{kind}_end"] = page_to
    if image:
        where["image"] = image
    return where


def _hits(rows) -> list[ChunkHit]:
    return [
        ChunkHit(
            chunk_id=str(row.id),
            document_id=str(row.document_id),
            file_name=row.file_name,
            content=row.content,
            locator=_locator(row.file_name, row.page_from, row.page_to, row.image),
            score=float(row.score or 0.0),
        )
        for row in rows
    ]


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def _epoch(value: datetime | None) -> float:
    return value.timestamp() if value is not None else 0.0


def extension(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def clean_folder(path: str) -> str:
    """A folder path of plain names joined by "/"; "" is the top of the base."""
    parts = []
    for part in unicodedata.normalize("NFC", str(path or "")).replace("\\", "/").split("/"):
        part = re.sub(r"[\x00-\x1f\x7f]", "", part).strip()
        if not part:
            continue
        if part in (".", "..") or len(part) > MAX_NAME:
            raise KnowledgeError("bad_folder")
        parts.append(part)
    if len(parts) > MAX_FOLDER_DEPTH:
        raise KnowledgeError("bad_folder")
    return "/".join(parts)


def _ancestors(path: str) -> list[str]:
    parts = path.split("/")
    return ["/".join(parts[: i + 1]) for i in range(len(parts))] if path else []


def _base(row: DocumentLibrary, counts: tuple[int, int, int, int] = (0, 0, 0, 0)) -> BaseRecord:
    return BaseRecord(
        id=str(row.id),
        workspace_id=str(row.workspace_id),
        name=row.name,
        embedding_model=row.embedding_model,
        folders=sorted(row.folders or []),
        created_at=_epoch(row.created_at),
        documents=counts[0] or 0,
        ready=counts[1] or 0,
        processing=counts[2] or 0,
        failed=counts[3] or 0,
    )


def _document(row: Document) -> DocumentRecord:
    return DocumentRecord(
        id=str(row.id),
        library_id=str(row.library_id),
        folder=row.folder,
        file_name=row.file_name,
        storage_key=row.storage_key,
        size=row.size_bytes,
        status=row.status,
        stage=row.stage,
        progress=row.progress,
        pages=row.pages,
        error=row.error,
        created_at=_epoch(row.created_at),
        updated_at=_epoch(row.updated_at),
        notes=dict(row.notes or {}),
        source_url=row.source_url,
    )


class KnowledgeStore:
    """The knowledge bases of one account."""

    def __init__(
        self,
        group_id: str,
        account_id: str | uuid.UUID,
        *,
        language: str = "vi",
        storage: FileStorage | None = None,
    ) -> None:
        resolved = _uuid(account_id)
        if resolved is None:
            raise ValueError(f"Not an account id: {account_id!r}")
        self.account_id = resolved
        self.language = language
        self._prefix = f"{group_id}/{resolved}/documents"
        self._storage = storage or get_storage()

    @asynccontextmanager
    async def _db(self) -> AsyncIterator[AsyncSession]:
        async with get_session_factory()() as db, db.begin():
            yield db

    def _my_workspaces(self):
        return select(Workspace.id).where(Workspace.account_id == self.account_id)

    def _mine(self):
        return DocumentLibrary.workspace_id.in_(self._my_workspaces())

    async def _workspace(self, db: AsyncSession, workspace_id: str | None) -> uuid.UUID:
        query = self._my_workspaces()
        wanted = _uuid(workspace_id) if workspace_id else None
        query = query.where(Workspace.id == wanted) if wanted else query.where(Workspace.is_default)
        found = await db.scalar(query)
        if found is None:
            raise LookupError("No such workspace")
        return found

    async def _base_row(
        self, db: AsyncSession, base_id: Any, *, lock: bool = False
    ) -> DocumentLibrary | None:
        bid = _uuid(base_id)
        if bid is None:
            return None
        query = select(DocumentLibrary).where(DocumentLibrary.id == bid, self._mine())
        if lock:
            query = query.with_for_update()
        return await db.scalar(query)

    async def _document_row(
        self, db: AsyncSession, document_id: Any, *, lock: bool = False
    ) -> Document | None:
        did = _uuid(document_id)
        if did is None:
            return None
        query = select(Document).where(
            Document.id == did,
            Document.library_id.in_(select(DocumentLibrary.id).where(self._mine())),
        )
        if lock:
            query = query.with_for_update()
        return await db.scalar(query)

    # --- knowledge bases ----------------------------------------------------

    @staticmethod
    def _with_counts():
        counts = (
            select(
                Document.library_id,
                func.count().label("total"),
                func.count().filter(Document.status == "ready").label("ready"),
                func.count().filter(Document.status == "processing").label("processing"),
                func.count().filter(Document.status == "failed").label("failed"),
            )
            .group_by(Document.library_id)
            .subquery()
        )
        return select(
            DocumentLibrary, counts.c.total, counts.c.ready, counts.c.processing, counts.c.failed
        ).outerjoin(counts, counts.c.library_id == DocumentLibrary.id)

    async def list_bases(self, workspace_id: str | None = None) -> list[BaseRecord]:
        """The workspace's knowledge bases, by name."""
        async with self._db() as db:
            workspace = await self._workspace(db, workspace_id)
            rows = await db.execute(
                self._with_counts()
                .where(DocumentLibrary.workspace_id == workspace)
                .order_by(func.lower(DocumentLibrary.name))
            )
            return [_base(row, tuple(rest)) for row, *rest in rows.all()]

    async def get_base(self, base_id: str) -> BaseRecord | None:
        bid = _uuid(base_id)
        if bid is None:
            return None
        async with self._db() as db:
            found = (
                await db.execute(self._with_counts().where(DocumentLibrary.id == bid, self._mine()))
            ).first()
            return _base(found[0], tuple(found[1:])) if found else None

    async def create_base(self, name: str, workspace_id: str | None = None) -> BaseRecord:
        name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", name or "")).strip()
        if not name or len(name) > MAX_NAME:
            raise KnowledgeError("bad_name")
        async with self._db() as db:
            workspace = await self._workspace(db, workspace_id)
            taken = await db.scalar(
                select(DocumentLibrary.id).where(
                    DocumentLibrary.workspace_id == workspace,
                    func.lower(DocumentLibrary.name) == name.lower(),
                )
            )
            if taken is not None:
                raise KnowledgeError("name_taken")
            row = DocumentLibrary(workspace_id=workspace, name=name)
            db.add(row)
            await db.flush()
            await db.refresh(row)
            return _base(row)

    async def delete_base(self, base_id: str) -> list[DocumentRecord] | None:
        """Delete a base; the documents it had, or None if none such."""
        async with self._db() as db:
            row = await self._base_row(db, base_id, lock=True)
            if row is None:
                return None
            documents = (
                await db.scalars(select(Document).where(Document.library_id == row.id))
            ).all()
            gone = [_document(document) for document in documents]
            images = await _image_keys(db, [document.id for document in documents])
            await db.delete(row)
        await self._remove_files(gone, images)
        return gone

    async def set_embedding_model(self, base_id: str, model: str) -> None:
        """Start the base over on *model*: every document waits to be embedded again.

        Sections, their concepts and the chunks' text stay as they are.
        """
        async with self._db() as db:
            row = await self._base_row(db, base_id, lock=True)
            if row is None:
                return
            ids = select(Document.id).where(Document.library_id == row.id)
            sections = select(DocumentSection.id).where(DocumentSection.document_id.in_(ids))
            await db.execute(
                update(Chunk).where(Chunk.section_id.in_(sections)).values(embedding=None)
            )
            await db.execute(
                update(Document)
                .where(Document.library_id == row.id)
                .values(status="processing", stage="", progress=0, error="")
            )
            row.embedding_model = model

    # --- folders ------------------------------------------------------------

    async def add_folder(self, base_id: str, path: str) -> BaseRecord | None:
        path = clean_folder(path)
        if not path:
            raise KnowledgeError("bad_folder")
        async with self._db() as db:
            row = await self._base_row(db, base_id, lock=True)
            if row is None:
                return None
            folders = set(row.folders or [])
            folders.update(_ancestors(path))
            if len(folders) > MAX_FOLDERS:
                raise KnowledgeError("too_many_folders")
            row.folders = sorted(folders)
            return _base(row)

    async def move_folder(self, base_id: str, path: str, into: str) -> BaseRecord | None:
        """Put folder *path*, with all it holds, inside folder *into* ("" = the top)."""
        path, into = clean_folder(path), clean_folder(into)
        if not path:
            raise KnowledgeError("bad_folder")
        if into == path or into.startswith(path + "/"):
            raise KnowledgeError("into_itself")
        async with self._db() as db:
            row = await self._base_row(db, base_id, lock=True)
            if row is None:
                return None
            folders = set(row.folders or [])
            if path not in folders:
                raise KnowledgeError("no_folder")
            name = path.rsplit("/", 1)[-1]
            target = f"{into}/{name}" if into else name
            if target == path:
                return _base(row)
            if target in folders or len(target.split("/")) > MAX_FOLDER_DEPTH:
                raise KnowledgeError("folder_taken")

            def moved(folder: str) -> str:
                if folder == path or folder.startswith(path + "/"):
                    return target + folder[len(path) :]
                return folder

            if any(len(moved(f).split("/")) > MAX_FOLDER_DEPTH for f in folders):
                raise KnowledgeError("bad_folder")
            row.folders = sorted({moved(f) for f in folders} | set(_ancestors(into)))
            await db.execute(
                update(Document)
                .where(
                    Document.library_id == row.id,
                    (Document.folder == path) | Document.folder.startswith(path + "/"),
                )
                .values(folder=func.concat(target, func.substr(Document.folder, len(path) + 1)))
            )
            return _base(row)

    # --- documents ----------------------------------------------------------

    async def list_documents(self, base_id: str) -> list[DocumentRecord] | None:
        async with self._db() as db:
            row = await self._base_row(db, base_id)
            if row is None:
                return None
            documents = await db.scalars(
                select(Document)
                .where(Document.library_id == row.id)
                .order_by(Document.folder, func.lower(Document.file_name))
            )
            return [_document(document) for document in documents]

    async def get_document(self, document_id: str) -> DocumentRecord | None:
        async with self._db() as db:
            row = await self._document_row(db, document_id)
            return _document(row) if row else None

    async def add_document(
        self, base_id: str, name: str, data: bytes, folder: str = "", *, source_url: str = ""
    ) -> tuple[DocumentRecord, DocumentRecord | None] | None:
        """Keep a file in *folder*; it waits to be processed.

        A document of the same name in that folder is replaced: the one it
        replaces comes back second, its file already removed.
        """
        if not data:
            raise KnowledgeError("empty")
        if len(data) > max_upload_bytes():
            raise KnowledgeError("too_large")
        name = clean_name(unicodedata.normalize("NFC", name or ""))
        ext = extension(name)
        if ext not in DOCUMENT_TYPES:
            raise KnowledgeError("unsupported")
        folder = clean_folder(folder)
        document_id = uuid.uuid4()
        key = f"{self._prefix}/{document_id.hex}.{ext}"
        if await self.get_base(base_id) is None:
            return None
        await self._storage.put(key, data, DOCUMENT_TYPES[ext])
        try:
            async with self._db() as db:
                row = await self._base_row(db, base_id, lock=True)
                if row is None:
                    raise LookupError(base_id)
                old = await db.scalar(
                    select(Document).where(
                        Document.library_id == row.id,
                        Document.folder == folder,
                        Document.file_name == name,
                    )
                )
                replaced = _document(old) if old is not None else None
                replaced_images = await _image_keys(db, [old.id]) if old is not None else []
                if old is not None:
                    await db.delete(old)
                    await db.flush()
                if folder:
                    row.folders = sorted(set(row.folders or []) | set(_ancestors(folder)))
                document = Document(
                    id=document_id,
                    library_id=row.id,
                    folder=folder,
                    file_name=name,
                    storage_key=key,
                    size_bytes=len(data),
                    source_url=source_url,
                )
                db.add(document)
                await db.flush()
                await db.refresh(document)
                created = _document(document)
        except BaseException:
            await self._storage.delete(key)
            raise
        if replaced is not None:
            await self._remove_files([replaced], replaced_images)
        return created, replaced

    async def move_document(self, document_id: str, folder: str) -> DocumentRecord | None:
        folder = clean_folder(folder)
        async with self._db() as db:
            row = await self._document_row(db, document_id, lock=True)
            if row is None:
                return None
            if row.folder == folder:
                return _document(row)
            taken = await db.scalar(
                select(Document.id).where(
                    Document.library_id == row.library_id,
                    Document.folder == folder,
                    Document.file_name == row.file_name,
                )
            )
            if taken is not None:
                raise KnowledgeError("name_taken")
            base = await self._base_row(db, row.library_id, lock=True)
            assert base is not None
            if folder:
                base.folders = sorted(set(base.folders or []) | set(_ancestors(folder)))
            row.folder = folder
            await db.flush()
            await db.refresh(row)
            return _document(row)

    async def delete_document(self, document_id: str) -> DocumentRecord | None:
        """Delete a document with its chunks: nothing searches it any more."""
        async with self._db() as db:
            row = await self._document_row(db, document_id, lock=True)
            if row is None:
                return None
            gone = _document(row)
            images = await _image_keys(db, [row.id])
            await db.delete(row)
        await self._remove_files([gone], images)
        return gone

    async def retry(self, document_id: str) -> DocumentRecord | None:
        """Set a failed document to be processed again."""
        async with self._db() as db:
            row = await self._document_row(db, document_id, lock=True)
            if row is None:
                return None
            if row.status != "failed":
                raise KnowledgeError("not_failed")
            row.status, row.stage, row.progress, row.error = "processing", "", 0, ""
            await db.flush()
            await db.refresh(row)
            return _document(row)

    async def read_original(self, document: DocumentRecord) -> bytes | None:
        return await self._storage.get(document.storage_key)

    async def _remove_files(
        self, documents: list[DocumentRecord], image_keys: list[str] = ()
    ) -> None:
        for key in [document.storage_key for document in documents] + list(image_keys):
            await self._storage.delete(key)

    # --- images -------------------------------------------------------------

    async def image_texts(self, document_id: str) -> dict[str, str]:
        """What the chat model wrote about the document's images, by image hash."""
        async with self._db() as db:
            row = await self._document_row(db, document_id)
            if row is None:
                return {}
            images = await db.scalars(
                select(DocumentImage).where(
                    DocumentImage.document_id == row.id, DocumentImage.text != ""
                )
            )
            return {image.sha256: image.text for image in images}

    async def image_key(self, document_id: str, sha256: str) -> str | None:
        """Where an image of the document is kept, when one is."""
        async with self._db() as db:
            return await db.scalar(
                select(DocumentImage.storage_key).where(
                    DocumentImage.document_id == _uuid(document_id),
                    DocumentImage.sha256 == sha256,
                    DocumentImage.storage_key != "",
                )
            )

    async def put_image(self, document_id: str, sha256: str, data: bytes, mime: str) -> str:
        """Keep an image of a document; its key."""
        key = f"{self._prefix}/{_uuid(document_id).hex}-{sha256[:24]}.jpg"
        await self._storage.put(key, data, mime)
        return key

    async def remove_image_files(self, keys: list[str]) -> None:
        for key in keys:
            await self._storage.delete(key)

    # --- processing ---------------------------------------------------------

    async def report(self, document_id: str, stage: str, progress: int, **fields: Any) -> bool:
        """Note how far processing is; False when the document is gone or no longer processing."""
        did = _uuid(document_id)
        async with self._db() as db:
            result = await db.execute(
                update(Document)
                .where(Document.id == did, Document.status == "processing")
                .values(stage=stage, progress=max(0, min(100, progress)), **fields)
            )
            return bool(result.rowcount)

    async def fail(self, document_id: str, code: str) -> None:
        did = _uuid(document_id)
        async with self._db() as db:
            await db.execute(
                update(Document)
                .where(Document.id == did, Document.status == "processing")
                .values(status="failed", stage="", progress=0, error=code)
            )

    async def _finish(
        self, db: AsyncSession, document_id: uuid.UUID | None, model: str
    ) -> Document | None:
        """The document, locked and still processing, its base settled on *model*."""
        row = await db.scalar(select(Document).where(Document.id == document_id).with_for_update())
        if row is None or row.status != "processing":
            return None
        base = await db.scalar(
            select(DocumentLibrary).where(DocumentLibrary.id == row.library_id).with_for_update()
        )
        assert base is not None
        if base.embedding_model and base.embedding_model != model:
            raise KnowledgeError("embedding_changed")
        base.embedding_model = model
        row.status, row.stage, row.progress, row.error = "ready", "", 100, ""
        return row

    async def save_sections(
        self,
        document_id: str,
        sections: list[NewSection],
        vectors: list[list[float]],
        model: str,
        notes: dict[str, int] | None = None,
    ) -> bool:
        """Store a processed document's sections and chunks and make it ready.

        *vectors* are the embeddings of all chunks in order. Refused
        (``embedding_changed``) when the base already holds chunks of another
        embedding model; False when the document is gone meanwhile.
        """
        did = _uuid(document_id)
        async with self._db() as db:
            row = await self._finish(db, did, model)
            if row is None:
                return False
            row.notes = {code: count for code, count in (notes or {}).items() if count}
            images = {
                sha256: image_id
                for image_id, sha256 in (
                    await db.execute(
                        select(DocumentImage.id, DocumentImage.sha256).where(
                            DocumentImage.document_id == did
                        )
                    )
                ).all()
            }
            await db.execute(delete(DocumentSection).where(DocumentSection.document_id == did))
            remaining = iter(vectors)
            for ordinal, section in enumerate(sections):
                stored = DocumentSection(
                    id=uuid.uuid4(),
                    document_id=did,
                    ordinal=ordinal,
                    title=section.title,
                    content=section.content,
                    page_from=section.page_from,
                    page_to=section.page_to,
                )
                db.add(stored)
                await db.flush()
                db.add_all(
                    Chunk(
                        section_id=stored.id,
                        ordinal=index,
                        content=chunk.content,
                        page_from=chunk.page_from,
                        page_to=chunk.page_to,
                        image_id=images.get(chunk.image) if chunk.image else None,
                        embedding=next(remaining),
                    )
                    for index, chunk in enumerate(section.chunks)
                )
            await db.flush()
            await db.execute(
                text(
                    "UPDATE chunks SET term_count = (SELECT coalesce(sum(array_length(positions, 1)), 0) "
                    "FROM unnest(search_text)) WHERE section_id IN "
                    "(SELECT id FROM document_sections WHERE document_id = :id)"
                ),
                {"id": did},
            )
            return True

    def _chunks_of(self, document_id: Any):
        return (
            select(Chunk)
            .join(DocumentSection, DocumentSection.id == Chunk.section_id)
            .where(DocumentSection.document_id == _uuid(document_id))
            .order_by(DocumentSection.ordinal, Chunk.ordinal)
        )

    async def chunk_texts(self, document_id: str) -> list[tuple[str, str]]:
        """The id and text of each of the document's chunks, in order."""
        async with self._db() as db:
            return [
                (str(chunk.id), chunk.content)
                for chunk in await db.scalars(self._chunks_of(document_id))
            ]

    async def save_vectors(
        self, document_id: str, vectors: dict[str, list[float]], model: str
    ) -> bool:
        """Give the document's chunks new embeddings, by chunk id, and make it ready."""
        async with self._db() as db:
            if await self._finish(db, _uuid(document_id), model) is None:
                return False
            for chunk in await db.scalars(self._chunks_of(document_id)):
                chunk.embedding = vectors[str(chunk.id)]
            return True

    # --- sections and concepts ----------------------------------------------

    async def sections(self, document_id: str) -> list[SectionRecord]:
        """The document's sections in order, each with the concepts found in it."""
        async with self._db() as db:
            row = await self._document_row(db, document_id)
            if row is None:
                return []
            concepts: dict[uuid.UUID, list[ConceptRecord]] = {}
            for concept in await db.scalars(
                select(DocumentConcept)
                .join(DocumentSection, DocumentSection.id == DocumentConcept.section_id)
                .where(DocumentSection.document_id == row.id)
                .order_by(DocumentConcept.ordinal)
            ):
                concepts.setdefault(concept.section_id, []).append(
                    ConceptRecord(
                        id=str(concept.id),
                        name=concept.name,
                        role=concept.role,
                        ideas=list(concept.ideas or []),
                        page=concept.page,
                        quote=concept.quote,
                    )
                )
            return [
                SectionRecord(
                    id=str(section.id),
                    document_id=str(section.document_id),
                    ordinal=section.ordinal,
                    title=section.title,
                    content=section.content,
                    page_from=section.page_from,
                    page_to=section.page_to,
                    concepts_status=section.concepts_status,
                    concepts=concepts.get(section.id, []),
                )
                for section in await db.scalars(
                    select(DocumentSection)
                    .where(DocumentSection.document_id == row.id)
                    .order_by(DocumentSection.ordinal)
                )
            ]

    async def save_concepts(
        self, section_id: str, concepts: list[ConceptRecord] | None
    ) -> bool:
        """Store what a section teaches; None marks it as failed. False when it is gone."""
        async with self._db() as db:
            row = await db.scalar(
                select(DocumentSection)
                .where(DocumentSection.id == _uuid(section_id))
                .with_for_update()
            )
            if row is None:
                return False
            await db.execute(delete(DocumentConcept).where(DocumentConcept.section_id == row.id))
            row.concepts_status = "failed" if concepts is None else "ready"
            db.add_all(
                DocumentConcept(
                    section_id=row.id,
                    ordinal=index,
                    name=concept.name,
                    role=concept.role,
                    ideas=concept.ideas,
                    page=concept.page,
                    quote=concept.quote,
                )
                for index, concept in enumerate(concepts or [])
            )
            return True

    async def report_concepts(self, document_id: str, progress: int | None) -> bool:
        """Note that a ready document is being read for concepts, and how far;
        None once that is over. False when the document is gone or not ready."""
        async with self._db() as db:
            result = await db.execute(
                update(Document)
                .where(Document.id == _uuid(document_id), Document.status == "ready")
                .values(
                    stage="" if progress is None else CONCEPTS_STAGE,
                    progress=100 if progress is None else max(0, min(100, progress)),
                )
            )
            return bool(result.rowcount)

    async def save_images(self, document_id: str, images: list[StoredImage]) -> bool:
        """Make *images* the document's images; files of the ones it no longer has go.

        False when the document is gone or no longer processing.
        """
        did = _uuid(document_id)
        async with self._db() as db:
            row = await db.scalar(select(Document).where(Document.id == did).with_for_update())
            if row is None or row.status != "processing":
                return False
            old = set(await _image_keys(db, [did]))
            await db.execute(delete(DocumentImage).where(DocumentImage.document_id == did))
            db.add_all(
                DocumentImage(
                    document_id=did,
                    kind=image.kind,
                    page=image.page,
                    ordinal=index,
                    sha256=image.sha256,
                    storage_key=image.storage_key,
                    mime=image.mime,
                    size_bytes=image.size,
                    text=image.text,
                )
                for index, image in enumerate(images)
            )
        await self.remove_image_files(sorted(old - {image.storage_key for image in images}))
        return True

    # --- search -------------------------------------------------------------

    async def search_by_meaning(
        self, base_id: str, vector: list[float], limit: int
    ) -> list[ChunkHit]:
        """The base's ready chunks closest in meaning to *vector*, closest first."""
        async with self._db() as db:
            row = await self._base_row(db, base_id)
            if row is None:
                return []
            found = await db.execute(
                text(_BY_MEANING),
                {"base": row.id, "vector": str([float(x) for x in vector]), "limit": limit},
            )
            return _hits(found.all())

    async def search_by_words(self, base_id: str, query: str, limit: int) -> list[ChunkHit]:
        """The base's ready chunks that best match the words of *query* (BM25)."""
        query = unicodedata.normalize("NFC", query)
        async with self._db() as db:
            row = await self._base_row(db, base_id)
            if row is None:
                return []
            found = await db.execute(
                text(_BY_WORDS), {"base": row.id, "query": query, "limit": limit}
            )
            return _hits(found.all())

    async def read_image(self, document_id: str, sha256: str) -> tuple[bytes, str] | None:
        """A kept image of one of the account's documents, and its type."""
        async with self._db() as db:
            row = await self._document_row(db, document_id)
            if row is None:
                return None
            image = await db.scalar(
                select(DocumentImage).where(
                    DocumentImage.document_id == row.id,
                    DocumentImage.sha256 == sha256,
                    DocumentImage.storage_key != "",
                )
            )
        if image is None:
            return None
        data = await self._storage.get(image.storage_key)
        return (data, image.mime or "image/jpeg") if data else None

    async def chunk_count(self, document_id: str) -> int:
        async with self._db() as db:
            return int(
                await db.scalar(
                    select(func.count(Chunk.id))
                    .join(DocumentSection, DocumentSection.id == Chunk.section_id)
                    .where(DocumentSection.document_id == _uuid(document_id))
                )
                or 0
            )


async def _image_keys(db: AsyncSession, document_ids: list[Any]) -> list[str]:
    if not document_ids:
        return []
    keys = await db.scalars(
        select(DocumentImage.storage_key).where(
            DocumentImage.document_id.in_(document_ids), DocumentImage.storage_key != ""
        )
    )
    return list(keys)


def processing_documents_query():
    """Every document waiting to be processed or being read for concepts, with the
    account it belongs to and whether it is already processed."""
    return (
        select(Document.id, Workspace.account_id, Document.status == "ready")
        .join(DocumentLibrary, DocumentLibrary.id == Document.library_id)
        .join(Workspace, Workspace.id == DocumentLibrary.workspace_id)
        .where((Document.status == "processing") | (Document.stage == CONCEPTS_STAGE))
        .order_by(Document.created_at)
    )


__all__ = [
    "BaseRecord",
    "CONCEPTS_STAGE",
    "ChunkHit",
    "ConceptRecord",
    "DOCUMENT_TYPES",
    "DocumentRecord",
    "KnowledgeError",
    "KnowledgeStore",
    "NewChunk",
    "NewSection",
    "SectionRecord",
    "StoredImage",
    "clean_folder",
    "extension",
    "processing_documents_query",
]
