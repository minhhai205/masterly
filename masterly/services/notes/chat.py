"""The note open beside a conversation, as one turn sees it.

The tutor reads it in its prompt, with the lines the learner selected, and
changes it with ``note_edit``. An edit never overwrites what the learner
changed meanwhile: a passage to replace must still be in the note as it is
now, and a whole-note rewrite needs the note unchanged since the turn read it.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any, Literal

from masterly.services.notes.store import NoteError, NoteStore

logger = logging.getLogger(__name__)

# How much of the note the prompt shows.
MAX_SHOWN = 20_000
MAX_SELECTION = 20_000

Action = Literal["replace", "append", "rewrite"]
Status = Literal["edited", "changed", "not_found", "ambiguous", "too_long", "gone"]


@dataclass(frozen=True)
class NoteSelection:
    """Lines the learner selected in the note before asking."""

    text: str
    first_line: int
    last_line: int

    @property
    def lines(self) -> int:
        return self.last_line - self.first_line + 1


@dataclass(frozen=True)
class EditOutcome:
    status: Status
    # The note's revision after the edit; unchanged when it was not made.
    revision: int

    @property
    def made(self) -> bool:
        return self.status == "edited"


@dataclass
class OpenNote:
    """The note of one turn: what the tutor was shown, and the revision it is at."""

    store: NoteStore
    id: str
    name: str
    content: str
    revision: int
    selection: NoteSelection | None = None

    def manifest(self) -> str:
        """The note for the prompt: its name, its text and the selected lines."""
        shown = self.content
        if len(shown) > MAX_SHOWN:
            shown = shown[:MAX_SHOWN] + "\n[… the rest of the note is not shown]"
        parts = [
            f'The learner has the note "{self.name}" open beside the conversation. '
            "Read it when the question is about it. Change it only when they ask you to "
            "write, fix, add or rewrite something in it, with note_edit.",
            f"Note:\n<<<\n{shown}\n>>>" if shown.strip() else "The note is empty.",
        ]
        if self.selection:
            first, last = self.selection.first_line, self.selection.last_line
            where = f"line {first}" if first == last else f"lines {first}–{last}"
            parts.append(
                f"They selected {where} of it before asking; \"this\", \"the selection\", "
                f"\"đoạn này\" or \"chỗ này\" mean it:\n<<<\n{self.selection.text}\n>>>"
            )
        return "\n\n".join(parts)

    async def edit(self, action: Action, text: str, old_text: str = "") -> EditOutcome:
        """Make the change unless the learner changed what it touches since."""
        fresh = await self.store.get(self.id)
        if fresh is None:
            return EditOutcome("gone", self.revision)
        current = fresh.content or ""
        if action == "append":
            body, addition = current.rstrip("\n"), text.strip("\n")
            updated = f"{body}\n\n{addition}\n" if body.strip() else f"{addition}\n"
        elif action == "rewrite":
            if fresh.revision != self.revision:
                return EditOutcome("changed", fresh.revision)
            updated = text
        else:
            found = current.count(old_text) if old_text else 0
            if found > 1:
                return EditOutcome("ambiguous", fresh.revision)
            if found == 0:
                shown = bool(old_text) and old_text in self.content
                return EditOutcome("changed" if shown else "not_found", fresh.revision)
            updated = current.replace(old_text, text, 1)
        try:
            saved = await self.store.update(self.id, content=updated, revision=fresh.revision)
        except NoteError as exc:
            if exc.code == "too_long":
                return EditOutcome("too_long", fresh.revision)
            # Written by the learner between reading and saving.
            return EditOutcome("changed", fresh.revision)
        if saved is None:
            return EditOutcome("gone", self.revision)
        self.content = updated
        self.revision = saved.revision
        return EditOutcome("edited", saved.revision)


def note_name(title: str, heading: str) -> str:
    """What a note is called: its name, else its first line."""
    return title or heading or "Untitled note"


async def open_note(account_id: Any, note_id: str, selection: dict[str, Any] | None) -> OpenNote | None:
    """The learner's note *note_id*, or None when it is not theirs or is gone."""
    store = NoteStore(account_id)
    try:
        record = await store.get(note_id)
    except Exception as exc:
        logger.warning("Reading the open note failed: %s", type(exc).__name__)
        return None
    if record is None:
        return None
    chosen = None
    if selection and str(selection.get("text") or "").strip():
        first = max(1, int(selection.get("first_line") or 1))
        last = max(first, int(selection.get("last_line") or first))
        chosen = NoteSelection(str(selection["text"])[:MAX_SELECTION], first, last)
    return OpenNote(
        store=store,
        id=record.id,
        name=note_name(record.title, record.heading),
        content=record.content or "",
        revision=record.revision,
        selection=chosen,
    )


__all__ = ["EditOutcome", "NoteSelection", "OpenNote", "note_name", "open_note"]
