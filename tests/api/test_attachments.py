"""The attachment routes, and an attachment's way into a question."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import new_owner
from tests.api.test_chat_ws import V, _login, _until, client  # noqa: F401

URL = "/api/v1/attachments"


def _upload(client: TestClient, name: str = "note.md", data: bytes = b"# Note"):
    return client.post(URL, files={"file": (name, data)})


def test_upload_download_and_discard(client):  # noqa: F811
    _login(client, new_owner())
    record = _upload(client, "ghi chú.md").json()
    assert (record["name"], record["kind"]) == ("ghi chú.md", "document")
    got = client.get(f"{URL}/{record['id']}")
    assert got.content == b"# Note"
    assert got.headers["content-disposition"].startswith("attachment;")
    assert got.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in got.headers["content-security-policy"]

    for name, data, status, code in (
        ("a.exe", b"MZ", 415, "unsupported"),
        ("a.txt", b"", 422, "empty"),
        ("a.pdf", b"nope", 422, "unreadable"),
    ):
        refused = _upload(client, name, data)
        assert (refused.status_code, refused.json()["detail"]) == (status, code)

    _login(client, new_owner())
    assert client.get(f"{URL}/{record['id']}").status_code == 404
    assert client.delete(f"{URL}/{record['id']}").status_code == 404


def test_a_question_keeps_its_attachments(client):  # noqa: F811
    _login(client, new_owner())
    mine, unused = _upload(client).json(), _upload(client).json()
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "start_turn", "content": "Hi", "attachments": [mine["id"]], **V})
        sid = _until(ws, "session_meta")[0]["session_id"]
        for bad in (["0" * 32], ["../../etc"], [mine["id"]] * 11):
            ws.send_json({"type": "start_turn", "content": "x", "attachments": bad, **V})
            assert ws.receive_json()["error_code"] in {"attachment_not_found", "invalid_command"}
    question = client.get(f"/api/v1/sessions/{sid}").json()["messages"][0]
    assert question["attachments"] == [mine]
    assert client.delete(f"{URL}/{mine['id']}").status_code == 409
    assert client.delete(f"{URL}/{unused['id']}").status_code == 200

    copy = client.post(f"{URL}/conversation", json={"session_id": sid})
    assert copy.status_code == 201 and copy.json()["session_id"] == sid
    assert copy.json()["kind"] == "conversation"
    assert client.get(f"{URL}/{copy.json()['id']}").status_code == 404  # nothing to download

    _login(client, new_owner())
    assert client.post(f"{URL}/conversation", json={"session_id": sid}).status_code == 404
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "start_turn", "content": "x", "attachments": [mine["id"]], **V})
        assert ws.receive_json()["error_code"] == "attachment_not_found"


def test_signed_out_requests_are_refused(client):  # noqa: F811
    client.cookies.clear()
    assert _upload(client).status_code == 401
    assert client.get(f"{URL}/{'0' * 32}").status_code == 401
