"""Tool that changes the note open beside the conversation."""

from __future__ import annotations

from typing import Any

from masterly.core.tool_protocol import (
    BaseTool,
    ToolDefinition,
    ToolParameter,
    ToolPromptHints,
    ToolResult,
)
from masterly.services.notes.chat import OpenNote
from masterly.tools.prompting import load_prompt_hints

NOTE_EDIT = "note_edit"

_TOLD = {
    "changed": (
        "Not changed: the learner edited that part of the note while you were answering, so "
        "your change would overwrite theirs. Tell them, and offer the new text in your answer."
    ),
    "not_found": (
        "Not changed: old_text is not in the note. Copy it exactly from the note as shown, "
        "or use rewrite."
    ),
    "ambiguous": (
        "Not changed: old_text appears more than once. Include more of the surrounding text "
        "so it appears only once."
    ),
    "too_long": "Not changed: the note would be too long.",
    "gone": "Not changed: the note was deleted.",
}


class NoteEditTool(BaseTool):
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=NOTE_EDIT,
            description=(
                "Change the learner's open note: replace or delete a passage, add text at the "
                "end, or rewrite or clear all of it. The note changes at once; the learner can "
                "undo it."
            ),
            parameters=[
                ToolParameter(
                    name="action",
                    type="string",
                    enum=["replace", "append", "rewrite"],
                    description=(
                        "replace: old_text becomes text; an empty text deletes it. append: text "
                        "is added at the end. rewrite: text becomes the whole note; an empty "
                        "text clears it."
                    ),
                ),
                ToolParameter(
                    name="text",
                    type="string",
                    description=(
                        "The new Markdown, in the language of the note. Leave it empty to delete "
                        "old_text or clear the note."
                    ),
                    # Empty is a real value: it deletes.
                    required=False,
                ),
                ToolParameter(
                    name="old_text",
                    type="string",
                    description="For replace: the passage to change, copied exactly from the note.",
                    required=False,
                ),
            ],
        )

    def get_prompt_hints(self, language: str = "en") -> ToolPromptHints:
        return load_prompt_hints(self.name, language)

    async def execute(self, **kwargs: Any) -> ToolResult:
        note: OpenNote | None = kwargs.get("_note")
        if note is None:
            return ToolResult(content="No note is open beside the conversation.", success=False)
        action = str(kwargs.get("action") or "").strip()
        text = str(kwargs.get("text") or "")
        old_text = str(kwargs.get("old_text") or "")
        if action not in {"replace", "append", "rewrite"}:
            return ToolResult(content="action is replace, append or rewrite.", success=False)
        if kwargs.get("text") is None:
            # Left out is not the same as empty: an empty text deletes.
            return ToolResult(
                content='text is needed; give "" to delete the passage or clear the note.',
                success=False,
            )
        if action == "replace" and not old_text:
            return ToolResult(content="replace needs old_text from the note.", success=False)
        if action == "append" and not text.strip():
            return ToolResult(content="Nothing to add: append needs text.", success=False)
        outcome = await note.edit(action, text, old_text)  # type: ignore[arg-type]
        change = {
            "id": note.id,
            "name": note.name,
            "action": action,
            "status": outcome.status,
            "revision": outcome.revision,
            **({"old_text": old_text, "text": text} if outcome.made else {}),
        }
        if not outcome.made:
            return ToolResult(content=_TOLD[outcome.status], metadata={"note": change}, success=False)
        done = {
            "replace": "Replaced the passage in the note." if text else "Deleted the passage from the note.",
            "append": "Added the text at the end of the note.",
            "rewrite": "Rewrote the note." if text else "Cleared the note.",
        }[action]
        return ToolResult(
            content=f"{done} The learner sees the change and can undo it.",
            metadata={"note": change},
        )


__all__ = ["NOTE_EDIT", "NoteEditTool"]
