"""Building a whole path: from files, from the web, and what stops it."""

from __future__ import annotations

import re

import pytest

from masterly.multi_user.context import current_user_for
from masterly.multi_user.paths import user_context
from masterly.services.knowledge import concepts, processing
from masterly.services.knowledge.processing import get_document_queue
from masterly.services.knowledge.store import KnowledgeStore
from masterly.services.learning_paths import building, choosing, merging, relating, searching
from masterly.services.learning_paths.building import build
from masterly.services.learning_paths.paths import PathStore
from masterly.services.llm.structured import NoAnswer
from masterly.services.web_page.fetch import FetchOutcome
from tests.conftest import new_owner
from tests.services.learning_paths.helpers import FakeModel, number_of, run

# Long enough that each chapter is a section of its own.
MORE = "Phần giải thích dài thêm cho đủ một mục riêng. " * 40
BOOK = f"""# Chương 1. Sắp xếp trộn

Sắp xếp trộn chia dãy làm hai nửa rồi gọi đệ quy trên từng nửa.
{MORE}

# Chương 2. Đệ quy

Đệ quy là cách hàm gọi lại chính nó với bài toán nhỏ hơn.
{MORE}

# Chương 3. Đồ thị

Đồ thị gồm các đỉnh và các cạnh nối chúng.
{MORE}
"""


@pytest.fixture
def owner(needs_db):
    return new_owner()


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel().install(monkeypatch, concepts, merging, relating, choosing, searching)

    def concepts_of(prompt):
        """Every section, or topic list, teaches what its title says; also marks what is needed."""
        if "Concepts:\n" in prompt:
            listed = prompt.split("Concepts:\n")[1]
            unwanted = {number_of(listed, "Đồ thị")} if "Đồ thị" in listed else set()
            return [
                {"n": int(n), "needed": int(n) not in unwanted}
                for n in re.findall(r"(?m)^(\d+)\. ", listed)
            ]
        if "<section>" not in prompt:
            return [{"name": "Tự viết", "ideas": [{"text": "một ý"}]}]
        body = prompt.split("<section>\n")[1].split("\n</section>")[0]
        return [
            {
                "name": name,
                "role": "definition",
                "quote": line,
                "ideas": [{"text": f"ý của {name}", "quote": line}],
            }
            for line in body.splitlines()
            for name in ("Sắp xếp trộn", "Đệ quy", "Đồ thị")
            if line.startswith(name)
        ]

    fake.answers = {
        "concepts": concepts_of,
        "relations": lambda prompt: [
            {
                "concept": number_of(prompt, "Sắp xếp trộn"),
                "requires": number_of(prompt, "Đệ quy"),
                "reason": "gọi đệ quy trên từng nửa",
            }
        ]
        if "Đệ quy" in prompt
        else [],
        "confirmed": [{"item": 1}],
        "parts": [{"first": 1, "name": "Phần một", "objective": "Sắp xếp được"}],
    }
    return fake


@pytest.fixture
def embedding(monkeypatch):
    state = {"on": True}

    async def embed(texts):
        return [[1.0, float(len(text)), 0.5] for text in texts]

    def current():
        return ("fake:m:3", embed) if state["on"] else None

    monkeypatch.setattr(processing, "current_embedding", current)
    monkeypatch.setattr(building, "current_embedding", current)
    monkeypatch.setattr(building, "POLL_SECONDS", 0.02)
    return state


async def a_path(owner, *files):
    """A path marked as being built, from files processed in the background."""
    user = current_user_for(owner)
    paths = PathStore(owner.id)
    path_id = await paths.create(name="Giải thuật", goal="Học sắp xếp trộn", stage="documents")
    if files:
        library = KnowledgeStore(str(owner.group_id), owner.id)
        base = await library.create_base("Kho")
        added = [(await library.add_document(base.id, n, data))[0].id for n, data in files]
        await paths.add_documents(path_id, added)
        for document_id in added:
            get_document_queue().schedule(document_id, user)
    return paths, path_id, user


def names_of(outline):
    return [concept["name"] for part in outline["parts"] for concept in part["concepts"]]


def test_a_path_follows_the_document_with_foundations_first(owner, model, embedding):
    async def work():
        paths, path_id, user = await a_path(owner, ("sach.md", BOOK.encode()))
        with user_context(user):
            assert await build(paths, path_id, user) == ""
        path = await paths.get(path_id)
        assert (path.status, path.stage, path.error) == ("draft", "", "")
        outline = await paths.outline(path_id)
        assert names_of(outline) == ["Đệ quy", "Sắp xếp trộn"]
        need = outline["parts"][0]["concepts"][1]["requires"][0]
        assert (need["name"], need["moved_up"], need["reason"]) == (
            "Đệ quy", True, "gọi đệ quy trên từng nửa",
        )
        assert outline["parts"][0]["concepts"][0]["sources"][0]["section"] == "Chương 2. Đệ quy"
        # What the goal does not ask for is offered, not forced.
        assert [c["name"] for c in outline["candidates"]] == ["Đồ thị"]

    run(work)


