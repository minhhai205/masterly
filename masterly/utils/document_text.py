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


def extract_text(data: bytes, ext: str) -> tuple[str, int]:
    """The text and the number of pages or slides (0 when there are none)."""
    if ext == "pdf":
        text, pages = _pdf(data)
    elif ext in OFFICE_EXTENSIONS:
        with _open_package(data) as package:
            text, pages = {"docx": _docx, "pptx": _pptx, "xlsx": _xlsx}[ext](package)
    else:
        text, pages = _plain(data), 0
    text = text.replace("\x00", "").strip()
    if not re.search(r"\w", re.sub(r"(?m)^--- (Page|Slide|Sheet)\b.*---$", "", text)):
        raise DocumentError("no_text")
    return text, pages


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


def _pdf(data: bytes) -> tuple[str, int]:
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
            if length > MAX_CHARS:
                break
        return "\n\n".join(parts), total
    except DocumentError:
        raise
    except FileNotDecryptedError as exc:
        raise DocumentError("protected") from exc
    except Exception as exc:
        raise DocumentError("unreadable") from exc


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


def _limit_resources() -> None:
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (60, 60))
    except (ImportError, ValueError, OSError):
        pass


def main() -> None:
    _limit_resources()
    try:
        text, pages = extract_text(sys.stdin.buffer.read(), sys.argv[1])
        result: dict[str, Any] = {"text": text[:MAX_CHARS], "pages": pages, "length": len(text)}
    except DocumentError as exc:
        result = {"error": exc.code}
    except Exception:
        result = {"error": "unreadable"}
    sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main()
