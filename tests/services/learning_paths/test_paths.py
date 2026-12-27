"""Paths with their outline: saving it, changing a draft, agreeing to it."""

from __future__ import annotations

import uuid

import pytest

from masterly.services.knowledge.store import ConceptRecord, KnowledgeStore, NewChunk, NewSection
from masterly.services.learning_paths.paths import (
    ArrangedPart,
    Outline,
    OutlineConcept,
    OutlinePart,
    OutlineRelation,
    PathError,
    PathStore,
)
from tests.conftest import new_owner
from tests.services.learning_paths.helpers import run

NAMES = ["mảng", "danh sách", "ngăn xếp", "đệ quy", "cây"]


@pytest.fixture
def owner(needs_db):
    return new_owner()


async def a_document(owner, name="ctdl.txt"):
    """A processed document with one section that teaches every one of NAMES."""
    library = KnowledgeStore(str(owner.group_id), owner.id)
    base = await library.create_base(f"Kho {uuid.uuid4().hex[:6]}")
    document, _ = await library.add_document(base.id, name, b"noi dung")
    await library.save_sections(
        document.id,
        [NewSection("Chương 1", "noi dung", 1, 2, [NewChunk("noi dung", 1, 1)])],
        [[1.0, 0.0]],
        "fake:m:2",
        {},
    )
    section = (await library.sections(document.id))[0]
    await library.save_concepts(
        section.id,
        [ConceptRecord("", n, "definition", [{"text": n, "quote": n, "page": 1}], 1, n) for n in NAMES],
    )
    concepts = (await library.sections(document.id))[0].concepts
    return library, document, {concept.name: concept.id for concept in concepts}


async def a_draft(owner, chosen=("mảng", "danh sách", "ngăn xếp"), known=()):
    """A path with *chosen* in one part, the others left out: a stack needs a list,
    a tree needs recursion, recursion needs a stack."""
    _, document, sources = await a_document(owner)
    store = PathStore(owner.id)
    path_id = await store.create(name="CTDL", goal="Học cấu trúc dữ liệu", stage="arranging")
    await store.add_documents(path_id, [document.id])
    ids = {name: str(uuid.uuid4()) for name in NAMES}
    outline = Outline(
        parts=[OutlinePart("Cơ bản", "Dùng được danh sách", [ids[n] for n in chosen])],
        concepts=[
            OutlineConcept(
                ids[n],
                n,
                [{"text": n, "quote": n, "page": 1, "source": sources[n]}],
                [sources[n]],
                known=n in known,
            )
            for n in NAMES
        ],
        relations=[
            OutlineRelation(ids["ngăn xếp"], ids["danh sách"], "cài bằng danh sách", True),
            OutlineRelation(ids["đệ quy"], ids["ngăn xếp"], "lời gọi xếp chồng"),
            OutlineRelation(ids["cây"], ids["đệ quy"], "duyệt bằng đệ quy"),
        ],
        order=[ids[n] for n in NAMES],
    )
    assert await store.save_outline(path_id, outline)
    return store, path_id, ids


def names_of(outline):
    return [[concept["name"] for concept in part["concepts"]] for part in outline["parts"]]


def test_an_outline_is_kept_with_its_sources_and_reasons(owner):
    async def work():
        store, path_id, ids = await a_draft(owner)
        path = await store.get(path_id)
        assert (path.status, path.stage, path.parts, path.concepts) == ("draft", "", 1, 3)
        outline = await store.outline(path_id)
        assert names_of(outline) == [["mảng", "danh sách", "ngăn xếp"]]
        stack = outline["parts"][0]["concepts"][2]
        assert stack["requires"] == [
            {"id": ids["danh sách"], "name": "danh sách", "reason": "cài bằng danh sách", "moved_up": True}
        ]
        assert stack["sources"][0]["section"] == "Chương 1" and stack["sources"][0]["page"] == 1
        assert [c["name"] for c in outline["candidates"]] == ["đệ quy", "cây"]
        assert outline["candidates"][0]["sources"][0]["document"] == "ctdl.txt"

    run(work)


