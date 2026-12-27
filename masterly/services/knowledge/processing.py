"""Process uploaded documents in the background: read, cut into sections and
chunks, embed, store.

Images are read by the group's chat model: a figure becomes a chunk of its
own, a scanned PDF page (an image and next to no text) gets its words copied
into the page, an image file becomes the text it holds. What a document leaves
out (scanned pages past the limit, images the model could not read) is noted.

A document that already has its sections (its library moved to another embedding
model) only has its chunks embedded again.

A document waits as ``processing`` until its chunks are saved, then is
``ready``; anything that stops it marks it ``failed`` with a code the page
translates, and it can be retried. Two documents are processed at a time. The
work runs as the account that owns the document, so the embedding model is its
group's. Documents a stopped server left half done are taken up again at start.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import logging
import re
import time

from masterly.multi_user.models import CurrentUser
from masterly.utils.document_images import IMAGE_EXTENSIONS, read_images
from masterly.utils.document_text import DocumentError, read_document_with_headings

from .chunking import page_lengths, split_text, with_pages
from .images import current_reader
from .images import read_images as read_images_with_model
from .sections import Heading, split_sections
from .store import KnowledgeError, KnowledgeStore, NewChunk, NewSection, StoredImage

logger = logging.getLogger(__name__)

# About a thousand pages of text; a longer PDF is read up to here.
MAX_CHARS = 3_000_000
READ_SECONDS = 300
# Chunks sent to the embedding model per progress step.
EMBED_STEP = 64
# A PDF page with fewer letters than this, and an image on it, is read as a scan.
SCAN_LETTERS = 20

Embed = Callable[[list[str]], Awaitable[list[list[float]]]]


def embedding_key(config) -> str:
    """Names an embedding model: vectors of two different keys never mix."""
    return f"{config.binding}:{config.model}:{config.dim or 0}"


def current_embedding() -> tuple[str, Embed] | None:
    """The group's embedding model, as its key and a way to embed; None when not set."""
    from masterly.services.embedding.client import get_embedding_client
    from masterly.services.embedding.config import get_embedding_config

    try:
        config = get_embedding_config()
    except ValueError:
        return None

    async def embed(texts: list[str]) -> list[list[float]]:
        return await get_embedding_client(config).embed(texts, input_type="search_document")

    return embedding_key(config), embed


def current_query_embedding() -> tuple[str, Callable[[str], Awaitable[list[float]]]] | None:
    """The group's embedding model for a search: its key and a way to embed one query."""
    from masterly.services.embedding.client import get_embedding_client
    from masterly.services.embedding.config import get_embedding_config

    try:
        config = get_embedding_config()
    except ValueError:
        return None

    async def embed(query: str) -> list[float]:
        vectors = await get_embedding_client(config).embed([query], input_type="search_query")
        return vectors[0]

    return embedding_key(config), embed


def store_for(user: CurrentUser) -> KnowledgeStore:
    return KnowledgeStore(user.group_id, user.id, language=user.language)


async def process(store: KnowledgeStore, document_id: str) -> str:
    """Process one document; its status afterwards ("ready", "failed" or "gone")."""

    async def step(stage: str, progress: int, **fields) -> None:
        if not await store.report(document_id, stage, progress, **fields):
            raise _Gone

    async def failed(code: str) -> str:
        await store.fail(document_id, code)
        logger.info("Document %s failed: %s", document_id, code)
        return "failed"

    started = time.monotonic()
    try:
        document = await store.get_document(document_id)
        if document is None or document.status != "processing":
            return "gone"
        known = await store.chunk_texts(document_id)
        if known:
            return await _embed_again(store, document, known, step, failed)
        await step("reading", 2)
        data = await store.read_original(document)
        if data is None:
            return await failed("missing")
        ext = document.ext
        if ext in IMAGE_EXTENSIONS:
            text, pages, headings = "", 0, []
        else:
            try:
                text, pages, headings = await read_document_with_headings(
                    data, ext, max_chars=MAX_CHARS, seconds=READ_SECONDS, allow_empty=ext == "pdf"
                )
            except DocumentError as exc:
                return await failed(exc.code)
        await step("reading", 4, pages=pages)

        pictures = await _read_pictures(store, document, data, text, step)
        if pictures.scan_texts:
            text = with_pages(text, pictures.scan_texts)
        if pictures.file_text:
            text = pictures.file_text
        await step("chunking", pictures.progress)
        sections = _sections(text, headings, pictures)
        if not sections:
            if pictures.unreadable:
                return await failed("needs_vision")
            return await failed("images_failed" if pictures.read_failed else "no_text")

        texts = [chunk.content for section in sections for chunk in section.chunks]
        try:
            key, vectors = await _embed(store, document, texts, pictures.progress + 2, step)
            saved = await store.save_sections(document_id, sections, vectors, key, pictures.notes)
        except KnowledgeError as exc:
            return await failed(exc.code)
        if not saved:
            return "gone"
        logger.info(
            "Document %s ready: %d sections, %d chunks, %d images read, %d kept from before, %.1fs",
            document_id,
            len(sections),
            len(texts),
            pictures.read,
            pictures.reused,
            time.monotonic() - started,
        )
        return "ready"
    except _Gone:
        return "gone"


