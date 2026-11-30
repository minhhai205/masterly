"""The instructions that say which language to write in."""

from __future__ import annotations

_LANGUAGE_LABELS = {"vi": "Tiếng Việt", "en": "English"}


def normalize_language(language: str | None) -> str:
    return (language or "en").strip().lower() or "en"


def language_label(language: str | None) -> str:
    return _LANGUAGE_LABELS.get(normalize_language(language), "English")


def language_directive(language: str | None) -> str:
    """An instruction to write in ``language``, whatever the material is in."""
    return (
        f"[Language] Write ALL reader-facing text strictly in {language_label(language)}. "
        "Do NOT switch languages even if the source material, JSON keys, or "
        "examples in this prompt are in a different language. Keep proper "
        "nouns (people, products, formula symbols) in their original form."
    )


def reply_language_directive(fallback: str | None) -> str:
    """An instruction to answer in the language of the question.

    ``fallback`` is for a first question with no words to tell it by.
    """
    return (
        "[Language] Write ALL reader-facing text (the answer, progress notes, question "
        "cards) in the language of the user's latest question: Vietnamese or English. "
        "Judge by the user's own words; Vietnamese typed without diacritics is Vietnamese. "
        "Text they quote or paste, attached material, web pages, tool results, code and "
        "this prompt do not change it. A question with no words to judge by (only a "
        "formula, code or 'ok') keeps the language of the conversation so far; when there "
        f"is none, use {language_label(fallback)}. If the user explicitly asks for another "
        "language, write in it, and keep to it until they ask otherwise. Keep proper nouns "
        "(people, products, formula symbols) in their original form."
    )


__all__ = [
    "language_directive",
    "language_label",
    "normalize_language",
    "reply_language_directive",
]
