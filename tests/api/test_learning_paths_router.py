"""Learning paths through the API, as the signed-in account only."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient
import pytest

from masterly.services.knowledge import concepts, processing
from masterly.services.learning_paths import building, choosing, merging, relating, searching
from tests.conftest import new_learner, new_owner
from tests.services.learning_paths.helpers import FakeModel

URL = "/api/v1/learning-paths"
BOOK = "# Ngăn xếp\n\nNgăn xếp vào sau ra trước.\n\n# Hàng đợi\n\nHàng đợi vào trước ra trước.\n"


@pytest.fixture(scope="module")
def app():
    from masterly.api.main import app as fastapi_app

    return fastapi_app


@pytest.fixture
def world(monkeypatch):
    """A model that teaches what each section is titled, and an embedding model."""
    from masterly.api.routers import knowledge, learning_paths

    fake = FakeModel().install(monkeypatch, concepts, merging, relating, choosing, searching)

    def concepts_of(prompt):
        if "<section>" in prompt:
            return [
                {"name": name, "role": "definition", "quote": f"{name} vào", "ideas": []}
                for name in ("Ngăn xếp", "Hàng đợi")
                if f"{name} vào" in prompt
            ]
        return [] if "Concepts:\n" in prompt else [{"name": "Tự viết", "ideas": []}]

    fake.answers = {"concepts": concepts_of}
    state = {"on": True, "model": fake}

    async def embed(texts):
        return [[1.0, float(len(text)), 0.5] for text in texts]

    async def name(goal, **_kwargs):
        return "Cấu trúc dữ liệu" if "dữ liệu" in goal else ""

    def current():
        return ("fake:m:3", embed) if state["on"] else None

    for module in (processing, building, knowledge, learning_paths):
        monkeypatch.setattr(module, "current_embedding", current)
    monkeypatch.setattr(building, "POLL_SECONDS", 0.02)
    monkeypatch.setattr(searching, "web_search", lambda query, **_: {"error_code": "off"})
    monkeypatch.setattr(learning_paths, "suggest_path_name", name)
    return state


def _login(client, email, password="owner-pass"):
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200


def _built(client, path_id):
    for _ in range(400):
        path = client.get(f"{URL}/{path_id}").json()
        if not path["stage"]:
            return path
        time.sleep(0.02)
    raise AssertionError(f"still {path['stage']}")


def _upload(client, path_id, *names, library=""):
    return client.post(
        f"{URL}/{path_id}/documents",
        files=[("files", (name, BOOK.encode())) for name in names],
        data={"library_id": library},
    )


def test_paths_need_a_session(app, needs_db):
    with TestClient(app) as client:
        assert client.get(URL).status_code == 401


def test_from_files_to_an_agreed_path(app, needs_db, world):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email)
        made = client.post(
            URL, json={"goal": "Học cấu trúc dữ liệu", "prior_knowledge": " đã biết mảng ", "build": False}
        )
        assert made.status_code == 201
        path = made.json()
        assert (path["name"], path["status"], path["stage"]) == ("Cấu trúc dữ liệu", "draft", "")
        assert path["prior_knowledge"] == "đã biết mảng"

        first = _upload(client, path["id"], "a.md", "b.exe").json()
        assert len(first["documents"]) == 1 and first["refused"] == [{"name": "b.exe", "code": "unsupported"}]
        second = _upload(client, path["id"], "c.md", library=first["library_id"]).json()
        assert second["library_id"] == first["library_id"]

        assert client.post(f"{URL}/{path['id']}/build", json={}).status_code == 202
        path = _built(client, path["id"])
        assert path["error"] == ""
        assert [d["library"] for d in path["documents"]] == ["Cấu trúc dữ liệu"] * 2
        concepts_in = [c for part in path["outline"]["parts"] for c in part["concepts"]]
        # Taught by both files, once in the path.
        assert [c["name"] for c in concepts_in] == ["Ngăn xếp", "Hàng đợi"]
        assert [s["document"] for s in concepts_in[0]["sources"]] == ["a.md", "c.md"]

        base = client.get(f"/api/v1/knowledge-bases/{first['library_id']}").json()
        assert base["documents"][0]["used_by"] == ["Cấu trúc dữ liệu"]

        stack, queue = (c["id"] for c in concepts_in)
        body = {"revision": path["revision"], "parts": [{"name": "Một", "concepts": [queue]}]}
        changed = client.put(f"{URL}/{path['id']}/outline", json=body).json()
        assert [c["name"] for c in changed["outline"]["candidates"]] == ["Ngăn xếp"]
        stale = client.put(f"{URL}/{path['id']}/outline", json=body)
        assert (stale.status_code, stale.json()["detail"]) == (409, "changed")
        added = client.post(
            f"{URL}/{path['id']}/concepts", json={"revision": changed["revision"], "concepts": [stack]}
        ).json()
        assert [c["name"] for c in added["outline"]["parts"][0]["concepts"]] == ["Ngăn xếp", "Hàng đợi"]

        done = client.post(f"{URL}/{path['id']}/approve", json={"revision": added["revision"]}).json()
        assert done["status"] == "active" and added["study"] is None
        assert done["study"]["concepts"][stack]["status"] == "new" and done["study"]["due"] == 0
        assert done["study"]["current_part"] == done["outline"]["parts"][0]["id"]
        off = client.put(f"{URL}/{path['id']}/reminders", json={"on": False}).json()
        assert off["reminders"] is False
        assert client.get(f"{URL}/{path['id']}/progress").json() == off
        asked = client.get(f"{URL}/{path['id']}/concepts/{stack}/questions")
        assert asked.json() == {"questions": []}
        assert client.get(f"{URL}/{path['id']}/concepts/{path['id']}/questions").status_code == 404
        assert client.get(URL).json()["paths"][0]["study"] == {
            "total": 2, "passed": 0, "known": 0, "due": 0,
        }  # fmt: skip
        assert client.post(f"{URL}/{path['id']}/start-over").json()["status"] == "active"
        assert client.put(
            f"{URL}/{path['id']}/outline", json={**body, "revision": done["revision"]}
        ).json()["detail"] == "approved"

        renamed = client.patch(f"{URL}/{path['id']}", json={"name": " Tên  mới "}).json()
        assert renamed["name"] == "Tên mới"
        assert client.get(URL).json()["paths"][0]["concepts"] == 2
        assert client.delete(f"{URL}/{path['id']}").json() == {"deleted": True}
        assert client.get(f"{URL}/{path['id']}").status_code == 404
        assert client.get(f"{URL}/{path['id']}/progress").status_code == 404
        # The documents stay.
        assert len(client.get(f"/api/v1/knowledge-bases/{first['library_id']}").json()["documents"]) == 2


def test_a_goal_alone_builds_at_once(app, needs_db, world):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email)
        made = client.post(URL, json={"goal": "Đạo hàm. Cho kỳ thi"}).json()
        assert made["name"] == "Đạo hàm" and made["stage"]
        path = _built(client, made["id"])
        assert [c["name"] for p in path["outline"]["parts"] for c in p["concepts"]] == ["Tự viết"]


def test_files_need_an_embedding_model(app, needs_db, world):
    owner = new_owner()
    world["on"] = False
    with TestClient(app) as client:
        _login(client, owner.email)
        path = client.post(URL, json={"goal": "x", "build": False}).json()
        refused = _upload(client, path["id"], "a.md")
        assert (refused.status_code, refused.json()["detail"]) == (409, "embedding_not_set")


def test_a_build_is_stopped(app, needs_db, world):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email)

        async def never(goal, prior, language):
            import asyncio

            await asyncio.sleep(60)

        original = building.write_concepts
        building.write_concepts = never
        try:
            path = client.post(URL, json={"goal": "x"}).json()
            assert client.post(f"{URL}/{path['id']}/build", json={}).json()["detail"] == "building"
            stopped = client.post(f"{URL}/{path['id']}/stop").json()
        finally:
            building.write_concepts = original
        assert (stopped["stage"], stopped["error"]) == ("", "stopped")


def test_an_account_cannot_reach_anothers_path_or_documents(app, needs_db, world):
    owner = new_owner()
    learner = new_learner(owner.group_id)
    with TestClient(app) as client:
        _login(client, owner.email)
        path = client.post(URL, json={"goal": "x", "build": False}).json()
        document = _upload(client, path["id"], "a.md").json()["documents"][0]
        url = f"{URL}/{path['id']}"
        client.post("/api/auth/logout")
        _login(client, learner.email, "learner-pass")
        assert client.get(URL).json()["paths"] == []
        assert client.get(url).status_code == 404
        assert client.patch(url, json={"name": "y"}).status_code == 404
        assert client.delete(url).status_code == 404
        assert _upload(client, path["id"], "b.md").status_code == 404
        assert client.post(f"{url}/build", json={}).status_code == 404
        assert client.post(f"{url}/stop").status_code == 404
        assert client.put(f"{url}/outline", json={"revision": 1, "parts": []}).status_code == 404
        assert client.post(f"{url}/approve", json={"revision": 1}).status_code == 404
        taken = client.post(URL, json={"goal": "x", "documents": [document]})
        assert (taken.status_code, taken.json()["detail"]) == (422, "document_not_found")
