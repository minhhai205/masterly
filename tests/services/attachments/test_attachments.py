"""Attachments: what is accepted, what is read from it, what reaches the model."""

from __future__ import annotations

import asyncio
import io
import zipfile

import pytest

from masterly.services.attachments import (
    AttachmentError,
    AttachmentRecord,
    AttachmentShelf,
    AttachmentStore,
)
from masterly.services.attachments import outline as outline_module
from masterly.services.attachments import store as store_module
from masterly.services.attachments.shelf import INLINE_CHARS, MAX_IMAGES, READ_CHARS
from masterly.storage import LocalFileStorage
from masterly.tools.read_attachment import ReadAttachmentTool
from masterly.utils.document_text import DocumentError, extract_text

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def _package(members: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as package:
        for name, body in members.items():
            package.writestr(name, body)
    return buffer.getvalue()


def _pdf(text: str) -> bytes:
    stream = f"BT /F1 24 Tf 72 700 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n"
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return out + b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % start


@pytest.fixture(autouse=True)
def no_outline_model(monkeypatch):
    """No model is called: a long text gets no outline unless a test gives one."""

    async def none(_name, _text):
        return None

    monkeypatch.setattr(outline_module, "make_outline", none)


@pytest.fixture
def store(tmp_path):
    return AttachmentStore("g1", "a1", LocalFileStorage(tmp_path))


def test_text_is_read_from_each_kind_of_document():
    word = _package(
        {"word/document.xml": "<w:d xmlns:w='w'><w:p><w:t>Xin</w:t><w:tab/><w:t>chào</w:t></w:p></w:d>"}
    )
    assert extract_text(word, "docx") == ("Xin\tchào", 0)
    slides = _package(
        {
            f"ppt/slides/slide{n}.xml": f"<a:s xmlns:a='a'><a:p><a:t>Slide {n}</a:t></a:p></a:s>"
            for n in (2, 10, 1)
        }
    )
    text, pages = extract_text(slides, "pptx")
    assert pages == 3 and text.index("Slide 2") < text.index("Slide 10")
    sheet = _package(
        {
            "xl/workbook.xml": "<b><sheet name='Điểm'/></b>",
            "xl/sharedStrings.xml": "<s><si><t>An</t></si></s>",
            "xl/worksheets/sheet1.xml": "<w><row><c t='s'><v>0</v></c><c><v>9</v></c></row></w>",
        }
    )
    assert extract_text(sheet, "xlsx")[0] == "--- Sheet Điểm ---\nAn\t9"
    assert extract_text(_pdf("Hello page"), "pdf") == ("--- Page 1 ---\nHello page", 1)
    assert extract_text("Tiếng Việt".encode("utf-16"), "txt")[0] == "Tiếng Việt"


@pytest.mark.parametrize(
    ("data", "ext", "code"),
    [
        (b"not a pdf", "pdf", "unreadable"),
        (_pdf(""), "pdf", "no_text"),
        (b"PK\x03\x04broken", "docx", "unreadable"),
        (b"\xd0\xcf\x11\xe0 encrypted", "docx", "protected"),
        (_package({"word/document.xml": "<a><b>"}), "docx", "unreadable"),
        (b"\x00\x01\x02binary", "txt", "unreadable"),
        (b"   \n", "txt", "no_text"),
    ],
)
def test_what_cannot_be_read_says_why(data, ext, code):
    with pytest.raises(DocumentError) as failure:
        extract_text(data, ext)
    assert failure.value.code == code


def test_entities_in_office_files_are_not_expanded(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("top secret")
    xml = (
        f"<!DOCTYPE d [<!ENTITY x SYSTEM 'file://{secret}'>]>"
        "<d><p><t>shown</t><t>&x;</t></p></d>"
    )
    assert "secret" not in extract_text(_package({"word/document.xml": xml}), "docx")[0]


def test_a_file_is_kept_with_its_text_and_only_for_its_account(store, tmp_path):
    async def scenario():
        record = await store.add_file("C:\\bài\\tập 1.md", "# Đạo hàm".encode())
        assert (record.name, record.kind, record.ext, record.chars) == ("tập 1.md", "document", "md", 9)
        assert await store.get(record.id) == record
        assert await store.read_text(record) == "# Đạo hàm"
        assert await store.read(record) == "# Đạo hàm".encode()
        image = await store.add_file("anything.txt", PNG)
        assert (image.kind, image.mime) == ("image", "image/png")

        other = AttachmentStore("g1", "a2", LocalFileStorage(tmp_path))
        assert await other.get(record.id) is None
        for odd in ("", "../x", record.id.upper(), "a" * 33):
            assert await store.get(odd) is None
        await store.delete(record)
        assert await store.get(record.id) is None and await store.read(record) is None

    asyncio.run(scenario())


def test_refused_files_carry_a_code(store, monkeypatch):
    monkeypatch.setenv("UPLOAD_MAX_MB", "1")
    monkeypatch.setattr(store_module, "MAX_IMAGE_BYTES", 100)
    cases = {
        "empty": ("a.txt", b""),
        "too_large": ("a.txt", b"a" * (1024 * 1024 + 1)),
        "image_too_large": ("a.png", PNG + b"0" * 100),
        "unsupported": ("a.exe", b"MZ"),
        "no_text": ("scan.pdf", _pdf("")),
    }
    for code, (name, data) in cases.items():
        with pytest.raises(AttachmentError) as failure:
            asyncio.run(store.add_file(name, data))
        assert failure.value.code == code


def test_a_reader_that_hangs_is_stopped(store, monkeypatch):
    monkeypatch.setattr(store_module, "EXTRACT_SECONDS", 0.0)
    with pytest.raises(AttachmentError) as failure:
        asyncio.run(store.add_file("a.txt", b"text"))
    assert failure.value.code == "unreadable"


def test_short_text_goes_along_whole_and_long_text_is_read_in_parts(store):
    async def scenario():
        short = await store.add_file("short.txt", b"all of it")
        pages = "".join(f"--- Page {n} ---\nContent of page {n}. " + "x" * 3000 + "\n" for n in range(1, 11))
        long = await store.add_file("long.txt", pages.encode())
        # A copy of a conversation kept from before: text only, still read.
        talk = AttachmentRecord(id="c" * 32, kind="conversation", name="Old talk", chars=28)
        await store._save(talk, None, "User: hi\n\nAssistant: hello")
        shelf = AttachmentShelf(store, [short, long, talk, short])
        listed = shelf.manifest()
        assert listed.count("short.txt") == 1 and "at-2: long.txt" in listed
        assert "at-3: Old talk (text, 28 characters)" in listed

        text = await shelf.question_text([short, long])
        assert "all of it" in text and "Its opening only" in text and len(text) < INLINE_CHARS
        assert await shelf.question_text([]) == ""

        _, part = await shelf.read("at-2", page=7)
        assert part.startswith("--- Page 7 ---") and "Continue with offset=" in part
        assert len(part) < READ_CHARS + 200
        _, hits = await shelf.read("at-2", find="PAGE 3.")
        assert "Content of page 3" in hits and "1 matches" in hits
        for wrong in ({"name": "at-9"}, {"name": "at-2", "page": 99}, {"name": "at-1", "offset": 99}):
            assert (await shelf.read(**wrong))[0] is None

        result = await ReadAttachmentTool().execute(source="at-1", _attachments=shelf)
        assert result.success and result.metadata == {"attachment": "short.txt"}
        assert not (await ReadAttachmentTool().execute(source="at-1")).success

    asyncio.run(scenario())


@pytest.mark.parametrize("anthropic", [False, True])
def test_images_leave_the_stored_turn_and_come_back(store, anthropic):
    async def scenario():
        from masterly.services.llm.multimodal import prepare_multimodal_messages

        old = [await store.add_file(f"{n}.png", PNG + bytes([n])) for n in range(MAX_IMAGES + 1)]
        new = await store.add_file("new.png", PNG + b"new")
        shelf = AttachmentShelf(store, [*old, new])
        images = await shelf.images([new], already_shown={old[-1].id})
        # The newest of the conversation, less what the history already shows.
        assert [image.filename for image in images] == ["2.png", "3.png", "4.png", "5.png", "new.png"]

        prepared = prepare_multimodal_messages(
            [{"role": "user", "content": "Look"}],
            images,
            binding="anthropic" if anthropic else "openai",
            model="m",
        ).messages
        kept = shelf.put_away_images({"version": 1, "messages": prepared})
        assert images[0].base64 not in str(kept) and f"[image {new.id}: new.png]" in str(kept)

        again = AttachmentShelf(store, [*old, new])
        restored, shown = await again.take_out_images(kept["messages"], anthropic=anthropic)
        assert restored == prepared and new.id in shown
        # A mark for something this account does not have stays words.
        foreign = [{"role": "user", "content": [{"type": "text", "text": f"[image {'0' * 32}: x]"}]}]
        assert (await again.take_out_images(foreign, anthropic=anthropic))[0] == foreign

    asyncio.run(scenario())