def test_what_cannot_be_read_stops_the_build_until_it_is_skipped(owner, model, embedding):
    async def work():
        paths, path_id, user = await a_path(
            owner, ("sach.md", BOOK.encode()), ("hong.pdf", b"khong phai pdf")
        )
        with user_context(user):
            assert await build(paths, path_id, user) == "documents_failed"
            assert (await paths.get(path_id)).error == "documents_failed"

            await paths.start_build(path_id, stage="documents")
            read = model.answers["concepts"]
            model.answers["concepts"] = lambda prompt: (
                NoAnswer("x") if "Chương 3" in prompt and "<section>" in prompt else read(prompt)
            )
            assert await build(paths, path_id, user, skip_failed=True) == ""
            outline = await paths.outline(path_id)
            assert names_of(outline) == ["Đệ quy", "Sắp xếp trộn"] and outline["candidates"] == []

            # A build that fails leaves the outline there was.
            await paths.start_build(path_id, stage="documents")
            model.answers["relations"] = NoAnswer("x")
            assert await build(paths, path_id, user, skip_failed=True) == "model_failed"
            assert names_of(await paths.outline(path_id)) == ["Đệ quy", "Sắp xếp trộn"]

    run(work)


def test_a_section_the_model_did_not_answer_for_stops_the_build(owner, model, embedding):
    async def work():
        paths, path_id, user = await a_path(owner, ("sach.md", BOOK.encode()))
        read = model.answers["concepts"]
        model.answers["concepts"] = NoAnswer("x")
        with user_context(user):
            assert await build(paths, path_id, user) == "concepts_failed"
            # Trying again reads only what is missing.
            model.answers["concepts"] = read
            await paths.start_build(path_id, stage="documents")
            assert await build(paths, path_id, user) == ""

    run(work)


def test_a_goal_alone_is_built_from_pages_kept_as_documents(owner, model, embedding, monkeypatch):
    pages = {
        "https://a.vn/de-quy": "Đệ quy là cách hàm gọi lại chính nó.\n" + "Giải thích thêm về hàm. " * 80,
        "https://a.vn/tron": "Sắp xếp trộn chia dãy làm hai nửa.\n" + "Giải thích thêm về dãy. " * 80,
        "https://a.vn/ngan": "quá ngắn",
    }

    def search(query, **_):
        if query == "q1":
            return {"search_results": [{"url": "https://a.vn/de-quy"}, {"url": "https://a.vn/ngan"}]}
        if query == "q2":
            return {"search_results": [{"url": "https://a.vn/tron"}, {"url": "https://a.vn/de-quy"}]}
        return {"search_results": []}

    async def fetch(url, **_):
        return FetchOutcome(ok=True, text=pages[url], url=url, title=url.rsplit("/", 1)[-1])

    monkeypatch.setattr(searching, "web_search", search)
    monkeypatch.setattr(searching, "fetch_page", fetch)
    model.answers["topics"] = [{"name": "Đệ quy", "query": "q1"}, {"name": "Trộn", "query": "q2"}]
    model.answers["pages"] = [{"page": 1}, {"page": 2}]

    async def work():
        paths, path_id, user = await a_path(owner)
        with user_context(user):
            assert await build(paths, path_id, user) == ""
        documents = await paths.documents(path_id)
        assert [d.name for d in documents] == ["01 - de-quy.md", "02 - tron.md"]
        assert [d.source_url for d in documents] == ["https://a.vn/de-quy", "https://a.vn/tron"]
        assert documents[0].library == "Giải thuật"
        assert names_of(await paths.outline(path_id)) == ["Đệ quy", "Sắp xếp trộn"]

    run(work)
    assert "quá ngắn" not in model.prompts("pages")[0]


@pytest.mark.parametrize("has_embedding", [True, False])
def test_without_any_page_the_model_writes_the_concepts(
    owner, model, embedding, monkeypatch, has_embedding
):
    monkeypatch.setattr(searching, "web_search", lambda query, **_: {"error_code": "off"})
    model.answers["topics"] = [{"name": "Đệ quy", "query": "q1"}]
    embedding["on"] = has_embedding

    async def work():
        paths, path_id, user = await a_path(owner)
        with user_context(user):
            assert await build(paths, path_id, user) == ""
        outline = await paths.outline(path_id)
        assert names_of(outline) == ["Tự viết"]
        assert outline["parts"][0]["concepts"][0]["sources"] == []
        assert await paths.documents(path_id) == []

    run(work)


def test_a_path_deleted_while_it_is_built_is_let_go(owner, model, embedding):
    async def work():
        paths, path_id, user = await a_path(owner, ("sach.md", BOOK.encode()))
        with user_context(user):
            original = paths.save_outline

            async def gone(*args):
                await paths.delete(path_id)
                return await original(*args)

            paths.save_outline = gone
            assert await build(paths, path_id, user) == "gone"
        assert await paths.get(path_id) is None

    run(work)
