"""Notes through the API, as the signed-in account only."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from masterly.services.notes.store import build_preview, derive_title
from tests.conftest import new_learner, new_owner, run_in_db

URL = "/api/v1/notes"


@pytest.fixture(scope="module")
def app():
    from masterly.api.main import app as fastapi_app

    return fastapi_app


def _conversation(account_id) -> str:
    """A conversation in the account's default workspace."""
    from sqlalchemy import select

    from masterly.db.models import Session, Workspace

    async def work(db):
        workspace = await db.scalar(
            select(Workspace.id).where(Workspace.account_id == account_id, Workspace.is_default)
        )
        row = Session(workspace_id=workspace, title="Học")
        db.add(row)
        await db.flush()
        return str(row.id)

    return run_in_db(work)


def _login(client, email, password):
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200


def test_title_comes_from_the_first_heading_or_line():
    assert derive_title("\n\n## Đạo hàm\nTốc độ") == "Đạo hàm"
    assert derive_title("#\n  Dòng đầu  \n# Sau") == "Dòng đầu"
    assert derive_title("   \n") == ""
    assert build_preview("a\n\n b ") == "a  b"
    assert build_preview("x" * 200).endswith("…")


def test_notes_need_a_session(app, needs_db):
    with TestClient(app) as client:
        assert client.get(URL).status_code == 401


def test_write_rename_find_and_delete_a_note(app, needs_db):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        assert client.get(URL).json() == {"folders": [], "notes": []}

        made = client.post(URL, json={"content": "# Đạo hàm\n\nTốc độ thay đổi tức thời."})
        assert made.status_code == 201
        note = made.json()
        assert note["title"] == "" and note["heading"] == "Đạo hàm"
        assert note["revision"] == 0 and note["folder"] == "" and note["session_id"] is None

        changed = client.patch(f"{URL}/{note['id']}", json={"title": "  Giải   tích  "})
        assert changed.json()["title"] == "Giải tích" and changed.json()["revision"] == 1
        same = client.patch(f"{URL}/{note['id']}", json={"title": "Giải tích"})
        assert same.json()["revision"] == 1

        client.post(URL, json={"title": "Khác", "content": "Không liên quan"})
        found = client.get(URL, params={"q": "TỨC THỜI"}).json()["notes"]
        assert [n["id"] for n in found] == [note["id"]]
        assert "tức thời" in found[0]["preview"] and "content" not in found[0]
        assert client.get(URL, params={"q": "100%"}).json()["notes"] == []

        listed = client.get(URL).json()["notes"]
        assert len(listed) == 2 and listed[0]["title"] == "Khác"

        assert client.get(f"{URL}/{note['id']}").json()["content"].startswith("# Đạo hàm")
        assert client.delete(f"{URL}/{note['id']}").json() == {"deleted": True}
        assert client.get(f"{URL}/{note['id']}").status_code == 404
        assert client.delete(f"{URL}/{note['id']}").status_code == 404
        assert client.get(f"{URL}/not-a-uuid").status_code == 404


def test_a_stale_revision_is_refused(app, needs_db):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        note = client.post(URL, json={"content": "một"}).json()
        first = client.patch(f"{URL}/{note['id']}", json={"content": "hai", "revision": 0})
        assert first.status_code == 200 and first.json()["revision"] == 1
        late = client.patch(f"{URL}/{note['id']}", json={"content": "ba", "revision": 0})
        assert late.status_code == 409 and late.json()["detail"] == "changed"
        assert client.get(f"{URL}/{note['id']}").json()["content"] == "hai"


def test_bad_input_is_refused(app, needs_db):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        assert client.post(URL, json={"content": "x", "extra": 1}).status_code == 422
        assert client.post(URL, json={"title": "x" * 201}).json()["detail"] == "title_too_long"
        assert client.post(URL, json={"folder": "a/../b"}).json()["detail"] == "bad_folder"
        assert client.post(URL, json={"workspace_id": "nope"}).status_code == 404
        refused = client.post(URL, json={"session_id": "00000000-0000-0000-0000-000000000000"})
        assert refused.status_code == 422 and refused.json()["detail"] == "no_session"