async def _embed(
    store: KnowledgeStore, document, texts: list[str], start: int, step
) -> tuple[str, list[list[float]]]:
    """The group's embedding model and *texts* embedded with it; progress goes from
    *start* to 99. Raises :class:`KnowledgeError` with why it could not."""
    embedding = current_embedding()
    if embedding is None:
        raise KnowledgeError("embedding_not_set")
    key, embed = embedding
    base = await store.get_base(document.library_id)
    if base is None:
        raise _Gone
    if base.embedding_model and base.embedding_model != key:
        raise KnowledgeError("embedding_changed")
    await step("embedding", start)
    vectors: list[list[float]] = []
    for first in range(0, len(texts), EMBED_STEP):
        try:
            vectors.extend(await embed(texts[first : first + EMBED_STEP]))
        except Exception as exc:
            logger.warning("Embedding document %s failed: %s", document.id, exc)
            raise KnowledgeError("embedding_failed") from exc
        await step("embedding", start + (99 - start) * len(vectors) // len(texts))
    if len(vectors) != len(texts):
        raise KnowledgeError("embedding_failed")
    return key, vectors


async def _embed_again(store: KnowledgeStore, document, known, step, failed) -> str:
    """Give the chunks a document already has vectors of the group's model now."""
    try:
        key, vectors = await _embed(store, document, [content for _, content in known], 2, step)
        saved = await store.save_vectors(
            document.id,
            {chunk_id: vector for (chunk_id, _), vector in zip(known, vectors, strict=True)},
            key,
        )
    except KnowledgeError as exc:
        return await failed(exc.code)
    return "ready" if saved else "gone"


def _sections(text: str, headings: list[tuple[str, int, int]], pictures: _Pictures) -> list[NewSection]:
    """The document's sections with their chunks; a figure's goes with the section on its page."""
    found = split_sections(text, [Heading(*heading) for heading in headings])
    chunks = [
        [
            NewChunk(chunk.content, *_pages(chunk.locator), image=pictures.file_sha)
            for chunk in split_text(section.content)
        ]
        for section in found
    ]
    for figure in pictures.figures:
        if not found:
            # Nothing but figures: they are the text there is.
            found = split_sections("\n\n".join(item.content for item in pictures.figures))[:1]
            chunks = [[]]
        at = 0
        for index, section in enumerate(found):
            if figure.page_from is not None and (section.page_from or 0) <= figure.page_from:
                at = index
        chunks[at].append(figure)
    return [
        NewSection(section.title, section.content, section.page_from, section.page_to, own)
        for section, own in zip(found, chunks, strict=True)
    ]


def _pages(locator: dict) -> tuple[int | None, int | None]:
    kind = "slide" if "slide" in locator else "page"
    first = locator.get(kind)
    return first, locator.get(f"{kind}_end", first)


@dataclass
class _Pictures:
    """What the images of a document added to it."""

    scan_texts: dict[int, str] = field(default_factory=dict)
    figures: list[NewChunk] = field(default_factory=list)
    file_text: str = ""
    file_sha: str = ""
    notes: dict[str, int] = field(default_factory=dict)
    # Where the progress bar stands once the images are read.
    progress: int = 8
    read: int = 0
    reused: int = 0
    # Images held all the text there was, and the chat model could not read them,
    # or could but did not.
    unreadable: bool = False
    read_failed: bool = False


async def _read_pictures(store, document, data: bytes, text: str, step) -> _Pictures:
    """Find the document's images, have the chat model read them, keep them."""
    ext = document.ext
    result = _Pictures()
    if ext not in IMAGE_EXTENSIONS and ext not in ("pdf", "docx", "pptx"):
        return result
    scan_pages = [page for page, size in page_lengths(text).items() if size < SCAN_LETTERS] if ext == "pdf" else []
    await step("images", 5)
    found = await read_images(data, ext, scan_pages=scan_pages, seconds=READ_SECONDS)
    if not found.images:
        result.notes = {"figures_left": found.figures_left, "scans_left": found.scans_left}
        return result

    known = await store.image_texts(document.id)
    needed = [image for image in found.images if not known.get(image.sha256)]
    reader = current_reader(store.language) if needed else None

    async def progress(done: int, total: int) -> None:
        await step("images", 6 + 44 * done // total)

    reading = await read_images_with_model(found.images, known, reader, progress)
    result.read, result.reused = reading.read, reading.reused
    result.progress = 52 if reading.read or reading.failed else 8

    kept: list[StoredImage] = []
    added: list[str] = []
    figures = 0
    try:
        for image in found.images:
            words = reading.texts.get(image.sha256, "")
            key = ""
            if image.kind != "scan":
                key = await store.image_key(document.id, image.sha256) or ""
                if not key:
                    key = await store.put_image(document.id, image.sha256, image.data, image.mime)
                    added.append(key)
            kept.append(
                StoredImage(image.kind, image.page, image.sha256, key, image.mime, len(image.data), words)
            )
            if not words:
                continue
            if image.kind == "scan" and image.page is not None:
                result.scan_texts[image.page] = words
            elif image.kind == "file":
                result.file_text, result.file_sha = words, image.sha256
            elif image.kind == "figure":
                figures += 1
                where = _place(ext, image.page)
                label = f"[Figure, {where}]" if where else "[Figure]"
                result.figures.append(
                    NewChunk(f"{label} {words}", image.page, image.page, image.sha256)
                )
        if not await store.save_images(document.id, kept):
            raise _Gone
    except BaseException:
        await store.remove_image_files(added)
        raise

    unread = sum(1 for image in found.images if not reading.texts.get(image.sha256))
    result.notes = {
        "images_skipped" if reading.unavailable else "images_failed": unread,
        "figures_left": found.figures_left,
        "scans_left": found.scans_left,
    }
    has_text = bool(re.search(r"\w", re.sub(_MARKERS, "", text)))
    result.unreadable = reading.unavailable and not has_text
    result.read_failed = reading.failed > 0 and not has_text
    return result


_PLACE = {"pdf": "page", "pptx": "slide"}
_MARKERS = r"(?m)^--- (Page|Slide) \d+ ---$"


def _place(ext: str, page: int | None) -> str:
    if page is None:
        return ""
    return f"{_PLACE.get(ext, 'page')} {page}"


class _Gone(Exception):
    """The document was deleted, replaced or reset while it was processed."""


class DocumentQueue:
    """The documents being processed in this server, two at a time."""

    def __init__(self, concurrency: int = 2) -> None:
        self._tasks: dict[str, asyncio.Task] = {}
        self._concurrency = concurrency
        self._slots: asyncio.Semaphore | None = None

    def schedule(self, document_id: str, user: CurrentUser) -> None:
        """Process the document as *user*; a run already under way is restarted."""
        self.cancel(document_id)
        if self._slots is None:
            self._slots = asyncio.Semaphore(self._concurrency)
        task = asyncio.create_task(self._run(document_id, user))
        self._tasks[document_id] = task
        task.add_done_callback(lambda done: self._forget(document_id, done))

    def cancel(self, document_id: str) -> None:
        task = self._tasks.pop(document_id, None)
        if task is not None:
            task.cancel()

    def _forget(self, document_id: str, task: asyncio.Task) -> None:
        if self._tasks.get(document_id) is task:
            del self._tasks[document_id]

    async def _run(self, document_id: str, user: CurrentUser) -> None:
        from masterly.multi_user.paths import user_context

        assert self._slots is not None
        async with self._slots:
            with user_context(user):
                store = store_for(user)
                try:
                    await process(store, document_id)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("Processing document %s stopped", document_id)
                    await store.fail(document_id, "unreadable")

    async def wait(self) -> None:
        """Until every document scheduled so far is done (for tests)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks.values()), return_exceptions=True)

    async def close(self) -> None:
        for document_id in list(self._tasks):
            self.cancel(document_id)


_queue: DocumentQueue | None = None


def get_document_queue() -> DocumentQueue:
    global _queue
    if _queue is None:
        _queue = DocumentQueue()
    return _queue


async def resume_processing() -> int:
    """Take up the documents a stopped server left processing or half read; how many."""
    from sqlalchemy import select

    from masterly.db import get_session_factory
    from masterly.db.models import Account
    from masterly.multi_user.context import current_user_for

    from .concepts import get_concept_reader
    from .store import processing_documents_query

    async with get_session_factory()() as db:
        rows = (await db.execute(processing_documents_query())).all()
        accounts = {
            account.id: account
            for account in await db.scalars(
                select(Account).where(Account.id.in_({account_id for _, account_id, _ in rows}))
            )
        }
    queue = get_document_queue()
    for document_id, account_id, processed in rows:
        account = accounts.get(account_id)
        if account is None:
            continue
        user = current_user_for(account)
        if processed:
            get_concept_reader().start(str(document_id), user)
        else:
            queue.schedule(str(document_id), user)
    return len(rows)
