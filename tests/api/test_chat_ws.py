"""Asking over ``/ws`` through the real app, with a scripted model stream."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from masterly.core.stream import StreamEvent, StreamEventType
from masterly.runtime import orchestrator
from masterly.services.llm import config as llm_config_module
from masterly.services.llm.config import LLMConfig
from masterly.services.session import turn_runtime
from tests.conftest import new_owner

V = {"protocol_version": "1.0"}


@pytest.fixture
def client(monkeypatch, needs_db):
    from masterly.api.main import app

    async def fake_turn(_context):
        yield StreamEvent(type=StreamEventType.CONTENT, content="Hello")
        yield StreamEvent(type=StreamEventType.DONE, metadata={"status": "completed"})

    async def fake_title(*_args):
        return "Greeting"

    monkeypatch.setattr(orchestrator, "run_turn", fake_turn)
    monkeypatch.setattr(turn_runtime, "generate_title", fake_title)
    monkeypatch.setattr(
        llm_config_module,
        "get_llm_config",
        lambda: LLMConfig(model="m", api_key="k", binding="openai"),
    )
    with TestClient(app) as test_client:
        yield test_client


def _login(client, owner, password: str = "owner-pass") -> None:
    body = {"email": owner.email, "password": password}
    assert client.post("/api/auth/login", json=body).status_code == 200


def _until(ws, *types: str) -> list[dict]:
    events = []
    while not events or events[-1]["type"] not in types:
        events.append(ws.receive_json())
    return events


def test_the_socket_needs_a_session(client):
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect("/ws"):
            pass
    assert closed.value.code == 4001


def test_ask_follow_and_read_back(client):
    _login(client, new_owner())
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "ping", **V})
        assert ws.receive_json()["type"] == "pong"

        ws.send_json({"type": "start_turn", "content": "Hi", **V})
        events = _until(ws, "session_meta")
        assert [e["type"] for e in events] == ["session", "content", "done", "session_meta"]
        sid, turn_id = events[0]["session_id"], events[0]["turn_id"]

        ws.send_json({"type": "subscribe_turn", "turn_id": turn_id, "after_seq": 2, **V})
        assert [e["seq"] for e in _until(ws, "session_meta")] == [3, 4]
        ws.send_json({"type": "check_active_turn", "session_id": sid, **V})
        assert ws.receive_json()["status"] == "none"
        ws.send_json({"type": "cancel_turn", "turn_id": turn_id, "command_id": "c1", **V})
        assert ws.receive_json()["accepted"] is False
        ws.send_json(
            {"type": "submit_reply", "turn_id": turn_id, "command_id": "c2", "text": "Hi", **V}
        )
        ack = ws.receive_json()
        assert (ack["command_id"], ack["accepted"]) == ("c2", False)

    session = client.get(f"/api/v1/sessions/{sid}").json()
    assert session["title"] == "Greeting"
    assert [m["content"] for m in session["messages"]] == ["Hi", "Hello"]
    assert all("model_turn" not in m["metadata"] for m in session["messages"])


def test_bad_commands_are_refused_and_the_socket_stays_open(client):
    _login(client, new_owner())
    with client.websocket_connect("/ws") as ws:
        for bad in (
            "not json",
            '{"type": "start_turn", "content": "x"}',
            '{"type": "start_turn", "content": "", "protocol_version": "1.0"}',
            '{"type": "unknown", "protocol_version": "1.0"}',
            '{"type": "start_turn", "content": "x", "model": {"profile_id": "p"}, "protocol_version": "1.0"}',
            '{"type": "submit_reply", "turn_id": "t", "command_id": "c", "protocol_version": "1.0"}',
        ):
            ws.send_text(bad)
            assert ws.receive_json()["error_code"] == "invalid_command"
        ws.send_json({"type": "start_turn", "content": "x", "session_id": "nope", **V})
        assert ws.receive_json()["error_code"] == "session_not_found"
        ws.send_json({"type": "subscribe_turn", "turn_id": "nope", **V})
        assert ws.receive_json()["error_code"] == "turn_not_found"
        ws.send_json({"type": "ping", **V})
        assert ws.receive_json()["type"] == "pong"


def test_a_path_is_asked_over_the_socket_and_a_missing_one_refused(client, monkeypatch):
    from masterly.api.routers import learning_paths

    async def no_name(_goal, **_kwargs):
        return ""

    monkeypatch.setattr(learning_paths, "suggest_path_name", no_name)
    _login(client, new_owner())
    path = client.post("/api/v1/learning-paths", json={"goal": "Learn calculus", "build": False}).json()
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "start_turn", "content": "Hi", "path_id": path["id"], **V})
        events = _until(ws, "session_meta")
        sid = events[0]["session_id"]
        ws.send_json(
            {"type": "start_turn", "content": "x", "path_id": "00000000-0000-0000-0000-000000000000", **V}
        )
        assert ws.receive_json()["error_code"] == "path_not_found"
    listed = client.get("/api/v1/sessions", params={"path_id": path["id"]}).json()["sessions"]
    assert [(s["id"], s["path_id"]) for s in listed] == [(sid, path["id"])]
    assert client.get("/api/v1/sessions").json()["sessions"] == []
    assert client.get(f"/api/v1/learning-paths/{path['id']}").json()["session_count"] == 1
