"""A learning path's materials: chosen when it is made, read by its tutor, kept with it."""

from __future__ import annotations

import pytest

from masterly.api.routers import learning_paths
from masterly.runtime import orchestrator
from tests.api.test_chat_ws import V, _login, _until, client  # noqa: F401
from tests.conftest import new_owner

URL = "/api/v1/learning-paths"


@pytest.fixture
def seen(monkeypatch):
    """What each turn was given to read."""
    manifests: list[str] = []

    async def name(_goal, **_kwargs):
        return ""

    async def turn(context):
        from masterly.core.stream import StreamEvent, StreamEventType

        manifests.append(context.source_manifest or "")
        yield StreamEvent(type=StreamEventType.CONTENT, content="Hello")
        yield StreamEvent(type=StreamEventType.DONE, metadata={"status": "completed"})

    monkeypatch.setattr(learning_paths, "suggest_path_name", name)
    monkeypatch.setattr(orchestrator, "run_turn", turn)
    return manifests


def _upload(client, name="notes.md", data=b"# Derivatives"):
    return client.post("/api/v1/attachments", files={"file": (name, data)}).json()


def _ask(client, **target):
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "start_turn", "content": "Hi", **target, **V})
        events = _until(ws, "done", "error")
    return events[0].get("session_id")


def test_sources_are_kept_read_and_discarded_with_the_path(client, seen):  # noqa: F811
    _login(client, new_owner())
    talk = _ask(client)
    notes = _upload(client)
    made = client.post(
        URL, json={"goal": "Learn calculus", "sources": [{"kind": "file", "id": notes["id"]}]}
    )
    assert made.status_code == 201
    sources = made.json()["sources"]
    assert [(s["kind"], s["position"]) for s in sources] == [("goal", 0), ("file", 1)]
    assert sources[0]["excerpt"] == "Learn calculus" and sources[1]["label"] == "notes.md"

    studied = _ask(client, path_id=made.json()["id"])
    manifest = seen[-1]
    assert "chose for this learning path" in manifest and "at-1: notes.md" in manifest
    assert "Attached to this conversation" not in manifest

    assert client.delete(f"{URL}/{made.json()['id']}").json() == {"deleted": True}
    assert client.get(f"/api/v1/attachments/{notes['id']}").status_code == 404
    # Its own conversation goes; another one is not touched.
    assert client.get(f"/api/v1/sessions/{studied}").status_code == 404
    assert client.get(f"/api/v1/sessions/{talk}").status_code == 200


def test_a_source_a_question_used_stays_when_the_path_goes(client, seen):  # noqa: F811
    _login(client, new_owner())
    notes = _upload(client)
    path = client.post(
        URL, json={"goal": "Learn calculus", "sources": [{"kind": "file", "id": notes["id"]}]}
    ).json()
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "start_turn", "content": "Hi", "attachments": [notes["id"]], **V})
        _until(ws, "done")
    assert "Attached to this conversation by the user:\n- at-1: notes.md" in seen[-1]
    sheet = _upload(client, "sheet.md")
    with client.websocket_connect("/ws") as ws:
        ws.send_json(
            {"type": "start_turn", "content": "Hi", "attachments": [sheet["id"]], "path_id": path["id"], **V}
        )
        _until(ws, "done")
    client.delete(f"{URL}/{path['id']}")
    assert client.get(f"/api/v1/attachments/{notes['id']}").status_code == 200
    # Attached in one of the path's own conversations: it goes with them.
    assert client.get(f"/api/v1/attachments/{sheet['id']}").status_code == 404


def test_sources_that_cannot_be_kept_are_refused(client, seen):  # noqa: F811
    _login(client, new_owner())
    png = b"\x89PNG\r\n\x1a\n" + b"\0" * 32
    image = _upload(client, "a.png", png)
    for choice, code in (
        ({"kind": "file", "id": "0" * 32}, "attachment_not_found"),
        ({"kind": "file", "id": image["id"]}, "not_a_document"),
    ):
        refused = client.post(URL, json={"goal": "x", "sources": [choice]})
        assert (refused.status_code, refused.json()["detail"]) == (422, code)
    # A conversation is not a source.
    talk = {"kind": "chat", "id": "00000000-0000-0000-0000-000000000000"}
    assert client.post(URL, json={"goal": "x", "sources": [talk]}).status_code == 422
    too_many = [{"kind": "file", "id": image["id"]}] * 17
    assert client.post(URL, json={"goal": "x", "sources": too_many}).status_code == 422
    assert client.get(URL).json()["paths"] == []


@pytest.fixture
def given(monkeypatch, seen):
    """The knowledge each turn was given, with a fake embedding model."""
    from masterly.api.routers import knowledge
    from masterly.services.knowledge import processing

    async def embed(texts):
        return [[1.0, 0.0, float(len(text))] for text in texts]

    def current():
        return ("fake:model:3", embed)

    async def none() -> int:
        return 0

    monkeypatch.setattr(processing, "current_embedding", current)
    monkeypatch.setattr(knowledge, "current_embedding", current)
    monkeypatch.setattr(processing, "resume_processing", none)
    turns: list = []

    async def turn(context):
        from masterly.core.stream import StreamEvent, StreamEventType

        turns.append((context.knowledge_manifest, context.runtime.knowledge))
        yield StreamEvent(type=StreamEventType.CONTENT, content="Hello")
        yield StreamEvent(type=StreamEventType.DONE, metadata={"status": "completed"})

    monkeypatch.setattr(orchestrator, "run_turn", turn)
    return turns


