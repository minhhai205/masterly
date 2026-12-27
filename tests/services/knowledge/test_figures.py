"""Figures put into a document's text, and taken out of its passages again."""

from __future__ import annotations

from masterly.services.knowledge.figures import Figure, with_figures, without_figures
from masterly.services.knowledge.processing import _Pictures, _sections

SLIDES = (
    "--- Page 1 ---\nMô hình thác nước\n\n--- Page 2 ---\nƯu điểm\n- Đơn giản\n\n"
    "--- Page 3 ---\nTổng kết"
)


def test_a_figure_stands_at_the_end_of_its_page():
    figures = [Figure("Năm bước\nnối tiếp nhau", "a", 1), Figure("Bảng", "b", 1), Figure("Cuối", "c", 3)]

    text = with_figures(SLIDES, figures)

    assert text == (
        "--- Page 1 ---\nMô hình thác nước\n\n[Figure: Năm bước nối tiếp nhau]\n\n[Figure: Bảng]\n\n"
        "--- Page 2 ---\nƯu điểm\n- Đơn giản\n\n--- Page 3 ---\nTổng kết\n\n[Figure: Cuối]"
    )
    assert "Figure" not in without_figures(text, figures)


def test_a_figure_without_a_page_follows_its_paragraph():
    text = "Cây là đồ thị.\n\nVí dụ sau.\n\nHàng đợi.\n\nVí dụ sau.\n\nHết."
    figures = [
        Figure("một cây", "a", after="Ví dụ  sau."),
        Figure("một hàng", "b", after="Hàng đợi."),
        Figure("không rõ chỗ", "c", after="Đoạn không có"),
    ]

    lines = [line for line in with_figures(text, figures).split("\n") if line]

    assert lines == [
        "Cây là đồ thị.",
        "Ví dụ sau.",
        "[Figure: một cây]",
        "Hàng đợi.",
        "[Figure: một hàng]",
        "[Figure: không rõ chỗ]",
        "Ví dụ sau.",
        "Hết.",
    ]


def test_sections_hold_the_figures_and_passages_keep_them_apart():
    pictures = _Pictures(figures=[Figure("Năm bước nối tiếp nhau", "a", 1)])

    (section,) = _sections(SLIDES, [], pictures)

    assert "[Figure: Năm bước nối tiếp nhau]" in section.content
    assert [(chunk.content, chunk.page_from, chunk.image) for chunk in section.chunks[-1:]] == [
        ("[Figure, page 1] Năm bước nối tiếp nhau", 1, "a")
    ]
    assert all("Năm bước" not in chunk.content for chunk in section.chunks[:-1])


def test_a_document_of_figures_alone_still_has_a_section():
    pictures = _Pictures(figures=[Figure("Sơ đồ mạng", "a", 1), Figure("Sơ đồ lớp", "b", 2)], place="slide")

    (section,) = _sections("--- Slide 1 ---\n\n--- Slide 2 ---\n", [], pictures)

    assert [chunk.content for chunk in section.chunks] == [
        "[Figure, slide 1] Sơ đồ mạng",
        "[Figure, slide 2] Sơ đồ lớp",
    ]
