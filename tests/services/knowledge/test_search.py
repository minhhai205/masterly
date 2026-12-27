"""Searching a knowledge base: by meaning, by words (BM25), merged by rank."""

from __future__ import annotations

import math

import pytest

from masterly.services.knowledge.search import fuse, search_base
from masterly.services.knowledge.store import ChunkHit, NewChunk, NewSection
from tests.conftest import new_learner, new_owner
from tests.services.knowledge.test_store import run, store_of

MODEL = "fake:embed:3"


@pytest.fixture
def owner(needs_db):
    return new_owner()


async def ready_document(store, base_id, name, chunks):
    """A processed document: *chunks* are (text, vector, {"page": n})."""
    document, _ = await store.add_document(base_id, name, b"x")
    section = NewSection(
        "", "x", None, None, [NewChunk(text, at.get("page"), at.get("page")) for text, _, at in chunks]
    )
    assert await store.save_sections(document.id, [section], [v for _, v, _ in chunks], MODEL)
    return document


def hit(chunk_id: str) -> ChunkHit:
    return ChunkHit(chunk_id, "d", "a.pdf", chunk_id, {}, 0.0)


def test_merging_puts_what_both_searches_found_first():
    merged = fuse([[hit("a"), hit("b"), hit("c")], [hit("c"), hit("d")]])

    assert [h.chunk_id for h in merged] == ["c", "a", "b", "d"]
    assert merged[0].score == pytest.approx(1 / 63 + 1 / 61)


def test_words_rank_by_bm25(owner):
    store = store_of(owner)

    async def work():
        base = await store.create_base("Đồ thị")
        await ready_document(
            store,
            base.id,
            "a.pdf",
            [
                ("đồ thị có hướng và đồ thị vô hướng", [1, 0, 0], {"page": 1}),
                ("cây là đồ thị liên thông không có chu trình", [0, 1, 0], {"page": 2}),
                ("ma trận kề biểu diễn đồ thị", [0, 0, 1], {"page": 3}),
                ("thuật toán Dijkstra tìm đường đi ngắn nhất", [1, 1, 0], {"page": 4}),
            ],
        )
        found = await store.search_by_words(base.id, "Dijkstra đường đi", 10)
        assert [h.locator["page"] for h in found] == [4]

        found = await store.search_by_words(base.id, "đồ thị có hướng", 10)
        assert found[0].locator == {"page": 1}
        # "đồ", "thị" are in three chunks of four: the rare "hướng" decides.
        assert found[0].score > found[1].score

        # BM25 by hand for the first chunk: 4 chunks of 9, 10, 7, 8 words.
        def idf(df):
            return math.log(1 + (4 - df + 0.5) / (df + 0.5))

        def part(tf, df, length=9):
            return idf(df) * tf * 2.5 / (tf + 1.5 * (1 - 0.75 + 0.75 * length / 8.5))

        expected = part(2, 3) + part(2, 3) + part(1, 2) + part(2, 1)
        assert found[0].score == pytest.approx(expected)

        # Unicode written two ways still matches.
        assert await store.search_by_words(base.id, "Dijkstra", 10)
        assert await store.search_by_words(base.id, "nhất".replace("ấ", "ấ"), 10)

    run(work)


def test_meaning_ranks_by_cosine(owner):
    store = store_of(owner)

    async def work():
        base = await store.create_base("Vectors")
        await ready_document(
            store,
            base.id,
            "a.txt",
            [("one", [1, 0, 0], {}), ("two", [0, 1, 0], {}), ("three", [1, 1, 0], {})],
        )
        found = await store.search_by_meaning(base.id, [0.9, 0.1, 0], 2)
        assert [h.content for h in found] == ["one", "three"]

    run(work)


def test_only_ready_documents_of_my_base_are_searched(owner):
    store = store_of(owner)
    other = store_of(new_learner(owner.group_id))

    async def work():
        base = await store.create_base("Mine")
        elsewhere = await store.create_base("Elsewhere")
        await ready_document(store, base.id, "a.txt", [("định lý Pitago", [1, 0, 0], {})])
        await ready_document(store, elsewhere.id, "b.txt", [("định lý Pitago", [1, 0, 0], {})])
        waiting, _ = await store.add_document(base.id, "c.txt", b"x")
        assert waiting.status == "processing"

        found = await store.search_by_words(base.id, "Pitago", 10)
        assert [h.file_name for h in found] == ["a.txt"]
        assert await other.search_by_words(base.id, "Pitago", 10) == []
        assert await other.search_by_meaning(base.id, [1, 0, 0], 10) == []

    run(work)


def test_search_merges_both_and_needs_the_same_embedding_model(owner):
    store = store_of(owner)
    asked: list[str] = []

    async def embed(query):
        asked.append(query)
        return [0, 0, 1]

    async def work():
        base = await store.create_base("Lý")
        await ready_document(
            store,
            base.id,
            "a.pdf",
            [
                ("định luật Newton thứ hai", [1, 0, 0], {"page": 1}),
                ("động lượng được bảo toàn", [0, 0, 1], {"page": 2}),
                ("năng lượng", [0, 1, 0], {"page": 3}),
            ],
        )
        base = await store.get_base(base.id)
        found = await search_base(store, base, "định luật Newton", embedding=(MODEL, embed))
        pages = [h.locator["page"] for h in found.hits]
        assert pages[:2] == [1, 2] and found.problem == ""
        assert asked == ["định luật Newton"]

        changed = await search_base(store, base, "x", embedding=("other:model:3", embed))
        assert changed.problem == "not_ready" and changed.hits == []

        async def broken(query):
            raise RuntimeError("down")

        assert (await search_base(store, base, "x", embedding=(MODEL, broken))).problem == "failed"

        empty = await store.create_base("Trống")
        assert (await search_base(store, empty, "x", embedding=(MODEL, embed))).hits == []

    run(work)
