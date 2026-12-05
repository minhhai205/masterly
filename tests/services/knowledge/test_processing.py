"""Processing a document: read, chunk, embed, store, or fail with a reason."""

from __future__ import annotations

import asyncio

import pytest

from masterly.db.engine import dispose_engine
from masterly.services.knowledge import processing
from masterly.services.knowledge.processing import process
from masterly.services.knowledge.store import KnowledgeStore
from tests.conftest import new_owner, run_in_db


def run(work):
    async def main():
        try:
            return await work()
        finally:
            await dispose_engine()

    return asyncio.run(main())


@pytest.fixture
def owner(needs_db):
    return new_owner()


@pytest.fixture
def embedding(monkeypatch):
    """A fake embedding model; ``calls`` counts the texts it embedded."""
    state = {"key": "fake:model:3", "calls": 0, "fail": False}

    async def embed(texts):
        if state["fail"]:
            raise RuntimeError("provider down")
        state["calls"] += len(texts)
        return [[1.0, float(len(text)), 0.5] for text in texts]

    monkeypatch.setattr(
        processing, "current_embedding", lambda: (state["key"], embed) if state["key"] else None
    )
    return state


def store_of(account) -> KnowledgeStore:
    return KnowledgeStore(str(account.group_id), account.id)


def chunk_rows(document_id):
    from sqlalchemy import text

    async def read(session):
        rows = await session.execute(
            text(
                "SELECT ordinal, locator, vector_dims(embedding), term_count FROM chunks "
                "WHERE document_id = :id ORDER BY ordinal"
            ),
            {"id": document_id},
        )
        return rows.all()

    return run_in_db(read)


def test_a_document_becomes_ready_with_chunks_that_know_their_pages(owner, embedding):
    store = store_of(owner)
    pages = "\n\n".join(f"--- Page {n} ---\n" + "Quang hợp ở lá cây. " * 80 for n in range(1, 4))

    async def work():
        base = await store.create_base("Sinh học")
        document, _ = await store.add_document(base.id, "sinh.txt", pages.encode())
        assert await process(store, document.id) == "ready"
        done = await store.get_document(document.id)
        assert (done.status, done.progress, done.error) == ("ready", 100, "")
        assert (await store.get_base(base.id)).embedding_model == "fake:model:3"
        return document.id

    document_id = run(work)
    rows = chunk_rows(document_id)
    assert len(rows) == embedding["calls"] > 1
    assert rows[0].locator["page"] == 1 and rows[-1].locator.get("page_end", rows[-1].locator["page"]) == 3
    assert all(row.vector_dims == 3 and row.term_count > 0 for row in rows)


def test_failures_are_marked_with_their_reason(owner, embedding):
    store = store_of(owner)

    async def work():
        base = await store.create_base("Lỗi")
        broken, _ = await store.add_document(base.id, "bad.pdf", b"not a pdf at all")
        assert await process(store, broken.id) == "failed"
        assert (await store.get_document(broken.id)).error == "unreadable"

        blank, _ = await store.add_document(base.id, "blank.txt", b"   \n\n ")
        assert await process(store, blank.id) == "failed"
        assert (await store.get_document(blank.id)).error == "no_text"

        embedding["key"] = None
        unset, _ = await store.add_document(base.id, "a.txt", b"some words")
        assert await process(store, unset.id) == "failed"
        assert (await store.get_document(unset.id)).error == "embedding_not_set"

        embedding["key"], embedding["fail"] = "fake:model:3", True
        await store.retry(unset.id)
        assert await process(store, unset.id) == "failed"
        assert (await store.get_document(unset.id)).error == "embedding_failed"

        embedding["fail"] = False
        await store.retry(unset.id)
        assert await process(store, unset.id) == "ready"

        embedding["key"] = "other:model:0"
        later, _ = await store.add_document(base.id, "b.txt", b"more words")
        assert await process(store, later.id) == "failed"
        assert (await store.get_document(later.id)).error == "embedding_changed"

    run(work)


def test_a_document_deleted_while_processed_is_left_alone(owner, embedding, monkeypatch):
    store = store_of(owner)
    original = processing.split_text

    async def work():
        base = await store.create_base("Xóa")
        document, _ = await store.add_document(base.id, "a.txt", b"words " * 50)

        def split_then_delete(text):
            chunks = original(text)
            asyncio.get_running_loop().create_task(store.delete_document(document.id))
            return chunks

        monkeypatch.setattr(processing, "split_text", split_then_delete)
        await asyncio.sleep(0)
        assert await process(store, document.id) == "gone"
        assert await store.get_document(document.id) is None

    run(work)


def test_processing_again_with_a_new_model_replaces_the_chunks(owner, embedding):
    store = store_of(owner)

    async def work():
        base = await store.create_base("Đổi model")
        document, _ = await store.add_document(base.id, "a.txt", b"one two three")
        assert await process(store, document.id) == "ready"
        embedding["key"] = "new:model:0"
        await store.set_embedding_model(base.id, "new:model:0")
        assert (await store.get_document(document.id)).status == "processing"
        assert await store.chunk_count(document.id) == 0
        assert await process(store, document.id) == "ready"
        assert await store.chunk_count(document.id) == 1
        assert (await store.get_base(base.id)).embedding_model == "new:model:0"

    run(work)
