"""What a turn can use of the attachments on its branch of the conversation.

Short material goes to the model with its question; a long one goes as an outline
of the whole of it, or its opening when it has none. Everything is listed, and the
model reads the parts it needs. Images go along too, the latest ones only.
"""

from __future__ import annotations

import base64
import logging
import re
from typing import Any

from masterly.core.context import Attachment

from .store import AttachmentRecord, AttachmentStore

logger = logging.getLogger(__name__)

# Text of one question's attachments that goes along whole; past it, an opening.
INLINE_CHARS = 16_000
OPENING_CHARS = 2_000
READ_CHARS = 12_000
MAX_MATCHES = 8
_MATCH_CONTEXT = 400
# Images kept in view over the conversation, the newest first.
MAX_IMAGES = 6

_IMAGE_MARK = re.compile(r"\[image ([0-9a-f]{32}): .*\]", re.DOTALL)


class AttachmentShelf:
    """The attachments of a branch, numbered in the order they were sent."""

    def __init__(
        self,
        store: AttachmentStore,
        records: list[AttachmentRecord],
        *,
        path_sources: list[AttachmentRecord] | None = None,
        texts: dict[str, str] | None = None,
    ) -> None:
        """*path_sources*, the materials of the conversation's learning path, come
        first; they are listed apart from what the learner attached. *texts*,
        by record id, is read in place of the store: a note as it is now."""
        self._store = store
        self._texts = texts or {}
        self._path_ids = {record.id for record in path_sources or []}
        records = [*(path_sources or []), *records]
        self._records: dict[str, AttachmentRecord] = {}
        self._names: dict[str, str] = {}
        for record in records:
            if record.id not in self._names:
                name = f"at-{len(self._names) + 1}"
                self._names[record.id] = name
                self._records[name] = record
        self._images: dict[str, str] = {}

    @property
    def has_text(self) -> bool:
        return any(record.kind != "image" for record in self._records.values())

    def name_of(self, record_id: str) -> str:
        """The id the model reads an attachment by, or ``""``."""
        return next((name for name, record in self._records.items() if record.id == record_id), "")

    def manifest(self) -> str:
        """One line per attachment, for the model."""
        if not self._records:
            return ""
        path_lines = [
            f"- {name}: {record.name} ({_describe(record)})"
            for name, record in self._records.items()
            if record.id in self._path_ids
        ]
        lines = [
            f"- {name}: {record.name} ({_describe(record)})"
            for name, record in self._records.items()
            if record.id not in self._path_ids
        ]
        blocks = [
            "Only the id in front of an attachment is valid for `read_attachment`; images are "
            "shown in the messages themselves. Bracketed numbers inside an attachment are its "
            "own: never copy them as citations. A long one has an outline of the whole of it: "
            "`read_attachment` with `outline` shows it."
        ]
        if path_lines:
            blocks += ["The materials the learner chose for this learning path:", *path_lines]
        if lines:
            blocks += ["Attached to this conversation by the user:", *lines]
        return "\n".join(blocks)

    async def question_text(self, records: list[AttachmentRecord]) -> str:
        """The text of a question's own attachments, whole while it is short;
        past that, the outline of a long one."""
        blocks: list[str] = []
        left = INLINE_CHARS
        for record in records:
            if record.kind == "image":
                continue
            name = self._names[record.id]
            text = await self._text(record)
            if text is None:
                blocks.append(f"[Attached {name}: {record.name}] It could not be loaded.")
            elif len(text) <= left:
                left -= len(text)
                blocks.append(f"[Attached {name}: {record.name}]\n{text}\n[End of {name}]")
            elif outline := await self._store.read_outline(record):
                blocks.append(_outline_block(name, record, outline))
            else:
                blocks.append(
                    f"[Attached {name}: {record.name}] Its opening only; read more with "
                    f"`read_attachment`.\n{text[:OPENING_CHARS]}\n[…]"
                )
        return "\n\n".join(blocks)

    async def read(
        self, name: str, *, offset: int = 0, page: int = 0, find: str = "", outline: bool = False
    ) -> tuple[AttachmentRecord | None, str]:
        """A part of one attachment, its outline, or why there is none."""
        record = self._records.get(name)
        if record is None:
            known = ", ".join(n for n, r in self._records.items() if r.kind != "image")
            return None, f"There is no attachment {name!r}. Available: {known or 'none'}."
        if record.kind == "image":
            return None, "That is an image: it is shown in the messages, not read."
        if outline:
            kept = await self._store.read_outline(record)
            if kept is None:
                return None, "It has no outline: read it by page, by offset or with find."
            return record, _outline_block(name, record, kept)
        text = await self._text(record)
        if text is None:
            return None, "The attachment could not be loaded."
        if find:
            return record, _matches(text, find)
        if page > 0:
            mark = re.search(rf"^--- (?:Page|Slide) {page} ---$", text, re.MULTILINE)
            if mark is None:
                return None, f"There is no page {page}."
            offset = mark.start()
        offset = max(0, min(offset, len(text)))
        end = min(len(text), offset + READ_CHARS)
        if offset >= len(text):
            return None, f"The attachment ends at character {len(text)}."
        rest = f" Continue with offset={end}." if end < len(text) else " That is its end."
        return record, f"{text[offset:end]}\n\n[Characters {offset}–{end} of {len(text)}.{rest}]"

    # --- images -------------------------------------------------------------

    async def images(
        self, records: list[AttachmentRecord], already_shown: set[str]
    ) -> list[Attachment]:
        """The question's own images, and recent ones the history no longer shows."""
        own = [record for record in records if record.kind == "image"]
        own_ids = {record.id for record in own}
        earlier = [
            record
            for record in self._recent_images()
            if record.id not in own_ids and record.id not in already_shown
        ]
        result = []
        for record in [*earlier, *own]:
            encoded = await self._image(record)
            if encoded:
                result.append(
                    Attachment(
                        type="image",
                        id=record.id,
                        base64=encoded,
                        filename=record.name,
                        mime_type=record.mime,
                    )
                )
        return result

    def _recent_images(self) -> list[AttachmentRecord]:
        images = [record for record in self._records.values() if record.kind == "image"]
        return images[-MAX_IMAGES:]

    def put_away_images(self, turn: dict[str, Any] | None) -> dict[str, Any] | None:
        """A model turn to keep, with a mark in place of each image's bytes.

        The bytes would be stored again with every answer, and counted as if
        they were words when the history is measured.
        """
        if not turn or not self._images:
            return turn
        by_bytes = {encoded: record_id for record_id, encoded in self._images.items()}
        messages = []
        for message in turn.get("messages") or []:
            content = message.get("content")
            if isinstance(content, list):
                message = {**message, "content": [self._marked(part, by_bytes) for part in content]}
            messages.append(message)
        return {**turn, "messages": messages}

    def _marked(self, part: Any, by_bytes: dict[str, str]) -> Any:
        if not isinstance(part, dict):
            return part
        source = part.get("source") or {}
        url = (part.get("image_url") or {}).get("url") or ""
        encoded = source.get("data") if part.get("type") == "image" else url.partition(",")[2]
        record_id = by_bytes.get(encoded or "")
        if record_id is None:
            return part
        name = self._records[self._names[record_id]].name
        return {"type": "text", "text": f"[image {record_id}: {name}]"}

    async def take_out_images(
        self, messages: list[dict[str, Any]], *, anthropic: bool
    ) -> tuple[list[dict[str, Any]], set[str]]:
        """The history with its recent images back in, and which ones those are."""
        from masterly.services.llm.multimodal import image_part

        recent = {record.id: record for record in self._recent_images()}
        shown: set[str] = set()
        result = []
        for message in messages:
            content = message.get("content")
            if isinstance(content, list):
                parts = []
                for part in content:
                    record = recent.get(_marked_id(part))
                    encoded = await self._image(record) if record else None
                    if record and encoded:
                        shown.add(record.id)
                        part = image_part(encoded, record.mime, anthropic=anthropic)
                    parts.append(part)
                message = {**message, "content": parts}
            result.append(message)
        return result, shown

    # --- loading ------------------------------------------------------------

    async def _text(self, record: AttachmentRecord) -> str | None:
        if record.id in self._texts:
            return self._texts[record.id]
        try:
            return await self._store.read_text(record)
        except Exception:
            logger.warning("Could not load attachment %s", record.id, exc_info=True)
            return None

    async def _image(self, record: AttachmentRecord) -> str | None:
        if record.id not in self._images:
            try:
                data = await self._store.read(record)
            except Exception:
                logger.warning("Could not load image %s", record.id, exc_info=True)
                return None
            if data is None:
                return None
            self._images[record.id] = base64.b64encode(data).decode("ascii")
        return self._images[record.id]


