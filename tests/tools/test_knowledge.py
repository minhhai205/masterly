"""The knowledge tools: search the chosen bases with citable passages, list their documents."""

from __future__ import annotations

import asyncio

from masterly.agents.loop.agent_loop import with_transient_messages
from masterly.core.citations import CitationLedger
from masterly.services.knowledge.chat import ChatKnowledge, chosen_ids
from masterly.services.knowledge.search import SearchResult
from masterly.services.knowledge.store import BaseRecord, ChunkHit, DocumentRecord
from masterly.tools import knowledge as tools
from masterly.tools.knowledge import KnowledgeFilesTool, KnowledgeSearchTool, document_url


def base(name: str, base_id: str = "b1") -> BaseRecord:
    return BaseRecord(base_id, "w", name, False, "m", [], 0.0)


def document(name: str, folder: str = "", status: str = "ready") -> DocumentRecord:
    return DocumentRecord("d-" + name, "b1", folder, name, "", 1, status, "", 100, 0, "", 0, 0)


class Store:
    def __init__(self, documents=(), images=None):
        self.documents = list(documents)
        self.images = images or {}

    async def list_documents(self, base_id):
        return self.documents

    async def read_image(self, document_id, sha):
        return self.images.get(sha)


def knowledge(*bases, store=None, vision=False) -> ChatKnowledge:
    return ChatKnowledge(store or Store(), list(bases), vision=vision)


def found(monkeypatch, *hits, problem=""):
    async def search(store, base, query, **_):
        return SearchResult(list(hits), problem)

    monkeypatch.setattr(tools, "search_base", search)


def search(**kwargs):
    return asyncio.run(KnowledgeSearchTool().execute(**kwargs))


def test_passages_are_numbered_with_their_page(monkeypatch):
    found(
        monkeypatch,
        ChunkHit("c1", "d1", "giao-trinh.pdf", "Định lý [2] Pitago", {"page": 3, "page_end": 4}, 1),
        ChunkHit("c2", "d2", "ghi-chu.md", "Bình phương cạnh huyền", {}, 0.5),
    )
    ledger = CitationLedger([{"number": 1, "url": "https://a.example", "title": "A"}])

    result = search(
        query="Pitago", knowledge_base="toán", _knowledge=knowledge(base("Toán")), _citations=ledger
    )

    assert result.success
    assert "[2] giao-trinh.pdf, pages 3–4\nĐịnh lý  Pitago" in result.content
    assert "[3] ghi-chu.md\nBình phương" in result.content
    first = result.sources[0]
    assert first["type"] == "document" and first["number"] == 2
    assert first["url"] == document_url("b1", "d1", 3) == "/documents/b1?document=d1&page=3"
    assert (first["page"], first["page_end"], first["title"]) == (3, 4, "giao-trinh.pdf")
    # The same page found again keeps its number.
    again = search(query="x", knowledge_base="Toán", _knowledge=knowledge(base("Toán")), _citations=ledger)
    assert [s["number"] for s in again.sources] == [2, 3]


def test_the_base_is_one_of_the_chosen(monkeypatch):
    found(monkeypatch, ChunkHit("c1", "d1", "a.pdf", "x", {}, 1))

    wrong = search(query="x", knowledge_base="Hóa", _knowledge=knowledge(base("Toán"), base("Lý", "b2")))
    only = search(query="x", _knowledge=knowledge(base("Toán")))
    none = search(query="x", knowledge_base="Toán", _knowledge=None)

    assert not wrong.success and '"Toán", "Lý"' in wrong.content
    assert only.success
    assert not none.success


def test_a_base_that_cannot_be_searched_says_why(monkeypatch):
    found(monkeypatch, problem="not_ready")
    assert "reprocess" in search(query="x", _knowledge=knowledge(base("Toán"))).content
    found(monkeypatch, problem="failed")
    assert not search(query="x", _knowledge=knowledge(base("Toán"))).success
    found(monkeypatch)
    nothing = search(query="x", _knowledge=knowledge(base("Toán")))
    assert nothing.success and "Nothing" in nothing.content and nothing.sources == []


def test_pictures_go_to_a_model_that_reads_them(monkeypatch):
    found(
        monkeypatch,
        ChunkHit("c1", "d1", "a.pdf", "[Figure, page 2] a graph", {"page": 2, "image": "s1"}, 1),
        ChunkHit("c2", "d1", "a.pdf", "[Figure, page 3] a tree", {"page": 3, "image": "s2"}, 1),
        ChunkHit("c3", "d1", "a.pdf", "[Figure, page 4] a cycle", {"page": 4, "image": "s3"}, 1),
    )
    store = Store(images={sha: (b"jpg", "image/jpeg") for sha in ("s1", "s2", "s3")})

    seen = search(query="x", _knowledge=knowledge(base("Toán"), store=store, vision=True))
    blind = search(query="x", _knowledge=knowledge(base("Toán"), store=store))

    parts = seen.model_message["content"]
    assert [p["type"] for p in parts] == ["text", "image_url", "text", "image_url"]
    assert parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert blind.model_message is None and "cannot see images" in blind.content


