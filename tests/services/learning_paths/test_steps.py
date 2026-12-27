"""The steps between the documents' concepts and the outline."""

from __future__ import annotations

from masterly.services.knowledge.store import SectionRecord
from masterly.services.learning_paths import choosing, merging, relating
from masterly.services.learning_paths.found import Found, path_language
from masterly.services.llm.structured import NoAnswer
from tests.services.learning_paths.helpers import FakeModel, run


def concept(name, *ideas, place=0, document="d", section="s"):
    return Found(
        name,
        [{"text": text, "quote": text, "page": 1, "source": f"c-{name}"} for text in ideas or (name,)],
        sources=[f"c-{name}"],
        names=[name],
        places={document: (place, 0)},
        sections=[section],
    )


def section(key, content):
    return SectionRecord(key, "d", 0, key, content, 1, 1, "ready")


async def far_apart(texts):
    return [[1.0 if i == j else 0.0 for j in range(8)] for i in range(len(texts))]


# --- merging -------------------------------------------------------------------


def test_the_same_concept_from_two_places_becomes_one(needs_db, monkeypatch):
    def join(prompt):
        assert "Names: Ngăn xếp | Stack" in prompt
        return [{"group": 1, "name": "Ngăn xếp", "ideas": [{"text": "vào sau ra trước", "from": [1, 3]}]}]

    model = FakeModel().install(monkeypatch, merging)
    model.answers = {
        "same": lambda prompt: [
            {"pair": n}
            for n, block in enumerate(prompt.split("Pair ")[1:], 1)
            if "Ngăn xếp" in block and "Stack" in block
        ],
        "concepts": join,
    }
    concepts = [
        concept("Ngăn xếp", "vào sau ra trước", "một đầu", place=3),
        concept("Hàng đợi", "vào trước ra trước", place=4),
        concept("Stack", "LIFO", place=1, document="e", section="t"),
    ]
    merged = run(lambda: merging.merge(concepts, far_apart))

    stack = next(c for c in merged if c.name == "Ngăn xếp")
    assert len(merged) == 2
    # The idea the model left out is put back.
    assert [idea["text"] for idea in stack.ideas] == ["vào sau ra trước", "một đầu"]
    assert stack.sources == ["c-Ngăn xếp", "c-Stack"]
    assert stack.places == {"d": (3, 0), "e": (1, 0)} and stack.sections == ["s", "t"]


def test_same_names_merge_even_when_the_model_cannot_join_them(needs_db, monkeypatch):
    model = FakeModel().install(monkeypatch, merging)
    model.answers = {"concepts": NoAnswer("x")}
    concepts = [
        concept("Cây nhị phân", "a", "b", "c", place=0),
        concept("cây  nhị phân", "A", "d", "e", place=2),
    ]
    merged = run(lambda: merging.merge(concepts, far_apart))

    assert [idea["text"] for c in merged for idea in c.ideas] == ["a", "b", "c", "d", "e"]
    assert all(len(c.ideas) <= 4 for c in merged) and len({c.name for c in merged}) == 2


# --- relating ------------------------------------------------------------------


def test_a_relation_against_the_documents_needs_a_passage_and_a_yes(monkeypatch):
    concepts = [
        concept("Sắp xếp trộn", place=0, section="s0"),
        concept("Đệ quy", place=1, section="s1"),
        concept("Độ phức tạp", place=2, section="s2"),
        concept("Chia để trị", place=3, section="s3"),
    ]
    sections = {
        "s0": section("s0", "Sắp xếp trộn gọi đệ\nquy trên hai nửa. Độ phức tạp bàn ở chương sau."),
        "s1": section("s1", ""),
        "s2": section("s2", ""),
        "s3": section("s3", ""),
    }
    model = FakeModel().install(monkeypatch, relating)
    model.answers = {
        "relations": [
            {"concept": 1, "requires": 2, "reason": "tự gọi lại"},
            {"concept": 1, "requires": 3, "reason": "nhắc tới"},
            {"concept": 1, "requires": 4, "reason": "không có trong bài"},
            {"concept": 3, "requires": 2, "reason": "thuận"},
            {"concept": 3, "requires": 3, "reason": "chính nó"},
            {"concept": 9, "requires": 2, "reason": "số lạ"},
        ],
        "confirmed": lambda prompt: [{"item": 1}] if "đệ quy" in prompt else [],
    }
    found = run(lambda: relating.relate(concepts, sections, "vi"))
    names = {c.id: c.name for c in concepts}

    assert {(names[r.concept], names[r.requires]) for r in found} == {
        ("Sắp xếp trộn", "Đệ quy"),
        ("Độ phức tạp", "Đệ quy"),
    }
    assert "Chia để trị" not in model.prompts("confirmed")[0]

    model.answers["confirmed"] = NoAnswer("x")
    found = run(lambda: relating.relate(concepts, sections, "vi"))
    assert [names[r.concept] for r in found] == ["Độ phức tạp"]


