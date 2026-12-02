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
        URL,
        json={
            "goal": "Learn calculus",
            "sources": [{"kind": "file", "id": notes["id"]}, {"kind": "chat", "id": talk}],
        },
    )
    assert made.status_code == 201
    sources = made.json()["sources"]
    assert [(s["kind"], s["position"]) for s in sources] == [("goal", 0), ("file", 1), ("chat", 2)]
    assert sources[0]["excerpt"] == "Learn calculus" and sources[1]["label"] == "notes.md"
    assert sources[2]["metadata"] == {"session_id": talk}
    copy_id = sources[2]["source_id"]

    _ask(client, path_id=made.json()["id"])
    manifest = seen[-1]
    assert "chose for this learning path" in manifest
    assert "at-1: notes.md" in manifest and "at-2: Greeting (a past conversation" in manifest
    assert "Attached to this conversation" not in manifest

    assert client.delete(f"{URL}/{made.json()['id']}").json() == {"deleted": True}
    assert client.get(f"/api/v1/attachments/{notes['id']}").status_code == 404
    assert client.delete(f"/api/v1/attachments/{copy_id}").status_code == 404
    # The conversation itself is not touched.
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
    client.delete(f"{URL}/{path['id']}")
    assert client.get(f"/api/v1/attachments/{notes['id']}").status_code == 200


def test_sources_that_cannot_be_kept_are_refused(client, seen):  # noqa: F811
    _login(client, new_owner())
    png = b"\x89PNG\r\n\x1a\n" + b"\0" * 32
    image = _upload(client, "a.png", png)
    for choice, code in (
        ({"kind": "file", "id": "0" * 32}, "attachment_not_found"),
        ({"kind": "file", "id": image["id"]}, "not_a_document"),
        ({"kind": "chat", "id": "00000000-0000-0000-0000-000000000000"}, "conversation_not_found"),
    ):
        refused = client.post(URL, json={"goal": "x", "sources": [choice]})
        assert (refused.status_code, refused.json()["detail"]) == (422, code)
    too_many = [{"kind": "file", "id": image["id"]}] * 17
    assert client.post(URL, json={"goal": "x", "sources": too_many}).status_code == 422
    assert client.get(URL).json()["paths"] == []
