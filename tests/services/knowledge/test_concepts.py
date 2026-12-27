"""Reading a document's sections for the concepts they teach."""

from __future__ import annotations

import pytest

from masterly.services.knowledge import concepts, processing
from masterly.services.knowledge.concepts import extract_concepts, read_section
from masterly.services.knowledge.store import SectionRecord
from masterly.services.llm.structured import NoAnswer
from tests.conftest import new_owner
from tests.services.knowledge.test_processing import embedding, run, store_of  # noqa: F401

TEXT = (
    "--- Page 4 ---\nNgăn xếp là danh sách mà việc thêm và lấy ra chỉ làm ở một đầu.\n"
    "Phần tử vào sau được lấy ra trư-\nớc.\n--- Page 5 ---\nHàng đợi lấy ra phần tử vào trước tiên."
)


def section(content: str = TEXT) -> SectionRecord:
    return SectionRecord("s", "d", 0, "Ngăn xếp", content, 4, 5, "pending")


def concept(name, quote, *ideas, role="definition"):
    return {
        "name": name,
        "role": role,
        "quote": quote,
        "ideas": [{"text": text, "quote": said} for text, said in ideas],
    }


@pytest.fixture
def model(monkeypatch):
    """The model's answers in turn; ``asked`` keeps the prompts."""
    state = {"answers": [], "asked": []}

    async def ask(kind, system, prompt, *, key, seconds=0):
        state["asked"].append((key, prompt))
        answer = state["answers"].pop(0) if state["answers"] else []
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(concepts, "ask_list", ask)
    return state


def test_quotes_give_the_page_and_the_order(model):
    model["answers"] = [
        [
            concept("Hàng đợi", "Hàng đợi lấy ra phần tử", ("vào trước ra trước", "lấy ra phần tử vào trước tiên")),
            concept(
                "Ngăn xếp",
                "Ngăn xếp là danh sách",
                ("vào sau ra trước", "Phần tử vào sau được lấy ra trước"),
                ("một đầu", "chỉ làm ở một đầu"),
            ),
        ]
    ]
    found = run(lambda: read_section(section()))

    assert [(c.name, c.page) for c in found] == [("Ngăn xếp", 4), ("Hàng đợi", 5)]
    # The quote is found although the page breaks the word with a hyphen.
    assert [idea["page"] for idea in found[0].ideas] == [4, 4]


def test_a_concept_taught_by_a_figure_says_so_and_stands_where_the_text_teaches_it(model):
    slides = (
        "--- Page 1 ---\nCác pha\n[Figure: Sơ đồ: Khởi tạo, Đóng dự án, Giám sát dự án]\n"
        "--- Page 2 ---\nGiám sát dự án là đo tiến độ.\n--- Page 3 ---\nĐóng dự án là nghiệm thu."
    )
    model["answers"] = [
        [
            concept("Đóng dự án", "Đóng dự án, Giám sát", ("nghiệm thu", "Đóng dự án là nghiệm thu")),
            concept("Giám sát", "Giám sát dự án]", ("đo", "Giám sát dự án là đo tiến độ")),
            concept("Các pha", "Các pha", ("thứ tự", "Sơ đồ: Khởi tạo, Đóng dự án")),
        ]
    ]

    found = run(lambda: read_section(section(slides)))

    assert [(item.name, item.page) for item in found] == [("Các pha", 1), ("Giám sát", 2), ("Đóng dự án", 3)]
    assert [item.ideas[0].get("figure", False) for item in found] == [True, False, False]


def test_a_quote_not_in_the_text_is_asked_for_again_then_dropped(model):
    model["answers"] = [
        [
            concept("Ngăn xếp", "Ngăn xếp là danh sách", ("một đầu", "ngăn xếp chỉ có một đầu thôi")),
            concept("Danh sách vòng", "Danh sách vòng nối đuôi với đầu", ("vòng", "không hề có câu này")),
        ],
        [{"n": 1, "quote": "chỉ làm ở một đầu"}, {"n": 2, "quote": "vẫn là câu bịa ra"}],
    ]
    found = run(lambda: read_section(section()))

    assert [c.name for c in found] == ["Ngăn xếp"]
    assert found[0].ideas == [{"text": "một đầu", "quote": "chỉ làm ở một đầu", "page": 4}]
    assert model["asked"][1][0] == "quotes"


def test_a_long_section_gets_a_second_look(model):
    model["answers"] = [
        [concept("Ngăn xếp", "Ngăn xếp là danh sách", ("một đầu", "chỉ làm ở một đầu"))],
        [
            concept("Hàng đợi", "Hàng đợi lấy ra phần tử", ("trước", "phần tử vào trước tiên")),
            concept("ngăn xếp", "Ngăn xếp là danh sách", ("lặp", "chỉ làm ở một đầu")),
        ],
    ]
    found = run(lambda: read_section(section(TEXT + "\n" + "Phần luyện tập thêm. " * 200)))

    assert [c.name for c in found] == ["Ngăn xếp", "Hàng đợi"]
    assert "- Ngăn xếp: một đầu" in model["asked"][1][1]


def test_a_section_without_an_answer_is_failed_and_read_again_later(needs_db, embedding, model):  # noqa: F811
    store = store_of(new_owner())

    async def work():
        base = await store.create_base("Cấu trúc dữ liệu")
        document, _ = await store.add_document(base.id, "a.txt", TEXT.encode())
        assert await processing.process(store, document.id) == "ready"

        model["answers"] = [NoAnswer("x")]
        assert await extract_concepts(store, document.id) == 1
        [failed] = await store.sections(document.id)
        assert failed.concepts_status == "failed" and failed.concepts == []

        model["answers"] = [[concept("Ngăn xếp", "Ngăn xếp là danh sách", ("một đầu", "chỉ làm ở một đầu"))]]
        assert await extract_concepts(store, document.id) == 0
        [done] = await store.sections(document.id)
        assert done.concepts_status == "ready" and [c.name for c in done.concepts] == ["Ngăn xếp"]

        asked = len(model["asked"])
        assert await extract_concepts(store, document.id) == 0
        assert len(model["asked"]) == asked
        after = await store.get_document(document.id)
        assert (after.status, after.stage) == ("ready", "")

    run(work)
