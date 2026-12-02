"""Keeps what one account attaches: the original, its text, an outline of a long
text, and a small record.

Everything sits in the file store under the account's own prefix, so an id from
another account finds nothing. The message that uses an attachment holds a copy
of its record; the record here is what an upload leaves until then.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
import json
import logging
import re
import sys
from typing import Any
import uuid

from pydantic_settings import BaseSettings, SettingsConfigDict

from masterly.db.config import PROJECT_ROOT
from masterly.storage import FileStorage, get_storage
from masterly.utils.document_text import DOCUMENT_EXTENSIONS, MAX_CHARS

logger = logging.getLogger(__name__)

IMAGE_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
}
# Model providers take images up to about this size.
MAX_IMAGE_BYTES = 5 * 1024 * 1024
EXTRACT_SECONDS = 90.0

_DOCUMENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
_ID = re.compile(r"[0-9a-f]{32}")
# Two documents read at a time: each may take a whole CPU for a while.
_extracting = asyncio.Semaphore(2)


class UploadSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    upload_max_mb: int = 20


def max_upload_bytes() -> int:
    return max(1, UploadSettings().upload_max_mb) * 1024 * 1024


class AttachmentError(ValueError):
    """Why a file cannot be attached; ``code`` is what the page translates."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class AttachmentRecord:
    id: str
    kind: str  # "image" | "document" | "conversation"
    name: str
    size: int = 0
    mime: str = ""
    ext: str = ""
    chars: int = 0
    pages: int = 0
    truncated: bool = False
    # A long text: whether an outline of the whole of it was made.
    outlined: bool = False
    # On a conversation: the one it was taken from.
    session_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value not in ("", 0, False)}

    @classmethod
    def from_dict(cls, data: Any) -> AttachmentRecord | None:
        if not isinstance(data, dict) or not _ID.fullmatch(str(data.get("id") or "")):
            return None
        known = {key: data[key] for key in cls.__dataclass_fields__ if key in data}
        try:
            return cls(**known)
        except TypeError:
            return None


