"""A fake model and embedding for building paths."""

from __future__ import annotations

import asyncio

from masterly.db.engine import dispose_engine


def run(work):
    async def main():
        try:
            return await work()
        finally:
            await dispose_engine()

    return asyncio.run(main())


class FakeModel:
    """Answers by the key asked for; ``asked`` keeps (key, prompt). An answer is a
    list, an exception to raise, or a function of the prompt."""

    def __init__(self) -> None:
        self.answers: dict = {}
        self.asked: list[tuple[str, str]] = []

    async def ask(self, kind, system, prompt, *, key, seconds=0):
        self.asked.append((key, prompt))
        answer = self.answers.get(key, [])
        if callable(answer):
            answer = answer(prompt)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def install(self, monkeypatch, *modules) -> FakeModel:
        for module in modules:
            monkeypatch.setattr(module, "ask_list", self.ask)
        return self

    def prompts(self, key: str) -> list[str]:
        return [prompt for asked, prompt in self.asked if asked == key]


def number_of(prompt: str, name: str) -> int:
    """The number a listed concept has in *prompt*."""
    for line in prompt.splitlines():
        head, _, rest = line.strip().partition(". ")
        if head.isdigit() and rest.split(" (")[0] == name:
            return int(head)
    raise AssertionError(f"{name} is not in the prompt:\n{prompt}")