def test_folders_hold_notes_and_move_with_them(app, needs_db):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        assert client.post(f"{URL}/folders", json={"path": "Toán/Giải tích"}).json() == {
            "folders": ["Toán", "Toán/Giải tích"]
        }
        inner = client.post(URL, json={"content": "đạo hàm", "folder": "Toán/Giải tích"}).json()
        top = client.post(URL, json={"content": "ở ngoài"}).json()
        moved = client.post(f"{URL}/{top['id']}/move", json={"folder": "Lý/Cơ"}).json()
        assert moved["folder"] == "Lý/Cơ"
        assert client.get(URL).json()["folders"] == ["Lý", "Lý/Cơ", "Toán", "Toán/Giải tích"]

        # A folder moves with its folders and notes, and cannot go inside itself.
        assert client.post(
            f"{URL}/folders/move", json={"path": "Toán", "into": "Toán/Giải tích"}
        ).json()["detail"] == "into_itself"
        assert client.post(f"{URL}/folders/move", json={"path": "Toán", "into": "Lý"}).json() == {
            "folders": ["Lý", "Lý/Cơ", "Lý/Toán", "Lý/Toán/Giải tích"]
        }
        assert client.get(f"{URL}/{inner['id']}").json()["folder"] == "Lý/Toán/Giải tích"

        taken = client.post(f"{URL}/folders/rename", json={"path": "Lý/Toán", "name": "Cơ"})
        assert taken.status_code == 409 and taken.json()["detail"] == "folder_taken"
        renamed = client.post(f"{URL}/folders/rename", json={"path": "Lý/Toán", "name": "Toán học"})
        assert renamed.json()["folders"] == ["Lý", "Lý/Cơ", "Lý/Toán học", "Lý/Toán học/Giải tích"]
        assert client.get(f"{URL}/{inner['id']}").json()["folder"] == "Lý/Toán học/Giải tích"
        assert client.post(
            f"{URL}/folders/rename", json={"path": "Không có", "name": "x"}
        ).status_code == 404

        # Deleting a folder deletes what it holds, and nothing else.
        assert client.post(f"{URL}/folders/delete", json={"path": "Lý/Toán học"}).json() == {
            "deleted": 1
        }
        body = client.get(URL).json()
        assert body["folders"] == ["Lý", "Lý/Cơ"]
        assert [n["id"] for n in body["notes"]] == [top["id"]]


def test_notes_of_another_account_are_out_of_reach(app, needs_db):
    owner = new_owner()
    learner = new_learner(owner.group_id)
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        session_id = _conversation(owner.id)
        mine = client.post(
            URL, json={"content": "của chủ nhóm", "folder": "Riêng", "session_id": session_id}
        ).json()
        assert mine["session_id"] == session_id
    with TestClient(app) as client:
        _login(client, learner.email, "learner-pass")
        assert client.get(URL).json() == {"folders": [], "notes": []}
        assert client.get(f"{URL}/{mine['id']}").status_code == 404
        assert client.patch(f"{URL}/{mine['id']}", json={"content": "x"}).status_code == 404
        assert client.post(f"{URL}/{mine['id']}/move", json={"folder": ""}).status_code == 404
        assert client.delete(f"{URL}/{mine['id']}").status_code == 404
        assert client.get(URL, params={"workspace_id": mine["workspace_id"]}).status_code == 404
        assert client.post(URL, json={"session_id": session_id}).status_code == 422


def test_a_conversation_remembers_its_note_without_moving_in_the_history(app, needs_db):
    owner = new_owner()
    learner = new_learner(owner.group_id)
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        session_id = _conversation(owner.id)
        before = client.get(f"/api/v1/sessions/{session_id}").json()["updated_at"]
        note = client.post(URL, json={"content": "ghi", "session_id": session_id}).json()
        remember = f"/api/v1/sessions/{session_id}/note"
        assert client.put(remember, json={"note_id": note["id"]}).json() == {"note_id": note["id"]}
        session = client.get(f"/api/v1/sessions/{session_id}").json()
        assert session["preferences"]["note_id"] == note["id"]
        assert session["updated_at"] == before
        assert client.put(remember, json={"note_id": None}).status_code == 200
        assert client.get(f"/api/v1/sessions/{session_id}").json()["preferences"]["note_id"] is None
        assert client.put(remember, json={"note_id": "nope"}).status_code == 404
    with TestClient(app) as client:
        _login(client, learner.email, "learner-pass")
        other = _conversation(learner.id)
        assert client.put(f"/api/v1/sessions/{other}/note", json={"note_id": note["id"]}).status_code == 404
        assert client.put(remember, json={"note_id": None}).status_code == 404


