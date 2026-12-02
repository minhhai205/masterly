"""Outlines of long attachments: how a text is cut, what the model is asked, what is kept."""

from __future__ import annotations

import asyncio
from contextlib import nullcontext

import pytest

from masterly.services.attachments import AttachmentShelf, AttachmentStore
from masterly.services.attachments import outline as outline_module
from masterly.services.attachments.outline import OUTLINE_FROM_CHARS, make_outline, split_parts
from masterly.storage import LocalFileStorage
from masterly.tools.read_attachment import ReadAttachmentTool


def _pages(count: int, size: int = 3000) -> str:
    return "".join(
        f"--- Page {n} ---\nContent of page {n}. " + "x" * size + "\n" for n in range(1, count + 1)
    )


@pytest.fixture
def store(tmp_path):
    return AttachmentStore("g1", "a1", LocalFileStorage(tmp_path))


@pytest.fixture
def model(monkeypatch):
    """A model that names the pages it was given; a part holding 'broken' fails."""
    asked: list[str] = []

    async def complete(prompt, **_kwargs):
        asked.append(prompt)
        if "broken" in prompt:
            raise RuntimeError("provider down")
        return "Covers " + prompt.split("(", 1)[1].split(",", 1)[0] + "\n* more detail"

    monkeypatch.setattr(outline_module, "llm_complete", complete)
    monkeypatch.setattr(outline_module, "task_llm_scope", lambda _kind: nullcontext())
    return asked


def test_a_text_is_cut_into_consecutive_parts_at_pages():
    text = _pages(10)
    parts = split_parts(text, size=7000)
    assert parts[0].start == 0 and parts[-1].end == len(text)
    assert all(a.end == b.start for a, b in zip(parts, parts[1:], strict=False))
    assert all(text[p.start :].startswith("--- Page") for p in parts)
    assert (parts[0].first_page, parts[0].last_page) == (1, 2)
    assert parts[1].first_page == 3 and parts[-1].last_page == 10


def test_a_text_without_pages_is_cut_at_lines():
    text = "".join(f"line {n} " + "y" * 90 + "\n" for n in range(300))
    parts = split_parts(text, size=5000)
    assert all(text[p.end - 1] == "\n" for p in parts[:-1])
    assert all(p.first_page == 0 for p in parts) and "pages" not in parts[0].where()
    one = "z" * 12_000
    assert [(p.start, p.end) for p in split_parts(one, size=5000)] == [
        (0, 5000),
        (5000, 10000),
        (10000, 12000),
    ]


def test_each_part_is_summarized_and_a_failed_one_is_marked(model):
    text = _pages(9) + "broken " + "w" * 9000
    outline = asyncio.run(make_outline("book.pdf", text))
    assert len(model) == len(split_parts(text)) >= 3
    assert all('of "book.pdf"' in prompt for prompt in model)
    assert outline.startswith("Pages 1–3, characters 0–")
    assert "- Covers pages 1–3\n- more detail" in outline
    assert outline.count("not summarized") == 1


def test_no_outline_when_no_part_could_be_summarized(model):
    assert asyncio.run(make_outline("x.txt", ("broken " + "v" * 5000 + "\n") * 6)) is None


def test_a_long_attachment_goes_as_its_outline(store, model):
    async def scenario():
        short = await store.add_file("short.txt", b"all of it")
        long = await store.add_file("long.txt", _pages(10).encode())
        assert not short.outlined and long.outlined and len(model) > 1
        talk = await store.add_conversation("s1", "Old talk", "User: hi\n" + "u" * OUTLINE_FROM_CHARS)
        assert talk.outlined

        shelf = AttachmentShelf(store, [short, long, talk])
        assert "`outline`" in shelf.manifest()
        text = await shelf.question_text([short, long])
        assert "all of it" in text and "Its opening only" not in text
        assert "outline of the whole of it" in text and "Pages 1–" in text
        assert "Content of page 1" not in text

        record, again = await shelf.read("at-2", outline=True)
        assert record == long and "[End of the outline of at-2]" in again
        assert (await shelf.read("at-1", outline=True))[0] is None
        _, part = await shelf.read("at-2", page=7)
        assert part.startswith("--- Page 7 ---")
        result = await ReadAttachmentTool().execute(source="at-3", outline=True, _attachments=shelf)
        assert result.success and "Old talk" in result.content

        await store.delete(long)
        assert await store.read_outline(long) is None

    asyncio.run(scenario())


def test_without_an_outline_a_long_attachment_goes_as_its_opening(store, monkeypatch):
    async def fails(_name, _text):
        raise RuntimeError("no model")

    monkeypatch.setattr(outline_module, "make_outline", fails)

    async def scenario():
        long = await store.add_file("long.txt", _pages(10).encode())
        assert not long.outlined
        text = await AttachmentShelf(store, [long]).question_text([long])
        assert "Its opening only" in text

    asyncio.run(scenario())