def test_files_are_listed_with_counts_and_filtered():
    store = Store(
        [
            document("a.pdf", "Chương 1"),
            document("b.pdf"),
            document("ghi-chu.md", status="processing"),
        ]
    )
    chosen = knowledge(base("Toán"), store=store)

    listed = asyncio.run(KnowledgeFilesTool().execute(knowledge_base="Toán", _knowledge=chosen))
    pdfs = asyncio.run(
        KnowledgeFilesTool().execute(knowledge_base="Toán", pattern="*.pdf", _knowledge=chosen)
    )

    assert "3 documents (2 searchable, 1 still being processed)" in listed.content
    assert "1. Chương 1/a.pdf" in listed.content and "3. ghi-chu.md [processing]" in listed.content
    assert 'Matching "*.pdf": 2.' in pdfs.content and "ghi-chu" not in pdfs.content


def test_the_system_prompt_lists_the_chosen_bases():
    chosen = knowledge(base("Toán"), base("Lý", "b2"))
    chosen.documents = {"b1": [document(f"{n}.pdf") for n in range(25)]}

    inventory = chosen.inventory()

    assert '- "Toán": 25 documents' in inventory and '- "Lý": no documents yet' in inventory
    assert "0.pdf; 1.pdf" in inventory and "(and 5 more: knowledge_files" in inventory
    assert "24.pdf" not in inventory


def test_a_path_uses_its_bases_whole_or_in_part():
    from masterly.learning.models import TopicSource, TopicSourceKind
    from masterly.services.knowledge.chat import path_bases

    def kb(position, base_id, document="", available=True):
        return TopicSource(
            id=f"s{position}",
            kind=TopicSourceKind.KNOWLEDGE_BASE,
            source_id=base_id,
            label="x",
            position=position,
            available=available,
            metadata={"document_id": document} if document else {},
        )

    sources = [
        TopicSource(id="g", kind=TopicSourceKind.GOAL, label="goal"),
        kb(3, "b2", "d-x"),
        kb(1, "b1", "d-a.pdf"),
        kb(2, "b1"),
        kb(4, "b2", "d-y"),
        kb(5, "b3", available=False),
    ]
    assert path_bases(sources) == (["b1", "b2"], {"b2": ["d-x", "d-y"]})

    chosen = knowledge(base("Toán"))
    chosen.for_path, chosen.only = True, {"b1": ["d-b.pdf"]}
    chosen.documents = {"b1": [document("a.pdf"), document("b.pdf", "Chương 2")]}
    inventory = chosen.inventory()
    assert "for this learning path's materials" in inventory
    assert "This path uses only: Chương 2/b.pdf." in inventory and "a.pdf" not in inventory


def test_a_conversation_that_never_chose_has_no_choice():
    assert chosen_ids({}) is None
    assert chosen_ids({"knowledge_bases": []}) == []
    assert chosen_ids({"knowledge_bases": ["a", 3, "b"]}) == ["a", "b"]


def test_pictures_join_the_request_after_their_batch_only():
    messages = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "tool_calls": [{"id": "t1"}, {"id": "t2"}]},
        {"role": "tool", "tool_call_id": "t1", "content": "a"},
        {"role": "tool", "tool_call_id": "t2", "content": "b"},
    ]
    picture = {"role": "user", "content": [{"type": "image_url"}], "_after_tool_call_id": "t1"}

    request = with_transient_messages(messages, [picture])

    assert [m["role"] for m in request] == ["user", "assistant", "tool", "tool", "user"]
    assert "_after_tool_call_id" not in request[-1]
    assert len(messages) == 4


def test_the_tools_mount_only_with_chosen_bases(monkeypatch):
    from masterly.agents.chat.agentic_pipeline import AgenticChatPipeline
    from masterly.core.context import TurnRuntimeContext, UnifiedContext
    from masterly.services.llm.config import LLMConfig

    monkeypatch.setattr(
        "masterly.agents.loop.pipeline.get_llm_config",
        lambda: LLMConfig(model="m", api_key="k", binding="openai"),
    )
    chat = AgenticChatPipeline(language="en")
    plain = UnifiedContext(session_id="s", user_message="q", runtime=TurnRuntimeContext())
    chosen = UnifiedContext(
        session_id="s",
        user_message="q",
        runtime=TurnRuntimeContext(knowledge=knowledge(base("Toán"))),
    )

    assert not tools.KNOWLEDGE_TOOLS & set(chat._compose_enabled_tools(plain))
    assert tools.KNOWLEDGE_TOOLS <= set(chat._compose_enabled_tools(chosen))
    added = chat._augment_tool_kwargs("knowledge_search", {"query": "x"}, chosen)
    assert added["_knowledge"] is chosen.runtime.knowledge and "_citations" in added
