"""Read the images of a document with the group's chat model.

A figure gets a short description, a scanned page and an image file get their
words copied out (and a description of what is not words). What the model
writes is kept with the image, so processing the document again reads only
images it has not read. When the chat model cannot take images, none is sent.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import logging

from masterly.utils.document_images import DocumentImage

logger = logging.getLogger(__name__)

# Calls in flight for one document, and how long one may take.
CONCURRENCY = 4
FIGURE_SECONDS = 60
SCAN_SECONDS = 120

SYSTEM = (
    "You read images from a learner's study documents so that a tutor who sees only text "
    "can find and cite them later. Be factual. Never invent words or details you cannot see; "
    "write [unreadable] where the image is too unclear to read."
)
_LANGUAGE = (
    "Write in the language of the text in the image; when it has no text, write in {language}."
)
PROMPTS = {
    "figure": (
        "Describe this figure from a document in at most 150 words: what it shows, any "
        "visible text, labels, numbers or formulas, and what it means for the subject. "
        + _LANGUAGE
    ),
    "scan": (
        "This is a scanned page. Copy out all of its text exactly as written, in reading "
        "order, keeping headings, lists, tables (as Markdown) and formulas (as LaTeX). Do not "
        "summarise, correct or translate. Where the page has a figure, add one line "
        "'[Figure: ...]' describing it. Write nothing else."
    ),
    "file": (
        "This image was uploaded as a study document. If it is mainly text (a page, notes, "
        "a slide, a board), copy out all of the text exactly as written, in reading order, "
        "with tables as Markdown and formulas as LaTeX. Otherwise describe what it shows in "
        "at most 200 words, with any visible text, labels and numbers. " + _LANGUAGE
    ),
}
_LANGUAGES = {"vi": "Vietnamese", "en": "English"}

Read = Callable[[DocumentImage], Awaitable[str]]


@dataclass
class ImageReading:
    """What came of reading a document's images."""

    texts: dict[str, str]
    """Text by image hash; only the images read now or before."""
    read: int = 0
    reused: int = 0
    failed: int = 0
    # The chat model does not take images: nothing was sent.
    unavailable: bool = False


def current_reader(language: str = "vi") -> tuple[Read, bool] | None:
    """A way to read one image with the group's chat model, and whether the
    model is known to take images; None when no chat model is set."""
    from masterly.services.llm.client import get_llm_client

    try:
        client = get_llm_client()
    except Exception:
        return None
    instruction = _LANGUAGES.get(language, "English")

    async def read(image: DocumentImage) -> str:
        reply = await client.complete(
            PROMPTS[image.kind].format(language=instruction),
            system_prompt=SYSTEM,
            image_data=base64.b64encode(image.data).decode("ascii"),
            image_mime_type=image.mime,
            image_filename=f"{image.kind}.jpg",
            allow_image_fallback=False,
        )
        return (reply or "").strip()

    return read, client.supports_multimodal_images()


async def read_images(
    images: list[DocumentImage],
    known: dict[str, str],
    reader: tuple[Read, bool] | None,
    on_progress: Callable[[int, int], Awaitable[None]],
) -> ImageReading:
    """Text for each image: kept from before by hash, else read now.

    A model not known to take images is tried on one image first; when that
    fails, nothing more is sent. *on_progress* is called with (done, total).
    """
    result = ImageReading({})
    pending: list[DocumentImage] = []
    for image in images:
        if known.get(image.sha256):
            result.texts[image.sha256] = known[image.sha256]
            result.reused += 1
        elif image.sha256 not in {p.sha256 for p in pending}:
            pending.append(image)
    if not pending:
        return result
    if reader is None:
        result.unavailable = True
        return result
    read, sure = reader
    total = len(pending)
    done = 0

    async def one(image: DocumentImage) -> bool:
        nonlocal done
        seconds = SCAN_SECONDS if image.kind != "figure" else FIGURE_SECONDS
        try:
            text = await asyncio.wait_for(read(image), seconds)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Reading a %s image failed: %s", image.kind, type(exc).__name__)
            text = ""
        done += 1
        if text:
            result.texts[image.sha256] = text
            result.read += 1
        else:
            result.failed += 1
        await on_progress(done, total)
        return bool(text)

    if not sure:
        # Not known to take images: one try before sending the rest.
        if not await one(pending[0]):
            result.failed = 0
            result.unavailable = True
            return result
        pending = pending[1:]

    slots = asyncio.Semaphore(CONCURRENCY)

    async def limited(image: DocumentImage) -> bool:
        async with slots:
            return await one(image)

    tasks = [asyncio.create_task(limited(image)) for image in pending]
    try:
        await asyncio.gather(*tasks)
    except BaseException:
        for task in tasks:
            task.cancel()
        raise
    return result
