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
                "SELECT c.page_from, c.page_to, vector_dims(c.embedding), c.term_count "
                "FROM chunks c JOIN document_sections s ON s.id = c.section_id "
                "WHERE s.document_id = :id ORDER BY s.ordinal, c.ordinal"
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
    assert rows[0].page_from == 1 and rows[-1].page_to == 3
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

    async def work():
        base = await store.create_base("Xóa")
        document, _ = await store.add_document(base.id, "a.txt", b"words " * 50)

        async def embed_then_delete(texts):
            await store.delete_document(document.id)
            return [[1.0, 0.0, 0.0] for _ in texts]

        monkeypatch.setattr(processing, "current_embedding", lambda: ("fake:model:3", embed_then_delete))
        assert await process(store, document.id) == "gone"
        assert await store.get_document(document.id) is None

    run(work)


def test_a_new_embedding_model_keeps_the_sections_and_their_concepts(owner, embedding):
    from masterly.services.knowledge.store import ConceptRecord

    store = store_of(owner)

    async def work():
        base = await store.create_base("Đổi model")
        document, _ = await store.add_document(base.id, "a.txt", b"one two three")
        assert await process(store, document.id) == "ready"
        [section] = await store.sections(document.id)
        await store.save_concepts(
            section.id, [ConceptRecord("", "Counting", "definition", [], None, "one two three")]
        )
        embedding["key"] = "new:model:0"
        await store.set_embedding_model(base.id, "new:model:0")
        assert (await store.get_document(document.id)).status == "processing"
        embedding["calls"] = 0
        assert await process(store, document.id) == "ready"
        assert embedding["calls"] == 1 and await store.chunk_count(document.id) == 1
        assert (await store.get_base(base.id)).embedding_model == "new:model:0"
        [after] = await store.sections(document.id)
        assert after.id == section.id and after.concepts_status == "ready"
        assert [concept.name for concept in after.concepts] == ["Counting"]

    run(work)


# --- images ------------------------------------------------------------------


@pytest.fixture
def vision(monkeypatch):
    """A fake chat model that reads images; ``sent`` lists the kinds it was given."""
    state = {"sent": [], "reads_images": True}

    async def read(image):
        state["sent"].append(image.kind)
        if not state["reads_images"]:
            raise RuntimeError("this model takes text only")
        if image.kind == "scan":
            return f"Chữ chép từ trang {image.page}: định luật bảo toàn năng lượng."
        if image.kind == "file":
            return "Bảng ghi chú: vận tốc bằng quãng đường chia thời gian."
        return "Sơ đồ chu trình nước: bốc hơi, ngưng tụ, mưa."

    monkeypatch.setattr(processing, "current_reader", lambda language="vi": (read, False))
    return state


def _scanned_pdf() -> bytes:
    from tests.services.knowledge.test_document_images import pdf_with, picture

    return pdf_with([picture(400, 300), picture(500, 700, "white")])


def image_rows(document_id):
    from sqlalchemy import text

    async def read(session):
        rows = await session.execute(
            text(
                "SELECT kind, page, storage_key, text FROM document_images "
                "WHERE document_id = :id ORDER BY ordinal"
            ),
            {"id": document_id},
        )
        return rows.all()

    return run_in_db(read)


def chunk_texts(document_id):
    from sqlalchemy import text

    async def read(session):
        rows = await session.execute(
            text(
                "SELECT c.content, c.page_from, c.page_to, c.image_id IS NOT NULL AS pictured "
                "FROM chunks c JOIN document_sections s ON s.id = c.section_id "
                "WHERE s.document_id = :id ORDER BY s.ordinal, c.ordinal"
            ),
            {"id": document_id},
        )
        return rows.all()

    return run_in_db(read)


def test_a_scanned_pdf_is_read_by_the_chat_model_page_by_page(owner, embedding, vision):
    store = store_of(owner)

    async def work():
        base = await store.create_base("Vật lý")
        document, _ = await store.add_document(base.id, "scan.pdf", _scanned_pdf())
        assert await process(store, document.id) == "ready"
        return document.id, await store.get_document(document.id)

    document_id, done = run(work)

    # Both pages have no text: page 1's picture is drawn as a scan too.
    assert sorted(vision["sent"]) == ["scan", "scan"]
    chunks = chunk_texts(document_id)
    assert "trang 2" in chunks[0][0] and chunks[0][1:3] == (1, 2)
    assert [(kind, page, key) for kind, page, key, _ in image_rows(document_id)] == [
        ("scan", 1, ""),
        ("scan", 2, ""),
    ]
    assert done.notes == {}


