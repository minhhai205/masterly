"""Text of a document a learner sent: PDF, Word, PowerPoint, Excel or plain text.

Run as a program (``python -m masterly.utils.document_text <ext>``) it reads the
file from stdin and writes JSON to stdout, so a damaged or hostile file can use
up, hang or crash that process only.
"""

from __future__ import annotations

import io
import json
import re
import sys
from typing import Any
import zipfile

OFFICE_EXTENSIONS = frozenset({"pdf", "docx", "pptx", "xlsx"})
# Not "text" or "record": the attachment store keeps its own files under those.
TEXT_EXTENSIONS = frozenset(
    "txt log md markdown rst json jsonc yaml yml toml csv tsv ini cfg conf tex latex bib "
    "html htm xml css js mjs cjs ts jsx tsx vue svelte py ipynb java kt kts scala groovy gradle "
    "c h cpp cc cxx hpp hh cs go rs swift rb php pl lua r jl dart hs clj ex exs erl ml fs lisp "
    "sql sh bash zsh ps1 bat".split()
)
DOCUMENT_EXTENSIONS = OFFICE_EXTENSIONS | TEXT_EXTENSIONS

MAX_CHARS = 500_000
_MAX_UNPACKED_BYTES = 100 * 1024 * 1024
_MAX_MEMBERS = 10_000


