"""Knowledge bases through the API, as the signed-in account only."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient
import pytest

from masterly.api.routers import knowledge
from masterly.services.knowledge import processing
from tests.conftest import new_learner, new_owner

URL = "/api/v1/knowledge-bases"


@pytest.fixture(scope="module")
def app():
    from masterly.api.main import app as fastapi_app

    return fastapi_app


@pytest.fixture(autouse=True)
def no_resume(monkeypatch):
    """Documents other tests left processing are not taken up when the app starts here."""

    async def none() -> int:
        return 0

    monkeypatch.setattr(processing, "resume_processing", none)


@pytest.fixture
def embedding(monkeypatch):
    state = {"key": "fake:model:3"}

    async def embed(texts):
        return [[1.0, 0.0, float(len(text))] for text in texts]

    def current():
        return (state["key"], embed) if state["key"] else None

    monkeypatch.setattr(processing, "current_embedding", current)
    monkeypatch.setattr(knowledge, "current_embedding", current)
    return state


def _login(client, email, password):
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200


def _settled(client, base_id):
    for _ in range(100):
        body = client.get(f"{URL}/{base_id}").json()
        if all(d["status"] != "processing" for d in body["documents"]):
            return body
        time.sleep(0.05)
    raise AssertionError("documents still processing")


def test_bases_need_a_session(app, needs_db):
    with TestClient(app) as client:
        assert client.get(URL).status_code == 401


def test_upload_process_preview_and_delete(app, needs_db, embedding):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        listed = client.get(URL).json()
        assert listed["embedding_ready"] and listed["bases"] == []

        made = client.post(URL, json={"name": "Giải tích"})
        assert made.status_code == 201
        base_id = made.json()["id"]
        assert not client.get(URL).json()["bases"][0]["needs_reprocess"]
        assert client.post(URL, json={"name": "giải tích"}).json()["detail"] == "name_taken"

        sent = client.post(
            f"{URL}/{base_id}/documents",
            data={"folder": "Chương 1"},
            files=[
                ("files", ("dao-ham.md", "# Đạo hàm\n\nTốc độ thay đổi.".encode(), "text/markdown")),
                ("files", ("virus.exe", b"MZ", "application/octet-stream")),
                ("files", ("hong.pdf", b"broken", "application/pdf")),
            ],
        )
        assert sent.status_code == 201
        body = sent.json()
        assert [d["name"] for d in body["documents"]] == ["dao-ham.md", "hong.pdf"]
        assert body["refused"] == [{"name": "virus.exe", "code": "unsupported"}]

        settled = _settled(client, base_id)
        by_name = {d["name"]: d for d in settled["documents"]}
        assert by_name["dao-ham.md"]["status"] == "ready" and by_name["dao-ham.md"]["folder"] == "Chương 1"
        assert by_name["hong.pdf"]["status"] == "failed" and by_name["hong.pdf"]["error"] == "unreadable"
        assert settled["base"]["folders"] == ["Chương 1"] and settled["base"]["ready"] == 1
        assert settled["base"]["embedding_model"] == "fake:model:3"

        doc = by_name["dao-ham.md"]
        preview = client.get(f"{URL}/{base_id}/documents/{doc['id']}/file?preview=true")
        assert preview.text.startswith("# Đạo hàm")
        assert preview.headers["content-type"].startswith("text/plain")
        assert preview.headers["content-disposition"].startswith("inline")
        download = client.get(f"{URL}/{base_id}/documents/{doc['id']}/file")
        assert download.headers["content-disposition"].startswith("attachment")

        failed = by_name["hong.pdf"]
        assert client.post(f"{URL}/{base_id}/documents/{doc['id']}/retry").status_code == 409
        assert client.post(f"{URL}/{base_id}/documents/{failed['id']}/retry").json()["status"] == "processing"
        assert client.delete(f"{URL}/{base_id}/documents/{failed['id']}").json() == {"deleted": True}

        assert client.post(f"{URL}/{base_id}/folders", json={"path": "Chương 2"}).status_code == 200
        moved = client.post(f"{URL}/{base_id}/documents/{doc['id']}/move", json={"folder": "Chương 2"})
        assert moved.json()["folder"] == "Chương 2"
        folders = client.post(f"{URL}/{base_id}/folders/move", json={"path": "Chương 2", "into": "Chương 1"})
        assert folders.json()["folders"] == ["Chương 1", "Chương 1/Chương 2"]

        assert client.delete(f"{URL}/{base_id}").json() == {"deleted": True}
        assert client.get(URL).json()["bases"] == []


def test_a_picked_folder_keeps_its_structure(app, needs_db, embedding):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        base_id = client.post(URL, json={"name": "Giải tích"}).json()["id"]
        sent = client.post(
            f"{URL}/{base_id}/documents",
            data={"folder": "Môn", "paths": ["Bài 1/a.txt", "b.txt"]},
            files=[("files", ("a.txt", b"one", "text/plain")), ("files", ("b.txt", b"two", "text/plain"))],
        )
        assert [d["folder"] for d in sent.json()["documents"]] == ["Môn/Bài 1", "Môn"]
        _settled(client, base_id)


def test_a_changed_embedding_model_asks_for_reprocessing(app, needs_db, embedding):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        base_id = client.post(URL, json={"name": "Giải tích"}).json()["id"]
        files = [("files", ("a.txt", b"some text", "text/plain"))]
        client.post(f"{URL}/{base_id}/documents", files=files)
        _settled(client, base_id)

        embedding["key"] = "other:model:0"
        assert client.get(URL).json()["bases"][0]["needs_reprocess"]
        refused = client.post(f"{URL}/{base_id}/documents", files=files)
        assert (refused.status_code, refused.json()["detail"]) == (409, "needs_reprocess")

        assert client.post(f"{URL}/{base_id}/reprocess").json() == {"reprocessing": True}
        settled = _settled(client, base_id)
        assert [d["status"] for d in settled["documents"]] == ["ready"]
        assert not settled["base"]["needs_reprocess"]

        embedding["key"] = None
        listed = client.get(URL).json()
        assert not listed["embedding_ready"]
        assert client.post(f"{URL}/{base_id}/reprocess").json()["detail"] == "embedding_not_set"


def test_another_account_gets_not_found(app, needs_db, embedding):
    owner = new_owner()
    learner = new_learner(owner.group_id)
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        base_id = client.post(URL, json={"name": "Riêng"}).json()["id"]
        doc = client.post(
            f"{URL}/{base_id}/documents", files=[("files", ("a.txt", b"x y", "text/plain"))]
        ).json()["documents"][0]
        _settled(client, base_id)
        client.post("/api/auth/logout")
        _login(client, learner.email, "learner-pass")
        assert client.get(f"{URL}/{base_id}").status_code == 404
        assert client.get(f"{URL}/{base_id}/documents/{doc['id']}/file").status_code == 404
        assert client.delete(f"{URL}/{base_id}/documents/{doc['id']}").status_code == 404
        assert client.delete(f"{URL}/{base_id}").status_code == 404


def test_an_image_is_read_by_the_chat_model_and_shown_in_the_page(
    app, needs_db, embedding, monkeypatch
):
    from tests.services.knowledge.test_document_images import picture

    async def read(image):
        return "Sơ đồ khối của máy tính."

    monkeypatch.setattr(processing, "current_reader", lambda language="vi": (read, True))
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        base_id = client.post(URL, json={"name": "Giải tích"}).json()["id"]
        sent = client.post(
            f"{URL}/{base_id}/documents",
            files=[("files", ("so-do.png", picture(300, 200, fmt="PNG"), "image/png"))],
        )
        assert sent.json()["refused"] == []
        doc = _settled(client, base_id)["documents"][0]
        assert (doc["status"], doc["notes"]) == ("ready", {})

        shown = client.get(f"{URL}/{base_id}/documents/{doc['id']}/file?preview=true")
        assert shown.headers["content-type"] == "image/png"
        assert shown.headers["content-disposition"].startswith("inline")


def test_concepts_are_found_on_request_and_shown_by_section(app, needs_db, embedding, monkeypatch):
    from masterly.services.knowledge import concepts

    async def ask(kind, system, prompt, *, key, seconds=0):
        return [
            {
                "name": "Đạo hàm",
                "role": "definition",
                "quote": "Đạo hàm là tốc độ thay đổi",
                "ideas": [{"text": "tốc độ thay đổi", "quote": "là tốc độ thay đổi của hàm số"}],
            }
        ]

    monkeypatch.setattr(concepts, "ask_list", ask)
    owner = new_owner()
    learner = new_learner(owner.group_id)
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        base_id = client.post(URL, json={"name": "Giải tích"}).json()["id"]
        text = "# Đạo hàm\n\nĐạo hàm là tốc độ thay đổi của hàm số."
        client.post(f"{URL}/{base_id}/documents", files=[("files", ("a.md", text.encode(), "text/markdown"))])
        doc = _settled(client, base_id)["documents"][0]
        url = f"{URL}/{base_id}/documents/{doc['id']}/concepts"

        [section] = client.get(url).json()["sections"]
        assert (section["title"], section["status"], section["concepts"]) == ("Đạo hàm", "pending", [])

        assert client.post(url).status_code == 202
        for _ in range(100):
            body = client.get(url).json()
            if body["document"]["stage"] == "" and body["sections"][0]["status"] == "ready":
                break
            time.sleep(0.05)
        [section] = body["sections"]
        assert section["status"] == "ready"
        assert section["concepts"][0]["name"] == "Đạo hàm"
        assert section["concepts"][0]["ideas"][0]["text"] == "tốc độ thay đổi"

        _login(client, learner.email, "learner-pass")
        assert client.get(url).status_code == 404 and client.post(url).status_code == 404


def test_no_upload_without_an_embedding_model(app, needs_db, embedding):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        base_id = client.post(URL, json={"name": "Hóa"}).json()["id"]
        embedding["key"] = ""
        sent = client.post(f"{URL}/{base_id}/documents", files=[("files", ("a.txt", b"abc", "text/plain"))])
        assert (sent.status_code, sent.json()["detail"]) == (409, "embedding_not_set")
        assert client.get(f"{URL}/{base_id}").json()["documents"] == []
