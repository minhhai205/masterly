"""The "write in this language" instruction appended to prompts."""

from __future__ import annotations

_LANGUAGE_LABELS = {"vi": "Tiếng Việt", "en": "English"}


def normalize_language(language: str | None) -> str:
    return (language or "en").strip().lower() or "en"


def language_label(language: str | None) -> str:
    return _LANGUAGE_LABELS.get(normalize_language(language), "English")


_OVERRIDE = (
    "This is the default output language, not a restriction on the reader: if "
    "the user explicitly asks you to answer in another language, honour that "
    "request and keep to it for the rest of the conversation."
)


def language_directive(language: str | None, *, allow_user_override: bool = False) -> str:
    """An instruction to write in ``language``.

    ``allow_user_override`` adds one sentence letting the user change it by
    asking. Conversations want it; text produced with no user in the loop keeps
    the strict form.
    """
    body = (
        f"\n\n[Language] Write ALL reader-facing text strictly in {language_label(language)}. "
        "Do NOT switch languages even if the source material, JSON keys, or "
        "examples in this prompt are in a different language. Keep proper "
        "nouns (people, products, formula symbols) in their original form."
    )
    return f"{body} {_OVERRIDE}" if allow_user_override else body


def append_language_directive(
    system_prompt: str | None,
    language: str | None,
    *,
    allow_user_override: bool = False,
) -> str:
    base = (system_prompt or "").rstrip()
    directive = language_directive(language, allow_user_override=allow_user_override).strip()
    return f"{base}\n\n{directive}" if base else directive


__all__ = [
    "append_language_directive",
    "language_directive",
    "language_label",
    "normalize_language",
]
