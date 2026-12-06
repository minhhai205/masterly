"""Reading conversations through the API, as the signed-in account only."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient
import pytest

from masterly.db.engine import dispose_engine
from masterly.services.session.store import ChatStore
from tests.conftest import new_learner, new_owner


@pytest.fixture(scope="module")
def app():
    from masterly.api.main import app as fastapi_app

    return fastapi_app


def _seed(account) -> tuple[str, int]:
    """One conversation with a finished question and answer."""

    async def work():
        try:
            store = ChatStore(account.id)
            sid = (await store.create_session("Leaves"))["id"]
            await store.add_message(sid, "user", "How do leaves make sugar?")
            turn = await store.begin_turn(sid, "chat")
            await store.append_events(turn["id"], [{"type": "content", "content": "Light"}, {"type": "done"}])
            answer = await store.add_message(sid, "assistant", "With light.")
            await store.link_turn_message(turn["id"], answer)
            await store.transition_turn(turn["id"], "completed")
            return sid, answer
        finally:
            await dispose_engine()

    return asyncio.run(work())


def _login(client: TestClient, email: str, password: str) -> None:
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200


def test_conversations_need_a_session(app, needs_db):
    with TestClient(app) as client:
        assert client.get("/api/v1/sessions").status_code == 401


def test_an_account_lists_opens_and_replays_its_conversation(app, needs_db):
    owner = new_owner()
    sid, answer = _seed(owner)
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")

        listed = client.get("/api/v1/sessions").json()["sessions"]
        assert [(s["id"], s["title"], s["message_count"]) for s in listed] == [(sid, "Leaves", 2)]

        session = client.get(f"/api/v1/sessions/{sid}").json()
        assert [m["content"] for m in session["messages"]] == [
            "How do leaves make sugar?",
            "With light.",
        ]
        assert session["active_turns"] == []

        trace = client.get(f"/api/v1/sessions/{sid}/messages/{answer}/events").json()
        assert [e["type"] for e in trace["events"]] == ["content", "done"]

        found = client.get("/api/v1/sessions/search", params={"q": "sugar"}).json()
        assert found["total"] == 1


def test_archive_and_restore(app, needs_db):
    owner = new_owner()
    sid, _answer = _seed(owner)
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        assert client.post(f"/api/v1/sessions/{sid}/archive").json() == {"archived": True}
        assert client.get("/api/v1/sessions").json()["sessions"] == []
        archived = client.get("/api/v1/sessions/archived").json()["sessions"]
        assert [s["id"] for s in archived] == [sid]
        # Still readable, and back where it was once restored.
        assert client.get(f"/api/v1/sessions/{sid}").json()["archived_at"] is not None
        assert client.post(f"/api/v1/sessions/{sid}/restore").status_code == 200
        assert [s["id"] for s in client.get("/api/v1/sessions").json()["sessions"]] == [sid]
        assert client.get("/api/v1/sessions/archived").json()["sessions"] == []


def test_another_account_gets_not_found(app, needs_db):
    owner = new_owner()
    sid, answer = _seed(owner)
    learner = new_learner(owner.group_id)
    with TestClient(app) as client:
        _login(client, learner.email, "learner-pass")
        assert client.get("/api/v1/sessions").json()["sessions"] == []
        assert client.get(f"/api/v1/sessions/{sid}").status_code == 404
        assert client.post(f"/api/v1/sessions/{sid}/archive").status_code == 404
        assert client.post(f"/api/v1/sessions/{sid}/restore").status_code == 404
        assert client.get(f"/api/v1/sessions/{sid}/messages/{answer}/events").status_code == 404


def test_rename_and_delete(app, needs_db):
    owner = new_owner()
    sid, _answer = _seed(owner)
    other, _ = _seed(owner)
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        assert client.patch(f"/api/v1/sessions/{sid}", json={"title": "  Lá cây "}).json() == {
            "title": "Lá cây"
        }
        assert client.get(f"/api/v1/sessions/{sid}").json()["title"] == "Lá cây"
        assert client.patch(f"/api/v1/sessions/{sid}", json={"title": "   "}).status_code == 422
        assert client.patch(f"/api/v1/sessions/{sid}", json={"title": "x" * 101}).status_code == 422

        assert client.delete(f"/api/v1/sessions/{sid}").json() == {"deleted": True}
        assert client.get(f"/api/v1/sessions/{sid}").status_code == 404
        assert client.delete(f"/api/v1/sessions/{sid}").status_code == 404
        assert [s["id"] for s in client.get("/api/v1/sessions").json()["sessions"]] == [other]


def test_deleting_a_conversation_discards_what_only_it_used(app, needs_db):
    owner = new_owner()

    def upload(client, name):
        return client.post("/api/v1/attachments", files={"file": (name, b"# Notes")}).json()

    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        alone, shared, source = (upload(client, name) for name in ("a.md", "b.md", "c.md"))
        made = client.post(
            "/api/v1/learning-paths",
            json={"goal": "Learn", "sources": [{"kind": "file", "id": source["id"]}]},
        )
        assert made.status_code == 201

    async def seed():
        try:
            store = ChatStore(owner.id)
            doomed = (await store.create_session("Doomed"))["id"]
            await store.add_message(doomed, "user", "Q", attachments=[alone, shared, source])
            kept = (await store.create_session("Other"))["id"]
            await store.add_message(kept, "user", "Q", attachments=[shared])
            return doomed
        finally:
            await dispose_engine()

    doomed = asyncio.run(seed())
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        assert client.delete(f"/api/v1/sessions/{doomed}").json() == {"deleted": True}
        assert client.get(f"/api/v1/attachments/{alone['id']}").status_code == 404
        assert client.get(f"/api/v1/attachments/{shared['id']}").status_code == 200
        # A learning path's source stays though its question went.
        assert client.get(f"/api/v1/attachments/{source['id']}").status_code == 200


def test_another_account_cannot_rename_or_delete(app, needs_db):
    owner = new_owner()
    sid, _answer = _seed(owner)
    learner = new_learner(owner.group_id)
    with TestClient(app) as client:
        _login(client, learner.email, "learner-pass")
        assert client.patch(f"/api/v1/sessions/{sid}", json={"title": "Mine"}).status_code == 404
        assert client.delete(f"/api/v1/sessions/{sid}").status_code == 404
