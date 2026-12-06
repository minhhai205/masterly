"""Cutting a document's text into chunks that remember their pages."""

from __future__ import annotations

import unicodedata

from masterly.services.knowledge.chunking import (
    CHUNK_TOKENS,
    OVERLAP_TOKENS,
    count_tokens,
    split_text,
)


def test_short_text_is_one_chunk_without_pages():
    chunks = split_text("Quang hợp là quá trình cây xanh tạo chất hữu cơ.\n\nĐoạn hai.")
    assert len(chunks) == 1
    assert chunks[0].content == "Quang hợp là quá trình cây xanh tạo chất hữu cơ.\n\nĐoạn hai."
    assert chunks[0].locator == {}


def test_chunks_name_their_pages_and_stay_within_size():
    paragraph = "Câu về đạo hàm và tích phân trong giải tích. " * 30
    text = "\n\n".join(f"--- Page {n} ---\n{paragraph}" for n in range(1, 6))
    chunks = split_text(text)
    assert len(chunks) > 1
    assert all(count_tokens(chunk.content) <= CHUNK_TOKENS + 10 for chunk in chunks)
    assert chunks[0].locator["page"] == 1
    assert chunks[-1].locator.get("page_end", chunks[-1].locator["page"]) == 5
    assert "--- Page" not in "".join(chunk.content for chunk in chunks)


def test_consecutive_chunks_overlap():
    paragraphs = [f"Đoạn số {n}: " + "nội dung " * 12 for n in range(60)]
    chunks = split_text("\n\n".join(paragraphs))
    assert len(chunks) > 2
    for before, after in zip(chunks, chunks[1:]):
        carried = after.content.split("\n\n")[0]
        assert before.content.endswith(carried)
        assert 0 < count_tokens(carried) <= OVERLAP_TOKENS


def test_a_paragraph_longer_than_a_chunk_is_split():
    sentence_run = " ".join(f"Câu thứ {n} nói về một ý." for n in range(400))
    word_run = "x" * 20000
    chunks = split_text(sentence_run + "\n\n" + word_run)
    assert len(chunks) > 3
    assert all(count_tokens(chunk.content) <= CHUNK_TOKENS + 10 for chunk in chunks)
    assert "".join(c.content for c in chunks).count("x") >= 20000


def test_slides_and_empty_pages():
    chunks = split_text("--- Slide 1 ---\nMở đầu\n\n--- Slide 2 ---\n\n--- Slide 3 ---\nKết")
    assert len(chunks) == 1
    assert chunks[0].locator == {"slide": 1, "slide_end": 3}
    assert split_text("--- Page 1 ---\n\n--- Page 2 ---\n") == []


def test_text_is_normalised_to_composed_form():
    decomposed = unicodedata.normalize("NFD", "Tiếng Việt")
    assert split_text(decomposed)[0].content == "Tiếng Việt"