# --- choosing ------------------------------------------------------------------


def test_a_document_may_call_a_concept_by_part_of_its_name(monkeypatch):
    concepts = [concept("Sắp xếp trộn", section="1"), concept("Hàm đệ quy", place=1, section="2")]
    sections = {"1": section("1", "Mỗi nửa lại gọi đệ quy sắp xếp trộn."), "2": section("2", "Hàm đệ quy…")}
    model = FakeModel().install(monkeypatch, relating)
    model.answers = {
        "relations": [{"concept": 1, "requires": 2, "reason": "gọi trên từng nửa"}],
        "confirmed": [{"item": 1}],
    }

    found = run(lambda: relating.relate(concepts, sections, "vi"))

    assert [(r.concept, r.requires) for r in found] == [(concepts[0].id, concepts[1].id)]
    assert "gọi đệ quy sắp xếp trộn" in model.prompts("confirmed")[0]


def test_a_concept_the_model_forgets_is_asked_for_again_then_kept(monkeypatch):
    concepts = [concept(name) for name in ("a", "b", "c", "d")]
    model = FakeModel().install(monkeypatch, choosing)
    answers = [
        [{"n": 1, "needed": False}, {"n": 2, "needed": True, "known": True}],
        [{"n": 3, "needed": False, "known": False}],
    ]
    model.answers = {"concepts": lambda prompt: answers.pop(0)}
    choice = run(lambda: choosing.choose(concepts, "mục tiêu", "đã biết b"))

    a, b, _, d = (c.id for c in concepts)
    assert choice.needed == {b, d} and choice.known == {b}
    second = model.prompts("concepts")[1]
    assert "3. c" in second and "4. d" in second and "1. a" not in second
    assert a not in choice.needed


def test_parts_keep_every_concept_in_order(monkeypatch):
    concepts = [concept(name) for name in "abcdef"]
    ids = [c.id for c in concepts]
    model = FakeModel().install(monkeypatch, choosing)
    model.answers = {
        "parts": [
            {"first": 4, "name": "Hai", "objective": "Làm được hai"},
            {"first": 2, "name": "Một", "objective": ""},
            {"first": 99, "name": "Lạ"},
        ]
    }
    parts = run(lambda: choosing.cut_into_parts(concepts, "g", "vi"))
    assert [(p.name, p.concepts) for p in parts] == [("Một", ids[:3]), ("Hai", ids[3:])]

    model.answers = {"parts": NoAnswer("x")}
    parts = run(lambda: choosing.cut_into_parts(concepts, "g", "vi"))
    assert [c for p in parts for c in p.concepts] == ids and parts[0].name == "a"


def test_a_path_is_written_in_the_language_of_the_goal_or_the_documents():
    vietnamese = [Found("Scrum", [{"text": "Nhóm rà soát kết quả"}, {"text": "Sprint lặp lại"}])]
    english = [Found("Scrum", [{"text": "The team reviews the résumé"}])]

    assert path_language("Học về Scrum", "", english, "en") == "vi"
    assert path_language("Scrum", "", vietnamese, "en") == "vi"
    assert path_language("Learn Scrum", "", english, "en") == "en"
    assert path_language("Scrum", "", english, "vi") == "vi"


def test_the_documents_the_learner_chose_are_shown_when_choosing(monkeypatch):
    model = FakeModel().install(monkeypatch, choosing)

    run(lambda: choosing.choose([Found("a", [])], "mục tiêu", "", ["bai3.pdf – Bài 3"]))

    assert "Documents the learner chose:\n- bai3.pdf – Bài 3" in model.prompts("concepts")[0]