def _outline_block(name: str, record: AttachmentRecord, outline: str) -> str:
    return (
        f"[Attached {name}: {record.name}] Too long to show whole ({_describe(record)}). "
        "Below is an outline of the whole of it, made by reading every part; it is not the "
        "text. Read with `read_attachment` the parts your answer needs, by page or offset. "
        "When an answer rests only on the outline or on some parts, say so.\n"
        f"{outline}\n[End of the outline of {name}]"
    )


def _marked_id(part: Any) -> str:
    if not isinstance(part, dict) or part.get("type") != "text":
        return ""
    match = _IMAGE_MARK.fullmatch(str(part.get("text") or ""))
    return match[1] if match else ""


def _describe(record: AttachmentRecord) -> str:
    if record.kind == "image":
        return "image"
    parts = [record.ext or "text"]
    if record.pages:
        parts.append(f"{record.pages} pages")
    parts.append(f"{record.chars} characters")
    if record.truncated:
        parts.append("the rest was too long to keep")
    return ", ".join(parts)


def _matches(text: str, find: str) -> str:
    """The places a phrase appears, with what surrounds them."""
    spans: list[tuple[int, int]] = []
    found = 0
    for match in re.finditer(re.escape(find.strip()), text, re.IGNORECASE):
        found += 1
        start = max(0, match.start() - _MATCH_CONTEXT)
        end = min(len(text), match.end() + _MATCH_CONTEXT)
        if spans and start <= spans[-1][1]:
            spans[-1] = (spans[-1][0], end)
        elif len(spans) < MAX_MATCHES:
            spans.append((start, end))
    if not spans:
        return f"{find!r} does not appear. Try other words, or read by offset or page."
    blocks = [f"[Characters {start}–{end}]\n{text[start:end]}" for start, end in spans]
    return "\n\n".join([*blocks, f"[{found} matches in {len(text)} characters.]"])


__all__ = ["AttachmentShelf"]
