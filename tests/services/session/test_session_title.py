"""The title is written in the language of the exchange it names."""

from __future__ import annotations

import asyncio
from contextlib import nullcontext

from masterly.services.session import session_title


def _title(monkeypatch, output):
    seen = {}

    async def fake_stream(**kwargs):
        seen.update(kwargs)
        yield output

    monkeypatch.setattr(session_title, "llm_stream", fake_stream)
    monkeypatch.setattr(session_title, "task_llm_scope", lambda _kind: nullcontext())
    return asyncio.run(session_title.generate_title("Đạo hàm là gì?", "Là tốc độ…")), seen


def test_the_title_follows_the_user_and_falls_back_to_the_question(monkeypatch):
    title, seen = _title(monkeypatch, '"Khái niệm đạo hàm."')
    assert title == "Khái niệm đạo hàm"
    assert "language of the user's own words" in seen["system_prompt"]
    assert _title(monkeypatch, "")[0] == "Đạo hàm là gì?"