class DocumentError(Exception):
    """``code``: unreadable, protected or no_text."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def extract_text(
    data: bytes, ext: str, max_chars: int = MAX_CHARS, *, allow_empty: bool = False
) -> tuple[str, int]:
    """The text and the number of pages or slides (0 when there are none).

    A PDF stops being read past about *max_chars*; other formats are read whole.
    No text at all is ``no_text`` unless *allow_empty* (the pages may be scans).
    """
    if ext == "pdf":
        text, pages = _pdf(data, max_chars)
    elif ext in OFFICE_EXTENSIONS:
        with _open_package(data) as package:
            text, pages = {"docx": _docx, "pptx": _pptx, "xlsx": _xlsx}[ext](package)
    else:
        text, pages = _plain(data), 0
    text = text.replace("\x00", "").strip()
    if not allow_empty and not re.search(r"\w", re.sub(r"(?m)^--- (Page|Slide|Sheet)\b.*---$", "", text)):
        raise DocumentError("no_text")
    return text, pages


def extract_headings(data: bytes, ext: str) -> list[tuple[str, int, int]]:
    """The headings the file declares, as (title, level, page; 0 when unknown).

    A PDF's bookmarks or Word's heading styles; empty when it has none or they
    cannot be read.
    """
    try:
        if ext == "pdf":
            return _pdf_headings(data)
        if ext == "docx":
            with _open_package(data) as package:
                return _docx_headings(package)
    except Exception:
        return []
    return []


async def read_document(
    data: bytes,
    ext: str,
    *,
    max_chars: int = MAX_CHARS,
    seconds: float = 90,
    allow_empty: bool = False,
) -> tuple[str, int, int]:
    """Read *data* in a separate process: the text, its pages and its full length.

    Raises :class:`DocumentError`; a file that takes longer than *seconds* is
    ``unreadable``. At most two documents are read at a time across the server.
    """
    result = await _read(data, ext, max_chars, seconds, allow_empty)
    return result["text"], result["pages"], result["length"]


async def read_document_with_headings(
    data: bytes,
    ext: str,
    *,
    max_chars: int = MAX_CHARS,
    seconds: float = 90,
    allow_empty: bool = False,
) -> tuple[str, int, list[tuple[str, int, int]]]:
    """Like :func:`read_document`: the text, its pages and the headings the file declares."""
    result = await _read(data, ext, max_chars, seconds, allow_empty)
    return result["text"], result["pages"], [tuple(item) for item in result["headings"]]


async def _read(
    data: bytes, ext: str, max_chars: int, seconds: float, allow_empty: bool
) -> dict[str, Any]:
    import asyncio
    import logging

    async with _reading():
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "masterly.utils.document_text",
            ext,
            str(max_chars),
            str(max(1, int(seconds))),
            "1" if allow_empty else "0",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(data), seconds)
            result = json.loads(output)
        except (TimeoutError, ValueError) as exc:
            logging.getLogger(__name__).warning(
                "Reading a .%s file failed: %s", ext, type(exc).__name__
            )
            raise DocumentError("unreadable") from exc
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
    if "error" in result:
        raise DocumentError(result["error"])
    return result


_semaphore: Any = None


def _reading() -> Any:
    """Two documents read at a time: each may take a whole CPU for a while."""
    import asyncio

    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(2)
    return _semaphore


def _plain(data: bytes) -> str:
    if b"\x00" in data[:8192] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise DocumentError("unreadable")
    encodings = ["utf-8-sig", "cp1258", "latin-1"]
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings.insert(0, "utf-16")
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DocumentError("unreadable")


def _pdf(data: bytes, max_chars: int) -> tuple[str, int]:
    from pypdf import PdfReader
    from pypdf.errors import FileNotDecryptedError

    if b"%PDF-" not in data[:1024]:
        raise DocumentError("unreadable")
    try:
        reader = PdfReader(io.BytesIO(data))
        # Many PDFs are locked against printing only and open with no password.
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentError("protected")
        total = len(reader.pages)
        parts: list[str] = []
        length = 0
        for number, page in enumerate(reader.pages, 1):
            try:
                text = (page.extract_text() or "").strip()
            except FileNotDecryptedError:
                raise
            except Exception:
                text = ""  # one broken page leaves the others readable
            parts.append(f"--- Page {number} ---\n{text}")
            length += len(text)
            if length > max_chars:
                break
        return "\n\n".join(parts), total
    except DocumentError:
        raise
    except FileNotDecryptedError as exc:
        raise DocumentError("protected") from exc
    except Exception as exc:
        raise DocumentError("unreadable") from exc


def _pdf_headings(data: bytes) -> list[tuple[str, int, int]]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        return []
    found: list[tuple[str, int, int]] = []

    def walk(items: list[Any], level: int) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item, level + 1)
                continue
            try:
                page = reader.get_destination_page_number(item)
            except Exception:
                page = None
            title = " ".join(str(item.title or "").split())
            if title and page is not None and page >= 0:
                found.append((title, level, page + 1))

    walk(reader.outline, 1)
    return found


def _docx_headings(package: zipfile.ZipFile) -> list[tuple[str, int, int]]:
    levels: dict[str, int] = {}
    styles = _xml(package, "word/styles.xml")
    for style in styles.iter() if styles is not None else ():
        if _name(style) != "style":
            continue
        name = next((_value(child) for child in style if _name(child) == "name"), "")
        if found := re.fullmatch(r"heading (\d)", name.strip().lower()):
            levels[_value(style, "styleId")] = int(found[1])
    document = _xml(package, "word/document.xml")
    headings = []
    for node in document.iter() if document is not None else ():
        if _name(node) != "p":
            continue
        style = next((_value(child) for child in node.iter() if _name(child) == "pStyle"), "")
        if style in levels and (title := " ".join(_text(node).split())):
            headings.append((title, levels[style], 0))
    return headings


def _value(node: Any, attribute: str = "val") -> str:
    return next((v for key, v in node.attrib.items() if key.rsplit("}", 1)[-1] == attribute), "")


def _open_package(data: bytes) -> zipfile.ZipFile:
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise DocumentError("protected")  # an encrypted Office file is not a ZIP
    try:
        package = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise DocumentError("unreadable") from exc
    members = package.infolist()
    if len(members) > _MAX_MEMBERS or sum(m.file_size for m in members) > _MAX_UNPACKED_BYTES:
        raise DocumentError("unreadable")
    return package


def _xml(package: zipfile.ZipFile, member: str) -> Any | None:
    from lxml import etree  # nosec B410 - entities and network are off below

    try:
        raw = package.read(member)
    except KeyError:
        return None
    except Exception as exc:
        raise DocumentError("unreadable") from exc
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
    try:
        return etree.fromstring(raw, parser)
    except etree.XMLSyntaxError as exc:
        raise DocumentError("unreadable") from exc


def _name(node: Any) -> str:
    tag = node.tag
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _text(node: Any) -> str:
    parts: list[str] = []
    for child in node.iter():
        name = _name(child)
        if name == "t" and child.text:
            parts.append(child.text)
        elif name == "tab":
            parts.append("\t")
        elif name in {"br", "cr"}:
            parts.append("\n")
    return "".join(parts).strip()


def _paragraphs(root: Any) -> list[str]:
    return [text for node in root.iter() if _name(node) == "p" and (text := _text(node))]


def _numbered(package: zipfile.ZipFile, pattern: str) -> list[str]:
    found = [(int(m[1]), name) for name in package.namelist() if (m := re.fullmatch(pattern, name))]
    return [name for _, name in sorted(found)]


def _docx(package: zipfile.ZipFile) -> tuple[str, int]:
    members = ["word/document.xml", *_matching(package, r"word/(?:footnotes|endnotes)\.xml")]
    chunks: list[str] = []
    for member in members:
        root = _xml(package, member)
        if root is not None:
            chunks.extend(_paragraphs(root))
    return "\n\n".join(chunks), 0


def _matching(package: zipfile.ZipFile, pattern: str) -> list[str]:
    return sorted(name for name in package.namelist() if re.fullmatch(pattern, name))


def _pptx(package: zipfile.ZipFile) -> tuple[str, int]:
    slides = _numbered(package, r"ppt/slides/slide(\d+)\.xml")
    parts = []
    for number, member in enumerate(slides, 1):
        root = _xml(package, member)
        text = "\n".join(_paragraphs(root)) if root is not None else ""
        parts.append(f"--- Slide {number} ---\n{text}")
    return "\n\n".join(parts), len(slides)


def _xlsx(package: zipfile.ZipFile) -> tuple[str, int]:
    shared_root = _xml(package, "xl/sharedStrings.xml")
    shared = [] if shared_root is None else [_text(n) for n in shared_root if _name(n) == "si"]
    book = _xml(package, "xl/workbook.xml")
    names = [] if book is None else [n.get("name", "") for n in book.iter() if _name(n) == "sheet"]
    parts = []
    for number, member in enumerate(_numbered(package, r"xl/worksheets/sheet(\d+)\.xml"), 1):
        root = _xml(package, member)
        rows = []
        for row in root.iter() if root is not None else ():
            if _name(row) == "row":
                line = "\t".join(_cell(cell, shared) for cell in row if _name(cell) == "c")
                if line.strip():
                    rows.append(line)
        if rows:
            name = names[number - 1] if number <= len(names) else str(number)
            parts.append(f"--- Sheet {name} ---\n" + "\n".join(rows))
    return "\n\n".join(parts), 0


def _cell(cell: Any, shared: list[str]) -> str:
    if cell.get("t") == "inlineStr":
        return _text(cell)
    value = next((child.text or "" for child in cell if _name(child) == "v"), "")
    if cell.get("t") == "s":
        try:
            return shared[int(value)]
        except (ValueError, IndexError):
            return ""
    return value


def _limit_resources(cpu_seconds: int) -> None:
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
    except (ImportError, ValueError, OSError):
        pass


def main() -> None:
    ext = sys.argv[1]
    max_chars = int(sys.argv[2]) if len(sys.argv) > 2 else MAX_CHARS
    _limit_resources(int(sys.argv[3]) if len(sys.argv) > 3 else 60)
    allow_empty = len(sys.argv) > 4 and sys.argv[4] == "1"
    try:
        data = sys.stdin.buffer.read()
        text, pages = extract_text(data, ext, max_chars, allow_empty=allow_empty)
        result: dict[str, Any] = {
            "text": text[:max_chars],
            "pages": pages,
            "length": len(text),
            "headings": extract_headings(data, ext),
        }
    except DocumentError as exc:
        result = {"error": exc.code}
    except Exception:
        result = {"error": "unreadable"}
    sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main()
