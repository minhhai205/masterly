"""Images of a document for the chat model to read.

Three kinds: ``figure`` (a picture inside a PDF, Word or PowerPoint file),
``scan`` (a PDF page with no text, drawn as an image so its words can be read)
and ``file`` (an image uploaded on its own). Each is checked, shrunk to a size
a model reads well, and named by the hash of what is sent.

Run as a program (``python -m masterly.utils.document_images <ext> <pages>``)
it reads the file from stdin and writes JSON to stdout, so a damaged or
hostile file can use up, hang or crash that process only.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, replace
import hashlib
import html
import io
import json
import re
import sys
from typing import Any
import zipfile

IMAGE_EXTENSIONS = frozenset({"png", "jpg", "jpeg"})
# As many figures and scanned pages as a document gives the model; past them
# the rest are left out (and the document says so).
MAX_FIGURES = 64
MAX_SCAN_PAGES = 100
# Smaller pictures are icons, bullets and rules, not content.
MIN_SIDE = 80
MIN_AREA = 120 * 120
MAX_ASPECT = 8
# Longest side sent: figures and image files, and scanned pages (whose small
# print needs more).
FIGURE_SIDE = 1568
SCAN_SIDE = 1800
MAX_PIXELS = 40_000_000
_MAX_UNPACKED_BYTES = 100 * 1024 * 1024
# What a Word or PowerPoint part is read for: pictures, and the text around them.
_EMBED = re.compile(rb'r:embed="([^"]+)"|<w:t(?:\s[^>]*)?>([^<]*)</w:t>|(</w:p>)')


@dataclass(frozen=True)
class DocumentImage:
    kind: str
    page: int | None
    data: bytes
    mime: str
    sha256: str
    # In a Word file, which has no pages: the paragraph the figure comes after.
    after: str = ""


@dataclass(frozen=True)
class DocumentImages:
    images: list[DocumentImage]
    # Figures past MAX_FIGURES, scanned pages past MAX_SCAN_PAGES.
    figures_left: int = 0
    scans_left: int = 0


def extract_images(data: bytes, ext: str, scan_pages: list[int]) -> DocumentImages:
    """The images of a document; *scan_pages* are PDF pages to draw whole (1-based)."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    if ext in IMAGE_EXTENSIONS:
        image = _prepared(data, FIGURE_SIDE, keep_small=True)
        return DocumentImages([_image("file", None, *image)] if image else [])
    if ext == "pdf":
        return _pdf(data, set(scan_pages))
    if ext in ("docx", "pptx"):
        return _package(data, ext)
    return DocumentImages([])


def _image(kind: str, page: int | None, data: bytes, mime: str) -> DocumentImage:
    return DocumentImage(kind, page, data, mime, hashlib.sha256(data).hexdigest())


def _prepared(raw: bytes, side: int, *, keep_small: bool = False) -> tuple[bytes, str] | None:
    """The image shrunk to *side* and encoded for a model, or None when it is not one to read."""
    from PIL import Image

    try:
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            return _encoded(image, side, keep_small=keep_small)
    except Exception:  # malformed, unsupported or oversized: left out, the rest goes on
        return None


def _encoded(image: Any, side: int, *, keep_small: bool = False) -> tuple[bytes, str] | None:
    from PIL import Image

    width, height = image.size
    if not keep_small and (
        min(width, height) < MIN_SIDE
        or width * height < MIN_AREA
        or max(width, height) > MAX_ASPECT * min(width, height)
    ):
        return None
    if max(width, height) > side:
        scale = side / max(width, height)
        image = image.resize(
            (max(1, round(width * scale)), max(1, round(height * scale))), Image.Resampling.LANCZOS
        )
    if image.mode in ("RGBA", "LA", "P"):
        # Transparency becomes white, as on a page.
        background = Image.new("RGB", image.size, "white")
        rgba = image.convert("RGBA")
        background.paste(rgba, mask=rgba.getchannel("A"))
        image = background
    elif image.mode != "RGB":
        image = image.convert("RGB")
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue(), "image/jpeg"


def _pdf(data: bytes, scan_pages: set[int]) -> DocumentImages:
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    images: list[DocumentImage] = []
    seen: set[str] = set()
    figures = left = scans = scans_left = 0
    try:
        document = pdfium.PdfDocument(data)
    except Exception:  # damaged or locked: the text reader says why
        return DocumentImages([])
    try:
        for index in range(len(document)):
            number = index + 1
            page = document[index]
            try:
                objects = list(page.get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,)))
                if not objects:
                    continue
                if number in scan_pages:
                    if scans >= MAX_SCAN_PAGES:
                        scans_left += 1
                        continue
                    scans += 1
                    scale = min(3.0, SCAN_SIDE / max(page.get_size()))
                    encoded = _encoded(page.render(scale=scale).to_pil(), SCAN_SIDE, keep_small=True)
                    if encoded:
                        images.append(_image("scan", number, *encoded))
                    continue
                for item in objects:
                    try:
                        bitmap = item.get_bitmap(render=False)
                        encoded = _encoded(bitmap.to_pil(), FIGURE_SIDE)
                    except Exception:
                        continue
                    if encoded is None:
                        continue
                    found = _image("figure", number, *encoded)
                    if found.sha256 in seen:
                        continue  # the same picture on every page: a logo
                    seen.add(found.sha256)
                    if figures >= MAX_FIGURES:
                        left += 1
                        continue
                    figures += 1
                    images.append(found)
            finally:
                page.close()
    finally:
        document.close()
    return DocumentImages(images, left, scans_left)


