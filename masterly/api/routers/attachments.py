"""Attach files to a question."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, Response, UploadFile

from masterly.services.attachments import AttachmentError, get_attachment_store
from masterly.services.attachments.store import max_upload_bytes
from masterly.services.session.store import get_session_store

router = APIRouter()

_STATUS = {"too_large": 413, "image_too_large": 413, "unsupported": 415}


def _refused(exc: AttachmentError) -> HTTPException:
    return HTTPException(status_code=_STATUS.get(exc.code, 422), detail=exc.code)


@router.post("", status_code=201)
async def upload(file: UploadFile = File(...)):
    """Keep a file and read its text. Refusals carry a code in ``detail``."""
    data = await file.read(max_upload_bytes() + 1)
    try:
        record = await get_attachment_store().add_file(file.filename or "", data)
    except AttachmentError as exc:
        raise _refused(exc) from exc
    return record.to_dict()


@router.get("/{attachment_id}")
async def download(attachment_id: str):
    store = get_attachment_store()
    record = await store.get(attachment_id)
    data = await store.read(record) if record is not None else None
    if record is None or data is None:
        raise HTTPException(status_code=404, detail="Attachment not found")
    # Only images open in the page; anything else could be markup.
    disposition = "inline" if record.kind == "image" else "attachment"
    return Response(
        content=data,
        media_type=record.mime,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(record.name)}",
            "Cache-Control": "private, max-age=86400",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.delete("/{attachment_id}")
async def discard(attachment_id: str):
    """Drop an attachment that was never sent."""
    store = get_attachment_store()
    record = await store.get(attachment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Attachment not found")
    if await get_session_store().uses_attachment(attachment_id):
        raise HTTPException(status_code=409, detail="The attachment belongs to a question")
    await store.delete(record)
    return {"deleted": True}
