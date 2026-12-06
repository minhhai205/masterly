"""The owner's accounts page: list, create, remove learners of their own group only."""

from __future__ import annotations

import asyncio
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select

from masterly.db.engine import dispose_engine
from masterly.db.models import Account, Session, Turn, Workspace
from masterly.services.attachments.store import AttachmentStore
from masterly.services.session.store import ChatStore
from tests.conftest import new_learner, new_owner, run_in_db

URL = "/api/v1/accounts"


@pytest.fixture(scope="module")
def app():
    from masterly.api.main import app as fastapi_app

    return fastapi_app


def _login(client: TestClient, email: str, password: str) -> int:
    return client.post("/api/auth/login", json={"email": email, "password": password}).status_code


def _email(tag: str) -> str:
    return f"{tag}-{uuid.uuid4().hex[:8]}@example.com"


def test_only_the_owner_reaches_the_accounts(app, needs_db):
    owner = new_owner()
    learner = new_learner(owner.group_id)
    with TestClient(app) as client:
        assert client.get(URL).status_code == 401
        assert _login(client, learner.email, "learner-pass") == 200
        assert client.get(URL).status_code == 403
        assert client.post(URL, json={"email": _email("x"), "password": "secret-pass"}).status_code == 403
        assert client.delete(f"{URL}/{owner.id}").status_code == 403


def test_the_owner_creates_a_learner_who_signs_in_at_once(app, needs_db):
    owner = new_owner()
    email = _email("new")
    with TestClient(app) as client:
        assert _login(client, owner.email, "owner-pass") == 200
        listed = client.get(URL).json()["accounts"]
        assert [(row["id"], row["role"], row["you"]) for row in listed] == [(str(owner.id), "owner", True)]

        created = client.post(URL, json={"email": f"  {email.upper()} ", "password": "first-pass"})
        assert created.status_code == 201
        account = created.json()["account"]
        assert account["role"] == "learner" and account["you"] is False
        assert account["email"].lower() == email
        assert account["display_name"] and account["created_at"]
        listed = client.get(URL).json()["accounts"]
        assert [row["id"] for row in listed] == [str(owner.id), account["id"]]

    with TestClient(app) as client:
        assert _login(client, email, "first-pass") == 200
        status = client.get("/api/auth/status").json()
        assert status["role"] == "learner" and not status["is_owner"]
        # Their own default learning space holds their first conversation.
        assert client.get("/api/v1/sessions").status_code == 200

    async def workspaces(session):
        return await session.scalar(
            select(func.count()).select_from(Workspace).where(Workspace.account_id == uuid.UUID(account["id"]))
        )

    assert run_in_db(workspaces) == 1


def test_an_email_is_taken_across_every_group(app, needs_db):
    owner = new_owner()
    elsewhere = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        for email in (elsewhere.email, elsewhere.email.upper(), owner.email):
            assert client.post(URL, json={"email": email, "password": "secret-pass"}).status_code == 409
        for body in (
            {"email": "not-an-email", "password": "secret-pass"},
            {"email": _email("short"), "password": "1234567"},
            {"email": _email("long"), "password": "x" * 73},
            {"email": _email("role"), "password": "secret-pass", "role": "owner"},
        ):
            assert client.post(URL, json=body).status_code == 422
        assert len(client.get(URL).json()["accounts"]) == 1


def _seed(account) -> tuple[str, str]:
    """A conversation with an answer still being written, and an uploaded file."""

    async def work():
        try:
            store = ChatStore(account.id)
            sid = (await store.create_session("Leaves"))["id"]
            await store.add_message(sid, "user", "How do leaves make sugar?")
            await store.begin_turn(sid, "chat")
            files = AttachmentStore(str(account.group_id), str(account.id))
            record = await files.add_file("notes.md", b"# Notes\n\nLight.")
            return sid, record.id
        finally:
            await dispose_engine()

    return asyncio.run(work())


def _attachment(account, attachment_id: str):
    async def work():
        return await AttachmentStore(str(account.group_id), str(account.id)).get(attachment_id)

    return asyncio.run(work())


def test_removing_a_learner_takes_everything_theirs(app, needs_db):
    owner = new_owner()
    gone = new_learner(owner.group_id)
    kept = new_learner(owner.group_id)
    sid, attachment = _seed(gone)
    _, other = _seed(kept)
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        assert client.delete(f"{URL}/{gone.id}").json() == {"deleted": True}
        assert [row["id"] for row in client.get(URL).json()["accounts"]] == [str(owner.id), str(kept.id)]
        assert client.delete(f"{URL}/{gone.id}").status_code == 404

    with TestClient(app) as client:
        assert _login(client, gone.email, "learner-pass") == 401

    async def left(session):
        return (
            await session.scalar(select(func.count()).select_from(Account).where(Account.id == gone.id)),
            await session.scalar(select(func.count()).select_from(Session).where(Session.id == uuid.UUID(sid))),
            await session.scalar(
                select(func.count()).select_from(Turn).where(Turn.session_id == uuid.UUID(sid))
            ),
        )

    assert run_in_db(left) == (0, 0, 0)
    assert _attachment(gone, attachment) is None
    assert _attachment(kept, other) is not None


def test_the_owner_cannot_remove_themselves_or_another_groups_account(app, needs_db):
    owner = new_owner()
    stranger = new_learner(new_owner().group_id)
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        assert client.delete(f"{URL}/{owner.id}").status_code == 400
        assert client.delete(f"{URL}/{stranger.id}").status_code == 404
        assert client.delete(f"{URL}/{uuid.uuid4()}").status_code == 404
        assert client.delete(f"{URL}/not-an-id").status_code == 404
    with TestClient(app) as client:
        assert _login(client, stranger.email, "learner-pass") == 200