def _package(data: bytes, ext: str) -> DocumentImages:
    """Pictures of a Word or PowerPoint file, in the order they appear (slide numbers kept)."""
    try:
        package = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return DocumentImages([])
    if sum(m.file_size for m in package.infolist()) > _MAX_UNPACKED_BYTES:
        return DocumentImages([])
    if ext == "docx":
        parts = [("word/document.xml", None)]
    else:
        slides = sorted(
            (int(m.group(1)), name)
            for name in package.namelist()
            if (m := re.fullmatch(r"ppt/slides/slide(\d+)\.xml", name))
        )
        parts = [(name, number) for number, (_, name) in enumerate(slides, 1)]

    images: list[DocumentImage] = []
    seen: set[str] = set()
    left = 0
    for part, page in parts:
        for target, after in _embedded(package, part):
            try:
                raw = package.read(target)
            except KeyError:
                continue
            encoded = _prepared(raw, FIGURE_SIDE)
            if encoded is None:
                continue
            found = replace(_image("figure", page, *encoded), after=after)
            if found.sha256 in seen:
                continue
            seen.add(found.sha256)
            if len(images) >= MAX_FIGURES:
                left += 1
                continue
            images.append(found)
    return DocumentImages(images, left)


def _embedded(package: zipfile.ZipFile, part: str) -> list[tuple[str, str]]:
    """The media files *part* shows, in order, each with the paragraph before it."""
    folder, name = part.rsplit("/", 1)
    try:
        body = package.read(part)
        rels = package.read(f"{folder}/_rels/{name}.rels")
    except KeyError:
        return []
    targets = {
        m.group(1).decode(): m.group(2).decode()
        for m in re.finditer(rb'Id="([^"]+)"[^>]*?Target="([^"]+)"', rels)
    }
    targets.update(
        {
            m.group(2).decode(): m.group(1).decode()
            for m in re.finditer(rb'Target="([^"]+)"[^>]*?Id="([^"]+)"', rels)
        }
    )
    paths: dict[str, str] = {}
    before, words = "", ""
    for rid, text, paragraph_ends in _EMBED.findall(body):
        if text:
            words += html.unescape(text.decode("utf-8", "ignore"))
        elif paragraph_ends:
            before, words = words if words.strip() else before, ""
        target = targets.get(rid.decode()) if rid else None
        if target and "://" not in target:
            paths.setdefault(_resolve(folder, target), " ".join((words.strip() or before).split()))
    return list(paths.items())


def _resolve(folder: str, target: str) -> str:
    parts = [] if target.startswith("/") else folder.split("/")
    for piece in target.lstrip("/").split("/"):
        if piece == "..":
            if parts:
                parts.pop()
        elif piece and piece != ".":
            parts.append(piece)
    return "/".join(parts)


async def read_images(
    data: bytes, ext: str, *, scan_pages: list[int], seconds: float = 300
) -> DocumentImages:
    """Extract the images in a separate process; nothing when that fails or takes too long."""
    import asyncio
    import logging

    from .document_text import _reading

    async with _reading():
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "masterly.utils.document_images",
            ext,
            ",".join(str(page) for page in scan_pages),
            str(max(1, int(seconds))),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(data), seconds)
            result = json.loads(output)
        except (TimeoutError, ValueError) as exc:
            logging.getLogger(__name__).warning(
                "Reading the images of a .%s file failed: %s", ext, type(exc).__name__
            )
            return DocumentImages([])
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
    return DocumentImages(
        [
            DocumentImage(
                item["kind"],
                item["page"],
                base64.b64decode(item["data"]),
                item["mime"],
                item["sha256"],
                item["after"],
            )
            for item in result.get("images", [])
        ],
        int(result.get("figures_left", 0)),
        int(result.get("scans_left", 0)),
    )


def _limit_resources(cpu_seconds: int) -> None:
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
    except (ImportError, ValueError, OSError):
        pass


def main() -> None:
    ext = sys.argv[1]
    pages = [int(p) for p in sys.argv[2].split(",") if p] if len(sys.argv) > 2 else []
    _limit_resources(int(sys.argv[3]) if len(sys.argv) > 3 else 300)
    try:
        found = extract_images(sys.stdin.buffer.read(), ext, pages)
        result: dict[str, Any] = {
            "images": [
                {
                    "kind": image.kind,
                    "page": image.page,
                    "mime": image.mime,
                    "sha256": image.sha256,
                    "after": image.after,
                    "data": base64.b64encode(image.data).decode("ascii"),
                }
                for image in found.images
            ],
            "figures_left": found.figures_left,
            "scans_left": found.scans_left,
        }
    except Exception:
        result = {"images": []}
    sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main()