@pytest.fixture
def fake_model(monkeypatch):
    """The model answers with what each test sets; it records the prompts it got."""
    from masterly.services.notes import editing

    state = {"reply": "", "prompts": [], "searched": []}

    async def stream(prompt, system_prompt="", **_):
        state["prompts"].append(prompt)
        for piece in (state["reply"][: len(state["reply"]) // 2], state["reply"][len(state["reply"]) // 2 :]):
            yield piece

    async def gather(user, source, query, knowledge_base_id):
        state["searched"].append((source, query, knowledge_base_id))
        return "Tài liệu: đạo hàm đo tốc độ thay đổi." if source == "knowledge" else ""

    monkeypatch.setattr(editing, "llm_stream", stream)
    monkeypatch.setattr(editing, "gather_context", gather)
    return state


def _events(body: str) -> list[tuple[str, dict]]:
    import json

    out = []
    for block in body.strip().split("\n\n"):
        lines = block.splitlines()
        name = lines[0].removeprefix("event: ")
        out.append((name, json.loads(lines[1].removeprefix("data: "))))
    return out


def test_a_selection_is_edited_with_its_steps_streamed(app, needs_db, fake_model):
    owner = new_owner()
    fake_model["reply"] = "```markdown\nĐạo hàm là tốc độ thay đổi.\n```"
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        sent = client.post(
            f"{URL}/ai/edit-selection",
            json={
                "selected_text": "\nĐạo hàm là cái gì đó\n",
                "mode": "shorten",
                "tools": ["knowledge", "web"],
                "knowledge_base_id": "kb-1",
            },
        )
        assert sent.status_code == 200
        assert sent.headers["content-type"].startswith("text/event-stream")
        events = _events(sent.text)
        kinds = [(name, data.get("type"), data.get("tool")) for name, data in events]
        assert kinds[:4] == [
            ("stream", "tool_call", "knowledge"),
            ("stream", "tool_result", "knowledge"),
            ("stream", "tool_call", "web"),
            ("stream", "tool_result", "web"),
        ]
        assert events[-1] == ("result", {"edited_text": "Đạo hàm là tốc độ thay đổi."})
        prompt = fake_model["prompts"][0]
        assert "Edit mode: shorten" in prompt and "Shorten this Markdown" in prompt
        assert "đạo hàm đo tốc độ" in prompt and "Đạo hàm là cái gì đó" in prompt
        # Without a knowledge base, the knowledge search is skipped.
        client.post(f"{URL}/ai/edit-selection", json={"selected_text": "x", "tools": ["knowledge"]})
        assert [s[0] for s in fake_model["searched"]] == ["knowledge", "web"]


def test_a_selection_edit_needs_text_and_an_instruction(app, needs_db, fake_model):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        empty = client.post(f"{URL}/ai/edit-selection", json={"selected_text": "  \n"})
        assert empty.status_code == 422 and empty.json()["detail"] == "no_selection"
        bare = client.post(f"{URL}/ai/edit-selection", json={"selected_text": "x", "mode": "none"})
        assert bare.json()["detail"] == "no_instruction"
        assert client.post(f"{URL}/ai/edit-selection", json={"selected_text": "x", "tools": ["pdf"]}).status_code == 422
    with TestClient(app) as client:
        assert client.post(f"{URL}/ai/edit-selection", json={"selected_text": "x"}).status_code == 401


def test_a_failing_model_ends_the_stream_with_an_error(app, needs_db, fake_model, monkeypatch):
    from masterly.services.notes import editing

    async def broken(prompt, system_prompt="", **_):
        raise RuntimeError("down")
        yield ""

    monkeypatch.setattr(editing, "llm_stream", broken)
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        events = _events(client.post(f"{URL}/ai/edit-selection", json={"selected_text": "x"}).text)
        assert events[-1] == ("error", {"detail": "failed"})
        assert client.post(f"{URL}/ai/automark", json={"text": "x"}).status_code == 502


def test_a_whole_note_is_edited_and_marked(app, needs_db, fake_model):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        fake_model["reply"] = "<think>hmm</think>Bản đã sửa."
        edited = client.post(
            f"{URL}/ai/edit",
            json={"text": "Bản gốc.", "instruction": "Viết gọn", "action": "shorten", "source": "knowledge"},
        )
        assert edited.json() == {"edited_text": "Bản đã sửa."}
        assert fake_model["prompts"][-1].startswith("Shorten the following text")
        assert "Reference Context (Knowledge Base)" in fake_model["prompts"][-1]
        assert client.post(f"{URL}/ai/edit", json={"text": "x", "instruction": " "}).json()["detail"] == "no_instruction"

        fake_model["reply"] = "《Đạo hàm là tốc độ》 của 【hàm số】."
        marked = client.post(f"{URL}/ai/automark", json={"text": "Đạo hàm là tốc độ của hàm số."})
        assert marked.json() == {"marked_text": "《Đạo hàm là tốc độ》 của 【hàm số】."}
        fake_model["reply"] = '<span data-rough-notation="x">Đạo hàm</span>'
        kept = client.post(f"{URL}/ai/automark", json={"text": "Đạo hàm"})
        assert kept.json() == {"marked_text": "Đạo hàm"}
        assert client.post(f"{URL}/ai/automark", json={"text": "  "}).json()["detail"] == "empty"


def test_a_note_is_attached_as_a_copy_of_it_now(app, needs_db):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        note = client.post(URL, json={"content": "# Đạo hàm\nf'(x)"}).json()
        made = client.post(f"{URL}/{note['id']}/attachment")
        assert made.status_code == 201
        record = made.json()
        assert (record["kind"], record["name"], record["ext"]) == ("document", "Đạo hàm.md", "md")
        client.patch(f"{URL}/{note['id']}", json={"title": "a/b", "content": "khác"})
        kept = client.get(f"/api/v1/attachments/{record['id']}")
        assert kept.content.decode() == "# Đạo hàm\nf'(x)"
        assert client.post(f"{URL}/{note['id']}/attachment").json()["name"] == "a-b.md"

        client.patch(f"{URL}/{note['id']}", json={"content": "  \n"})
        assert client.post(f"{URL}/{note['id']}/attachment").json()["detail"] == "empty"
        assert client.post(f"{URL}/nope/attachment").status_code == 404
    learner = new_learner(owner.group_id)
    with TestClient(app) as client:
        _login(client, learner.email, "learner-pass")
        assert client.post(f"{URL}/{note['id']}/attachment").status_code == 404
