"""Process uploaded documents in the background: read, chunk, embed, store.

A document waits as ``processing`` until its chunks are saved, then is
``ready``; anything that stops it marks it ``failed`` with a code the page
translates, and it can be retried. Two documents are processed at a time. The
work runs as the account that owns the document, so the embedding model is its
group's. Documents a stopped server left half done are taken up again at start.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import logging

from masterly.multi_user.models import CurrentUser
from masterly.utils.document_text import DocumentError, read_document

from .chunking import split_text
from .store import KnowledgeError, KnowledgeStore

logger = logging.getLogger(__name__)

# About a thousand pages of text; a longer PDF is read up to here.
MAX_CHARS = 3_000_000
READ_SECONDS = 300
# Chunks sent to the embedding model per progress step.
EMBED_STEP = 64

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

    try:
        document = await store.get_document(document_id)
        if document is None or document.status != "processing":
            return "gone"
        await step("reading", 2)
        data = await store.read_original(document)
        if data is None:
            return await failed("missing")
        try:
            text, pages, _ = await read_document(
                data, document.ext, max_chars=MAX_CHARS, seconds=READ_SECONDS
            )
        except DocumentError as exc:
            return await failed(exc.code)
        await step("chunking", 8, pages=pages)
        chunks = split_text(text)
        if not chunks:
            return await failed("no_text")

        embedding = current_embedding()
        if embedding is None:
            return await failed("embedding_not_set")
        key, embed = embedding
        base = await store.get_base(document.knowledge_base_id)
        if base is None:
            return "gone"
        if base.embedding_model and base.embedding_model != key:
            return await failed("embedding_changed")

        await step("embedding", 10)
        vectors: list[list[float]] = []
        texts = [chunk.content for chunk in chunks]
        for start in range(0, len(texts), EMBED_STEP):
            try:
                vectors.extend(await embed(texts[start : start + EMBED_STEP]))
            except Exception as exc:
                logger.warning("Embedding document %s failed: %s", document_id, exc)
                return await failed("embedding_failed")
            await step("embedding", 10 + 89 * len(vectors) // len(texts))
        if len(vectors) != len(texts):
            return await failed("embedding_failed")
        try:
            saved = await store.save_chunks(
                document_id, [(c.content, c.locator) for c in chunks], vectors, key
            )
        except KnowledgeError as exc:
            return await failed(exc.code)
        if not saved:
            return "gone"
        logger.info("Document %s ready: %d chunks", document_id, len(chunks))
        return "ready"
    except _Gone:
        return "gone"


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
    """Take up the documents a stopped server left processing; how many."""
    from sqlalchemy import select

    from masterly.db import get_session_factory
    from masterly.db.models import Account
    from masterly.multi_user.context import current_user_for

    from .store import processing_documents_query

    async with get_session_factory()() as db:
        rows = (await db.execute(processing_documents_query())).all()
        accounts = {
            account.id: account
            for account in await db.scalars(
                select(Account).where(Account.id.in_({account_id for _, account_id in rows}))
            )
        }
    queue = get_document_queue()
    for document_id, account_id in rows:
        account = accounts.get(account_id)
        if account is not None:
            queue.schedule(str(document_id), current_user_for(account))
    return len(rows)