class AttachmentStore:
    """The attachments of one account."""

    def __init__(self, group_id: str, account_id: str, storage: FileStorage | None = None) -> None:
        self._prefix = f"{group_id}/{account_id}/attachments"
        self._storage = storage or get_storage()

    def _key(self, attachment_id: str, ext: str) -> str:
        if not _ID.fullmatch(attachment_id):
            raise KeyError(attachment_id)
        return f"{self._prefix}/{attachment_id}.{ext}"

    async def add_file(self, name: str, data: bytes) -> AttachmentRecord:
        if not data:
            raise AttachmentError("empty")
        if len(data) > max_upload_bytes():
            raise AttachmentError("too_large")
        name = _clean_name(name)
        image = sniff_image(data)
        if image is not None:
            if len(data) > MAX_IMAGE_BYTES:
                raise AttachmentError("image_too_large")
            record = AttachmentRecord(
                id=uuid.uuid4().hex,
                kind="image",
                name=name,
                size=len(data),
                mime=IMAGE_TYPES[image],
                ext=image,
            )
            return await self._save(record, data, None)
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in DOCUMENT_EXTENSIONS:
            raise AttachmentError("unsupported")
        text, pages, length = await _extract(data, ext)
        outline = await _outline(name, text)
        record = AttachmentRecord(
            id=uuid.uuid4().hex,
            kind="document",
            name=name,
            size=len(data),
            mime=_DOCUMENT_TYPES.get(ext, "text/plain"),
            ext=ext,
            chars=len(text),
            pages=pages,
            truncated=length > len(text),
            outlined=outline is not None,
        )
        return await self._save(record, data, text, outline)

    async def add_conversation(self, session_id: str, title: str, text: str) -> AttachmentRecord:
        """A conversation as it reads now; what is added to it later is not included."""
        if not text.strip():
            raise AttachmentError("no_text")
        # The end of a long conversation is what it came to.
        kept = text[-MAX_CHARS:]
        name = _clean_name(title)
        outline = await _outline(name, kept)
        record = AttachmentRecord(
            id=uuid.uuid4().hex,
            kind="conversation",
            name=name,
            chars=len(kept),
            truncated=len(kept) < len(text),
            outlined=outline is not None,
            session_id=session_id,
        )
        return await self._save(record, None, kept, outline)

    async def _save(
        self,
        record: AttachmentRecord,
        data: bytes | None,
        text: str | None,
        outline: str | None = None,
    ) -> AttachmentRecord:
        if data is not None:
            await self._storage.put(self._key(record.id, record.ext), data, record.mime)
        if text is not None:
            await self._storage.put(
                self._key(record.id, "text"), text.encode(), "text/plain; charset=utf-8"
            )
        if outline is not None:
            await self._storage.put(
                self._key(record.id, "outline"), outline.encode(), "text/plain; charset=utf-8"
            )
        # Last: a record exists only when all it names does.
        await self._storage.put(
            self._key(record.id, "record"), json.dumps(record.to_dict()).encode(), "application/json"
        )
        return record

    async def get(self, attachment_id: str) -> AttachmentRecord | None:
        try:
            raw = await self._storage.get(self._key(attachment_id, "record"))
            return AttachmentRecord.from_dict(json.loads(raw)) if raw else None
        except (KeyError, ValueError):
            return None

    async def read(self, record: AttachmentRecord) -> bytes | None:
        """The original; a conversation has none."""
        if not record.ext:
            return None
        return await self._storage.get(self._key(record.id, record.ext))

    async def read_text(self, record: AttachmentRecord) -> str | None:
        raw = await self._storage.get(self._key(record.id, "text"))
        return raw.decode() if raw is not None else None

    async def read_outline(self, record: AttachmentRecord) -> str | None:
        if not record.outlined:
            return None
        raw = await self._storage.get(self._key(record.id, "outline"))
        return raw.decode() if raw is not None else None

    async def delete(self, record: AttachmentRecord) -> None:
        for ext in filter(None, ("record", record.ext, "text", "outline")):
            await self._storage.delete(self._key(record.id, ext))


def _clean_name(name: str) -> str:
    name = re.sub(r"[\x00-\x1f\x7f]", "", name.replace("\\", "/").rsplit("/", 1)[-1]).strip()
    if len(name) > 150:
        stem, dot, ext = name.rpartition(".")
        name = f"{stem[:140]}…{dot}{ext}" if dot and len(ext) <= 8 else name[:150] + "…"
    return name or "file"


def sniff_image(data: bytes) -> str | None:
    """The image type, told from the bytes rather than from the name."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


async def _outline(name: str, text: str) -> str | None:
    """An outline of a text too long to go whole with a question; none when it fails."""
    from .outline import OUTLINE_FROM_CHARS, make_outline

    if len(text) <= OUTLINE_FROM_CHARS:
        return None
    try:
        return await make_outline(name, text)
    except Exception as exc:
        logger.warning("Could not outline an attachment: %s", type(exc).__name__)
        return None


async def _extract(data: bytes, ext: str) -> tuple[str, int, int]:
    async with _extracting:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "masterly.utils.document_text",
            ext,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(data), EXTRACT_SECONDS)
            result = json.loads(output)
        except (TimeoutError, ValueError) as exc:
            logger.warning("Reading a .%s file failed: %s", ext, type(exc).__name__)
            raise AttachmentError("unreadable") from exc
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
    if "error" in result:
        raise AttachmentError(result["error"])
    return result["text"], result["pages"], result["length"]


def get_attachment_store() -> AttachmentStore:
    """The attachments of the signed-in account."""
    from masterly.multi_user.context import get_current_user

    user = get_current_user()
    return AttachmentStore(user.group_id, user.id)
