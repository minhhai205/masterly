"""The pieces of the notes AI that need no model."""

from __future__ import annotations

import asyncio

from masterly.db.engine import dispose_engine
from masterly.services.notes import editing
from masterly.services.notes.editing import readable_marks, selection_prompt, strip_fence
from tests.conftest import new_owner


def test_a_fence_around_the_whole_answer_is_dropped():
    assert strip_fence("```markdown\na\nb\n```") == "a\nb"
    assert strip_fence("  plain  ") == "plain"
    assert strip_fence("```\n```") == "```\n```"
    assert strip_fence("text\n```py\nx\n```") == "text\n```py\nx\n```"


def test_marks_the_editor_cannot_show_keep_the_original():
    assert readable_marks("【a】", "a") == "【a】"
    assert readable_marks("<mark>a</mark>", "a") == "a"
    assert readable_marks('<span data-rough-notation="x">a</span>', "a") == "a"


def test_the_prompt_asks_for_the_mode_or_the_instruction_in_the_text_language():
    plain = selection_prompt("x", "", "expand", "")
    assert "Expand this Markdown snippet" in plain and "Reference material" not in plain
    assert "Vietnamese or English" in plain
    asked = selection_prompt("x", "thêm ví dụ", "rewrite", "ngữ cảnh")
    assert "User request: thêm ví dụ" in asked and "ngữ cảnh" in asked


def run(work):
    """Run one async step on its own loop, with a fresh app engine."""

    async def main():
        try:
            return await work
        finally:
            await dispose_engine()

    return asyncio.run(main())


def test_no_reference_comes_from_a_base_that_is_missing_or_not_the_learners(needs_db, monkeypatch):
    from pathlib import Path

    from masterly.multi_user.models import CurrentUser, UserScope

    owner = new_owner()
    user = CurrentUser(
        id=str(owner.id),
        email=owner.email,
        display_name="owner",
        role="owner",
        group_id=str(owner.group_id),
        scope=UserScope(kind="user", user_id=str(owner.id), root=Path("/tmp/masterly-notes")),
    )
    assert run(editing.gather_context(user, "knowledge", "q", None)) == ""
    missing = "00000000-0000-0000-0000-000000000000"
    assert run(editing.gather_context(user, "knowledge", "q", missing)) == ""

    class Off:
        provider = "none"

    monkeypatch.setattr(editing, "resolve_search_runtime_config", lambda: Off())
    assert run(editing.gather_context(user, "web", "q", None)) == ""
