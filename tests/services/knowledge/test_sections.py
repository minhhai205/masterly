"""Cutting a document into sections by its headings, or by its pages without any."""

from __future__ import annotations

from masterly.services.knowledge.chunking import count_tokens
from masterly.services.knowledge.sections import MAX_TOKENS, Heading, split_sections

BODY = "Cây nhị phân là cấu trúc dữ liệu gồm các nút, mỗi nút có tối đa hai con. " * 14


def test_numbered_and_named_headings_open_sections():
    text = "\n".join(
        [
            "--- Page 1 ---",
            "Chương 2. Cây",
            "2.1 Khái niệm cây",
            BODY,
            "--- Page 2 ---",
            "2.2 Duyệt cây",
            BODY,
            "--- Page 3 ---",
            BODY,
        ]
    )
    sections = split_sections(text)

    assert [s.title for s in sections] == ["2.1 Khái niệm cây", "2.2 Duyệt cây"]
    assert [(s.page_from, s.page_to) for s in sections] == [(1, 1), (2, 3)]
    assert sections[0].content.startswith("--- Page 1 ---\nChương 2. Cây")


def test_a_section_that_starts_inside_a_page_names_it():
    text = f"--- Page 7 ---\n# Đệ quy\n{BODY}\n# Quay lui\n{BODY}"
    second = split_sections(text)[1]

    assert second.title == "Quay lui" and second.page_from == second.page_to == 7
    assert second.content.startswith("--- Page 7 ---\n# Quay lui")


def test_lists_contents_and_running_headers_are_not_headings():
    text = "\n".join(
        [
            "Mục lục",
            "1.1 Mở đầu ........ 3",
            "1.2 Kết luận ........ 9",
            "Chương 1 nói về cây.",
            "1.1 Mở đầu",
            "1. Khởi tạo hàng đợi",
            "2. Lấy phần tử đầu",
            BODY,
            "Bài 1 Nhập môn",
            BODY,
            "Bài 1 Nhập môn",
            BODY,
            "Bài 1 Nhập môn",
            "1.2 Kết luận",
            BODY,
        ]
    )
    titles = [section.title for section in split_sections(text)]

    assert titles[-1] == "1.2 Kết luận"
    assert not any("....." in title or "Khởi tạo" in title or "Bài 1" in title for title in titles)


def test_headings_the_file_declares_are_found_in_its_text():
    text = "\n".join(
        [f"--- Page 1 ---\nLời nói đầu\n{BODY}", f"--- Page 2 ---\nđuôi trang\nNgăn xếp\n{BODY}", f"--- Page 3 ---\n{BODY}"]
    )
    sections = split_sections(
        text, [Heading("Lời nói đầu", 1, 1), Heading("1 Ngăn  xếp", 1, 2), Heading("Hàng đợi", 1, 3)]
    )

    assert [s.title for s in sections] == ["Lời nói đầu", "1 Ngăn xếp", "Hàng đợi"]
    assert "đuôi trang" in sections[0].content and "đuôi trang" not in sections[1].content


def test_without_headings_runs_of_pages_make_sections():
    text = "\n\n".join(f"--- Page {n} ---\n{BODY}{n}" for n in range(1, 11))
    sections = split_sections(text)

    assert len(sections) > 1
    assert sections[0].page_from == 1 and sections[-1].page_to == 10
    for before, after in zip(sections, sections[1:]):
        assert after.page_from == before.page_to + 1


def test_a_long_section_is_cut_and_nothing_is_lost():
    paragraphs = [f"Đoạn {n}. {BODY}" for n in range(30)]
    sections = split_sections("# Một mục dài\n" + "\n\n".join(paragraphs) + "\n# Mục sau\n" + BODY)

    assert [s.title for s in sections][:2] == ["Một mục dài", "Một mục dài (2)"]
    assert all(count_tokens(s.content) <= MAX_TOKENS * 1.1 for s in sections)
    joined = "\n".join(s.content for s in sections)
    assert all(f"Đoạn {n}. " in joined for n in range(30))


def test_a_short_text_is_one_section_and_an_empty_one_none():
    assert [s.content for s in split_sections("Chỉ một câu.")] == ["Chỉ một câu."]
    assert split_sections("--- Page 1 ---\n\n--- Page 2 ---\n") == []


def test_a_bare_heading_takes_its_title_from_the_line_below():
    sections = split_sections("Bài 3:\nQuy trình quản lý dự án\n" + "Nội dung của bài học này. " * 60)

    assert [section.title for section in sections] == ["Bài 3: Quy trình quản lý dự án"]


def test_slides_that_go_on_under_one_title_stay_together():
    slide = "Nội dung khá dài của một slide. " * 45
    text = "\n\n".join(
        f"--- Page {n} ---\n{title}\n{slide}"
        for n, title in enumerate(["Mở đầu", "Bản đồ (1/2)", "Bản đồ (2/2)", "Kết"], 1)
    )

    pages = [(section.page_from, section.page_to) for section in split_sections(text)]

    assert not any(last == 2 for _, last in pages) and pages[0][0] == 1 and pages[-1][1] == 4