_WORD = (
    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
    "<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
    '<w:p><w:r><a:blip r:embed="rId1"/></w:r></w:p></w:body></w:document>'
)


def test_figures_become_chunks_that_point_at_their_image(owner, embedding, vision):
    from tests.services.knowledge.test_document_images import _package, _rels, picture

    data = _package(
        {
            "word/document.xml": _WORD.format(text="Chu trình nước trong tự nhiên."),
            "word/_rels/document.xml.rels": _rels({"rId1": "media/cycle.png"}),
            "word/media/cycle.png": picture(400, 300, "blue", "PNG"),
        }
    )
    store = store_of(owner)

    async def work():
        base = await store.create_base("Địa lý")
        document, _ = await store.add_document(base.id, "nuoc.docx", data)
        assert await process(store, document.id) == "ready"
        return document.id

    document_id = run(work)
    rows = image_rows(document_id)
    kept = run(lambda: store._storage.get(rows[0][2]))

    assert vision["sent"] == ["figure"]
    chunks = chunk_texts(document_id)
    assert chunks[0][0].startswith("Chu trình nước")
    assert chunks[1][0].startswith("[Figure] Sơ đồ chu trình nước")
    assert not chunks[0].pictured and chunks[1].pictured and chunks[1].page_from is None
    assert rows[0][0] == "figure" and kept is not None


def test_an_image_file_becomes_the_text_it_holds(owner, embedding, vision):
    from tests.services.knowledge.test_document_images import picture

    store = store_of(owner)

    async def work():
        base = await store.create_base("Ghi chú")
        document, _ = await store.add_document(base.id, "bang.jpg", picture(800, 600, "white"))
        assert await process(store, document.id) == "ready"
        return document.id

    document_id = run(work)

    chunk = chunk_texts(document_id)[0]
    assert chunk.content.startswith("Bảng ghi chú") and chunk.pictured


def test_a_chat_model_that_cannot_read_images(owner, embedding, vision):
    from tests.services.knowledge.test_document_images import picture

    vision["reads_images"] = False
    store = store_of(owner)

    async def work():
        base = await store.create_base("Ảnh")
        photo, _ = await store.add_document(base.id, "anh.png", picture(300, 300, fmt="PNG"))
        scan, _ = await store.add_document(base.id, "scan.pdf", _scanned_pdf())
        results = [await process(store, photo.id), await process(store, scan.id)]
        return results, (await store.get_document(photo.id)).error

    results, error = run(work)

    # Tried once per document, then nothing more is sent.
    assert vision["sent"] == ["file", "scan"]
    assert results == ["failed", "failed"] and error == "needs_vision"


def test_text_documents_keep_their_text_when_images_cannot_be_read(owner, embedding, vision):
    from tests.services.knowledge.test_document_images import _package, _rels, picture

    vision["reads_images"] = False
    data = _package(
        {
            "word/document.xml": _WORD.format(text="Phần chữ vẫn dùng được."),
            "word/_rels/document.xml.rels": _rels({"rId1": "media/a.png"}),
            "word/media/a.png": picture(400, 300, fmt="PNG"),
        }
    )
    store = store_of(owner)

    async def work():
        base = await store.create_base("Chữ")
        document, _ = await store.add_document(base.id, "chu.docx", data)
        assert await process(store, document.id) == "ready"
        return (await store.get_document(document.id)).notes

    assert run(work) == {"images_skipped": 1}


def test_processing_again_reads_no_image_twice_and_deleting_removes_the_images(
    owner, embedding, vision
):
    from tests.services.knowledge.test_document_images import picture

    store = store_of(owner)

    async def work():
        base = await store.create_base("Lại")
        document, _ = await store.add_document(base.id, "a.jpg", picture(500, 400))
        assert await process(store, document.id) == "ready"
        embedding["key"] = "fake:other:3"
        await store.set_embedding_model(base.id, "fake:other:3")
        assert await process(store, document.id) == "ready"
        return document.id

    document_id = run(work)
    key = image_rows(document_id)[0][2]
    assert run(lambda: store._storage.get(key)) is not None
    run(lambda: store.delete_document(document_id))
    assert run(lambda: store._storage.get(key)) is None
    assert vision["sent"] == ["file"]