def test_the_learner_rearranges_parts_and_leaves_a_concept_out(owner):
    async def work():
        store, path_id, ids = await a_draft(owner)
        part = (await store.outline(path_id))["parts"][0]["id"]
        revision = (await store.get(path_id)).revision
        await store.arrange(
            path_id,
            revision,
            [
                ArrangedPart(None, "Mới", "", [ids["ngăn xếp"]]),
                ArrangedPart(part, "Cũ", "x", [ids["mảng"]]),
                ArrangedPart(None, "Rỗng", "", []),
            ],
        )
        outline = await store.outline(path_id)
        assert [p["name"] for p in outline["parts"]] == ["Mới", "Cũ"]
        assert outline["parts"][1]["id"] == part
        assert names_of(outline) == [["ngăn xếp"], ["mảng"]]
        assert [c["name"] for c in outline["candidates"]] == ["danh sách", "đệ quy", "cây"]
        assert outline["candidates"][0]["sources"]
        assert outline["candidates"][0]["needed_by"] == ["ngăn xếp"]

        # An older copy of the page, a concept twice, one of nowhere: refused.
        for number, parts, code in [
            (revision, [], "changed"),
            (revision + 1, [ArrangedPart(None, "a", "", [ids["mảng"], ids["mảng"]])], "bad_outline"),
            (revision + 1, [ArrangedPart(None, "a", "", [ids["cây"]])], "bad_outline"),
        ]:
            with pytest.raises(PathError) as refused:
                await store.arrange(path_id, number, parts)
            assert refused.value.code == code

        # Brought back, it comes with its relation, before what needs it.
        await store.bring_in(path_id, revision + 1, [ids["danh sách"]])
        outline = await store.outline(path_id)
        assert names_of(outline) == [["danh sách", "ngăn xếp"], ["mảng"]]
        need = outline["parts"][0]["concepts"][1]["requires"][0]
        assert (need["name"], need["reason"], need["moved_up"]) == ("danh sách", "cài bằng danh sách", True)

    run(work)


def test_a_candidate_brings_what_it_needs(owner):
    async def work():
        store, path_id, ids = await a_draft(owner)
        await store.bring_in(path_id, (await store.get(path_id)).revision, [ids["cây"]])
        outline = await store.outline(path_id)
        assert names_of(outline) == [["mảng", "danh sách", "ngăn xếp", "đệ quy", "cây"]]
        assert outline["candidates"] == []

    run(work)


def test_an_agreed_path_no_longer_changes(owner):
    async def work():
        store, path_id, ids = await a_draft(owner)
        revision = (await store.get(path_id)).revision
        assert await store.approve(path_id, revision)
        assert (await store.get(path_id)).status == "active"
        assert (await store.outline(path_id))["candidates"] == []
        with pytest.raises(PathError) as refused:
            await store.arrange(path_id, revision + 1, [])
        assert refused.value.code == "approved"
        # Building again is still possible, once at a time.
        assert await store.start_build(path_id, stage="documents", goal="Mục tiêu mới")
        with pytest.raises(PathError) as refused:
            await store.start_build(path_id, stage="documents")
        assert refused.value.code == "building"
        await store.fail(path_id, "stopped")
        path = await store.get(path_id)
        assert (path.goal, path.stage, path.error, path.concepts) == ("Mục tiêu mới", "", "stopped", 3)

    run(work)


def test_what_the_learner_says_they_know_comes_first_as_far_as_it_is_needed(owner):
    async def work():
        # A tree needs recursion, recursion needs a stack; the array is needed by nothing.
        store, path_id, ids = await a_draft(owner, ("cây",), ("mảng", "ngăn xếp", "đệ quy"))
        assert await store.approve(path_id, (await store.get(path_id)).revision)
        outline = await store.outline(path_id)
        assert names_of(outline) == [["ngăn xếp", "đệ quy"], ["cây"]]
        assert outline["parts"][0]["name"] == "Điều bạn đã biết"
        assert [c["status"] for c in outline["parts"][0]["concepts"]] == ["claimed", "claimed"]
        assert [r["name"] for r in outline["parts"][1]["concepts"][0]["requires"]] == ["đệ quy"]

    run(work)


def test_a_path_without_concepts_is_not_agreed_to(owner):
    async def work():
        store, path_id, _ = await a_draft(owner)
        await store.arrange(path_id, (await store.get(path_id)).revision, [])
        with pytest.raises(PathError) as refused:
            await store.approve(path_id, (await store.get(path_id)).revision)
        assert refused.value.code == "empty"

    run(work)


def test_documents_know_their_paths_and_can_go(owner):
    async def work():
        store, path_id, _ = await a_draft(owner)
        document = (await store.documents(path_id))[0]
        assert await store.paths_using([document.id]) == {document.id: ["CTDL"]}
        await KnowledgeStore(str(owner.group_id), owner.id).delete_document(document.id)
        assert await store.documents(path_id) == []
        outline = await store.outline(path_id)
        assert names_of(outline) == [["mảng", "danh sách", "ngăn xếp"]]
        assert outline["parts"][0]["concepts"][0]["sources"] == []

    run(work)


def test_another_account_sees_and_changes_nothing(owner):
    async def work():
        store, path_id, ids = await a_draft(owner)
        document = (await store.documents(path_id))[0]
        other = PathStore(new_other.id)
        assert await other.get(path_id) is None
        assert await other.list_paths() == []
        assert await other.outline(path_id) == {"parts": [], "candidates": []}
        assert await other.documents(path_id) == []
        assert not await other.rename(path_id, "x")
        assert not await other.arrange(path_id, 1, [])
        assert not await other.bring_in(path_id, 1, [ids["cây"]])
        assert not await other.approve(path_id, 1)
        assert not await other.start_build(path_id, stage="documents")
        assert not await other.delete(path_id)
        mine = await other.create(name="Của tôi", goal="x")
        await other.add_documents(mine, [document.id])
        assert await other.documents(mine) == []
        assert await store.get(path_id) is not None

    new_other = new_owner()
    run(work)
