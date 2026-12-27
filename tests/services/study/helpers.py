"""A path to study kept in memory, and a model that answers as it is told."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from masterly.services.study import flow as flow_module
from masterly.services.study import grading, questions
from masterly.services.study.flow import StudyFlow
from masterly.services.study.questions import write_question
from masterly.services.study.store import StudyConcept, StudyPart, StudyPath
from tests.services.learning_paths.helpers import FakeModel

NOW = datetime(2026, 12, 27, 2, tzinfo=UTC)
KEY = "Đáp án đúng là vào sau ra trước"


class MemoryStore:
    """Stands in for ``StudyStore``: the path itself is what is kept."""

    def __init__(self) -> None:
        self.saves = 0

    async def save(self, path_id, *, questions=(), concepts=(), parts=()):
        self.saves += 1
        return True


def a_path(**parts) -> StudyPath:
    """``a_path(Một={"A": 2, "B": ("A",)})``: a concept with its number of ideas, or with
    what it needs first (then it has one idea)."""
    made = []
    for part_name, concepts in parts.items():
        part = StudyPart(part_name, part_name, f"Làm được {part_name}", "new")
        for name, given in concepts.items():
            count = given if isinstance(given, int) else 1
            requires = [] if isinstance(given, int) else [(base, "cần trước") for base in given]
            part.concepts.append(
                StudyConcept(
                    name,
                    part.id,
                    name,
                    "new",
                    [{"text": f"{name} ý {n}", "quote": "", "page": None} for n in range(1, count + 1)],
                    requires=requires,
                )
            )
        made.append(part)
    return StudyPath("path", "Lộ trình", "Học cấu trúc dữ liệu", "", "active", "", True, made)


class Study:
    """Drives a path turn by turn, as the capability does."""

    def __init__(self, monkeypatch, path: StudyPath) -> None:
        self.path, self.state, self.now = path, {}, NOW
        self.store = MemoryStore()
        self.model = FakeModel().install(monkeypatch, flow_module, grading, questions)
        self.type = "open"
        self.count = 0
        self.model.answers["questions"] = self._question
        self.model.answers["checks"] = [{"key_is_right": True, "answer_is_right": False}]

        async def no_sources(_concept_id):
            return []

        monkeypatch.setattr(flow_module, "passages", no_sources)
        self.flow = None
        self.step = None
        self.question = None

    def _question(self, prompt: str) -> list[dict]:
        self.count += 1
        allowed = prompt.split("Allowed types: ")[1].splitlines()[0]
        kind = self.type if self.type in allowed else "open"
        return [
            {
                "type": kind,
                "ideas": [int(n) for n in prompt.split("idea(s): ")[1].splitlines()[0].split(", ")],
                "prompt": f"{sha256(str(self.count).encode()).hexdigest()}?",
                "explanation": "Vì phần tử vào cuối cùng nằm trên đỉnh.",
                "answer": KEY,
                "options": [{"text": KEY, "misconception": ""}]
                + [{"text": f"Sai {n}", "misconception": f"nhầm {n}"} for n in (1, 2, 3)],
            }
        ]

    def turn(self, action: str = "continue", text: str = "", *, message: str = "", **more):
        """One turn; the question put at its end becomes ``question``."""
        command = {"action": action, "text": text, **more} if action else None
        if action in ("answer", "unknown", "hint", "report", "regrade"):
            command.setdefault("question_id", self.question.id)
        return asyncio.run(self._turn(command, message))

    async def _turn(self, command, message):
        self.now += timedelta(minutes=1)
        self.flow = flow = StudyFlow(self.store, self.path, self.state, now=lambda: self.now)
        await flow.settle(command, message)
        self.step = step = flow.plan()
        question = step.card
        if step.asks:
            written = [await write_question(ask, [], "vi") for ask in step.asks]
            question = flow.posed(step, written)
        await flow.save()
        if question is not None:
            self.question, self.card = question, flow.card(step, question)
        self.state = flow.state
        return step.kind

    def answer(self, *verdicts: str, text: str = "Câu trả lời của tôi", misconception: str = "", **more):
        """Answer the open question so that its ideas get these verdicts ("yes" for all by default)."""
        given = list(verdicts) or ["yes"] * len(self.question.ideas)
        self.model.answers["ideas"] = [
            {
                "idea": idea,
                "verdict": verdict,
                "said": "",
                "misconception": misconception if verdict == "wrong" else "",
            }
            for idea, verdict in zip(self.question.ideas, given, strict=True)
        ]
        return self.turn("answer", text, **more)

    def concept(self, name: str) -> StudyConcept:
        return self.path.concept(name)

    def status(self, name: str) -> str:
        return self.concept(name).status

    def until(self, kind: str, tries: int = 30) -> None:
        """Answer everything right until the turn is of this *kind*."""
        for _ in range(tries):
            if self.step.kind == kind:
                return
            self.answer() if self.step.card or self.step.asks else self.turn()
        raise AssertionError(f"no {kind}: {self.step.kind}")

    @property
    def grade(self) -> dict:
        return self.flow.grades[-1]