def _base(client, name, *files):
    base = client.post("/api/v1/knowledge-bases", json={"name": name}).json()
    if not files:
        return base["id"], []
    sent = client.post(
        f"/api/v1/knowledge-bases/{base['id']}/documents",
        files=[("files", (file, f"# {file}".encode(), "text/markdown")) for file in files],
    ).json()
    return base["id"], [document["id"] for document in sent["documents"]]


def test_knowledge_bases_are_sources_the_tutor_searches(client, given):  # noqa: F811
    _login(client, new_owner())
    calculus, (limits, _) = _base(client, "Giải tích", "gioi-han.md", "dao-ham.md")
    algebra, (matrices,) = _base(client, "Đại số", "ma-tran.md")
    made = client.post(
        URL,
        json={
            "goal": "Learn calculus",
            "sources": [
                {"kind": "knowledge_base", "id": calculus},
                # Covered by the whole base above.
                {"kind": "knowledge_base", "id": calculus, "document": limits},
                {"kind": "knowledge_base", "id": algebra, "document": matrices},
                {"kind": "knowledge_base", "id": algebra, "document": matrices},
            ],
        },
    )
    assert made.status_code == 201
    sources = made.json()["sources"][1:]
    assert [(s["label"], s["source_id"], s["position"]) for s in sources] == [
        ("Giải tích", calculus, 1),
        ("ma-tran.md", algebra, 2),
    ]
    assert sources[1]["metadata"] == {
        "knowledge_base": "Đại số",
        "document_id": matrices,
        "path": "ma-tran.md",
    }

    _ask(client, path_id=made.json()["id"])
    manifest, chosen = given[-1]
    assert [base.name for base in chosen.bases] == ["Giải tích", "Đại số"]
    assert chosen.for_path and chosen.only == {algebra: [matrices]}
    assert "for this learning path's materials" in manifest
    assert "gioi-han.md" in manifest and "This path uses only: ma-tran.md." in manifest

    # Deleting the path leaves the knowledge bases alone.
    client.delete(f"{URL}/{made.json()['id']}")
    assert client.get(f"/api/v1/knowledge-bases/{calculus}").status_code == 200


def test_knowledge_sources_that_are_not_mine_are_refused(client, given):  # noqa: F811
    _login(client, new_owner())
    mine, (document,) = _base(client, "Mine", "a.md")
    other, _ = _base(client, "Other")
    for choice, code in (
        ({"kind": "knowledge_base", "id": "00000000-0000-0000-0000-000000000000"}, "knowledge_base_not_found"),
        ({"kind": "knowledge_base", "id": other, "document": document}, "document_not_found"),
    ):
        refused = client.post(URL, json={"goal": "x", "sources": [choice]})
        assert (refused.status_code, refused.json()["detail"]) == (422, code)

    _login(client, new_owner())
    refused = client.post(URL, json={"goal": "x", "sources": [{"kind": "knowledge_base", "id": mine}]})
    assert (refused.status_code, refused.json()["detail"]) == (422, "knowledge_base_not_found")


@pytest.fixture
def read(monkeypatch):
    """What each turn listed, and what it read of its first material."""
    turns: list[tuple[str, str]] = []

    async def name(_goal, **_kwargs):
        return ""

    async def turn(context):
        from masterly.core.stream import StreamEvent, StreamEventType

        shelf = context.runtime.attachments
        text = (await shelf.read("at-1"))[1] if shelf is not None else ""
        turns.append((context.source_manifest or "", text))
        yield StreamEvent(type=StreamEventType.CONTENT, content="Hello")
        yield StreamEvent(type=StreamEventType.DONE, metadata={"status": "completed"})

    monkeypatch.setattr(learning_paths, "suggest_path_name", name)
    monkeypatch.setattr(orchestrator, "run_turn", turn)
    return turns


def test_a_note_is_read_as_it_is_at_each_turn(client, read):  # noqa: F811
    _login(client, new_owner())
    note = client.post("/api/v1/notes", json={"content": "# Giới hạn\nlim x→0"}).json()
    made = client.post(URL, json={"goal": "Học giải tích", "sources": [{"kind": "note", "id": note["id"]}]})
    assert made.status_code == 201
    source = made.json()["sources"][1]
    assert (source["kind"], source["source_id"], source["label"]) == ("note", note["id"], "Giới hạn")
    path_id = made.json()["id"]

    _ask(client, path_id=path_id)
    manifest, text = read[-1]
    assert "at-1: Giới hạn.md (md, 18 characters)" in manifest
    assert text.startswith("# Giới hạn\nlim x→0")

    client.patch(f"/api/v1/notes/{note['id']}", json={"content": "# Giới hạn\nđã sửa"})
    _ask(client, path_id=path_id)
    assert read[-1][1].startswith("# Giới hạn\nđã sửa")

    # An emptied note has nothing to read; the path keeps it and the note survives the path.
    client.patch(f"/api/v1/notes/{note['id']}", json={"content": " "})
    _ask(client, path_id=path_id)
    assert "Giới hạn" not in read[-1][0]
    client.delete(f"{URL}/{path_id}")
    assert client.get(f"/api/v1/notes/{note['id']}").status_code == 200


def test_a_note_that_is_not_mine_is_refused(client, read):  # noqa: F811
    _login(client, new_owner())
    note = client.post("/api/v1/notes", json={"content": "riêng"}).json()
    _login(client, new_owner())
    for note_id in (note["id"], "nope"):
        refused = client.post(URL, json={"goal": "x", "sources": [{"kind": "note", "id": note_id}]})
        assert (refused.status_code, refused.json()["detail"]) == (422, "note_not_found")
