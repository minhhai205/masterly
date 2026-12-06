"""The tutor changes the learner's open note, never over what they changed meanwhile."""

from __future__ import annotations

import asyncio

from masterly.db.engine import dispose_engine
from masterly.services.notes.chat import open_note
from masterly.services.notes.store import NoteStore
from masterly.tools.notes import NoteEditTool
from tests.conftest import new_owner

TEXT = "# Đạo hàm\n\nĐạo hàm đo tốc độ thay đổi.\n\nVí dụ: (x²)' = 2x.\n"


def run(scenario):
    async def main():
        try:
            return await scenario()
        finally:
            await dispose_engine()

    return asyncio.run(main())


def _edit(note, **kwargs):
    return NoteEditTool().execute(_note=note, **kwargs)


def test_a_passage_is_replaced_text_added_and_the_note_rewritten(needs_db):
    owner = new_owner()

    async def scenario():
        store = NoteStore(owner.id)
        created = await store.create(content=TEXT)
        note = await open_note(owner.id, created.id, {"text": "Ví dụ: (x²)' = 2x.", "first_line": 5, "last_line": 5})
        assert note.name == "Đạo hàm" and note.selection.lines == 1
        assert "line 5" in note.manifest() and "Đạo hàm đo tốc độ" in note.manifest()

        done = await _edit(note, action="replace", old_text="Ví dụ: (x²)' = 2x.", text="Ví dụ: (x³)' = 3x².")
        assert done.success and done.metadata["note"]["status"] == "edited"
        assert done.metadata["note"]["revision"] == created.revision + 1
        assert "(x³)' = 3x²" in (await store.get(created.id)).content

        added = await _edit(note, action="append", text="Ghi nhớ: quy tắc lũy thừa.")
        assert added.success
        assert (await store.get(created.id)).content.endswith("3x².\n\nGhi nhớ: quy tắc lũy thừa.\n")

        rewritten = await _edit(note, action="rewrite", text="Viết lại.")
        assert rewritten.success and (await store.get(created.id)).content == "Viết lại."

    run(scenario)


def test_what_the_learner_changed_meanwhile_is_not_overwritten(needs_db):
    owner = new_owner()

    async def scenario():
        store = NoteStore(owner.id)
        created = await store.create(content=TEXT)
        note = await open_note(owner.id, created.id, None)
        # The learner rewrites the example while the tutor is answering.
        await store.update(created.id, content=TEXT.replace("(x²)' = 2x", "(x²)' = 2·x"))

        refused = await _edit(note, action="replace", old_text="Ví dụ: (x²)' = 2x.", text="khác")
        assert not refused.success and refused.metadata["note"]["status"] == "changed"
        assert "edited that part" in refused.content
        assert (await _edit(note, action="rewrite", text="Mới.")).metadata["note"]["status"] == "changed"
        assert (await store.get(created.id)).content.endswith("2·x.\n")

        # Another part of the note can still be changed.
        kept = await _edit(note, action="replace", old_text="tốc độ thay đổi", text="tốc độ biến thiên")
        assert kept.success
        assert "tốc độ biến thiên" in (await store.get(created.id)).content
        assert "2·x" in (await store.get(created.id)).content

    run(scenario)


def test_a_passage_must_appear_once_and_a_note_must_be_open(needs_db):
    owner = new_owner()
    stranger = new_owner()

    async def scenario():
        store = NoteStore(owner.id)
        created = await store.create(content="a b a")
        note = await open_note(owner.id, created.id, None)
        twice = await _edit(note, action="replace", old_text="a", text="c")
        assert twice.metadata["note"]["status"] == "ambiguous"
        missing = await _edit(note, action="replace", old_text="zzz", text="c")
        assert missing.metadata["note"]["status"] == "not_found"
        assert not (await _edit(note, action="replace", text="c")).success
        assert not (await NoteEditTool().execute(_note=None, action="append", text="x")).success
        await store.delete(created.id)
        gone = await _edit(note, action="append", text="x")
        assert gone.metadata["note"]["status"] == "gone"
        assert await open_note(stranger.id, created.id, None) is None

    run(scenario)


def test_a_passage_is_deleted_and_the_note_cleared_through_the_tool_call_guard(needs_db):
    from masterly.runtime.agentic.tool_arg_guard import unsatisfied_required_args

    owner = new_owner()
    definition = NoteEditTool().get_definition()
    # An empty text is what deletes: the guard before every tool call lets it through.
    for call in ({"action": "replace", "old_text": "x", "text": ""}, {"action": "rewrite", "text": ""}):
        assert unsatisfied_required_args(definition, call) == ([], [])

    async def scenario():
        store = NoteStore(owner.id)
        created = await store.create(content=TEXT)
        note = await open_note(owner.id, created.id, None)

        deleted = await _edit(note, action="replace", old_text="\n\nVí dụ: (x²)' = 2x.", text="")
        assert deleted.success and "Deleted" in deleted.content
        assert (await store.get(created.id)).content == "# Đạo hàm\n\nĐạo hàm đo tốc độ thay đổi.\n"

        nothing = await _edit(note, action="append", text=" ")
        assert not nothing.success
        forgotten = await _edit(note, action="rewrite")
        assert not forgotten.success and (await store.get(created.id)).content.startswith("# Đạo hàm")

        cleared = await _edit(note, action="rewrite", text="")
        assert cleared.success and "Cleared" in cleared.content
        assert (await store.get(created.id)).content == ""

    run(scenario)
