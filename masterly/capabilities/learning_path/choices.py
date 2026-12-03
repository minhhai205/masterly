"""Reading the options of a choice question as the tutor sends them.

The tutor is asked for ``{label, body}`` objects, but a model that also sees
``ask_user`` sends ``{label, description}`` too, or plain ``"A: text"`` strings.
Each shape is read into the same ``[{label, body}]`` list; an unreadable entry
is passed back so the refusal can name it.
"""

from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

from masterly.learning.pending import OPTION_PREFIX_RE, positional_label

#: Where an option object keeps its answer text; ``description`` is ``ask_user``'s key.
_OPTION_BODY_KEYS = ("body", "description", "text", "content", "answer", "value", "option")
_OPTION_LABEL_KEYS = ("label", "key", "letter", "id")
#: A label with no answer text of its own: ``"A"``, ``"A."``, ``"B)"``.
_BARE_LABEL_RE = re.compile(r"^\s*([A-Za-z0-9])\s*[.):-]?\s*$")


def _scalar_text(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ""
    return str(value).strip()


def _first_text(entry: Mapping[Any, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        text = _scalar_text(entry.get(key))
        if text:
            return text
    return ""


def split_label_and_body(text: str) -> tuple[str, str]:
    """``"A: body"`` → ``("A", "body")``; text with no label → ``("", text)``."""
    match = OPTION_PREFIX_RE.match(text)
    if match is None:
        return "", text
    return match.group(1).upper(), match.group(2).strip()


def _option_object(entry: Any) -> dict[str, str] | None:
    """One option, or ``None`` if unreadable.

    A bare label is joined to its text; a label that already holds the text is
    split, and a description sent beside it is dropped (it says what picking the
    option means, which belongs in the explanation). A label with no text keeps
    an empty body, so the caller rejects it as a bare label.
    """
    if isinstance(entry, Mapping):
        label = _first_text(entry, _OPTION_LABEL_KEYS)
        body = _first_text(entry, _OPTION_BODY_KEYS)
        bare = _BARE_LABEL_RE.match(label) if label else None
        if bare is not None:
            return {"label": bare.group(1).upper(), "body": body}
        if label:
            split_label, split_body = split_label_and_body(label)
            return {"label": split_label, "body": split_body}
        return {"label": "", "body": body} if body else None
    text = _scalar_text(entry)
    if not text:
        return None
    label, body = split_label_and_body(text)
    return {"label": label, "body": body}


def read_option_objects(raw: Any) -> tuple[list[dict[str, str]], list[Any]] | None:
    """``(options, unreadable entries)``, or ``None`` when every entry is a plain string.

    Plain strings are labelled as a group by ``pending.parse_options`` instead.
    """
    if isinstance(raw, Mapping):
        # ``{"A": "first answer", …}``.
        mapped = [
            {"label": label, "body": body}
            for label, body in (
                (_scalar_text(key), _scalar_text(value)) for key, value in raw.items()
            )
            if label and body
        ]
        return (mapped, []) if len(mapped) == len(raw) and mapped else None
    if not isinstance(raw, (list, tuple)):
        return None
    if all(isinstance(entry, str) for entry in raw):
        return None
    read: list[dict[str, str]] = []
    unreadable: list[Any] = []
    for entry in raw:
        option = _option_object(entry)
        if option is None:
            unreadable.append(entry)
            continue
        read.append(option)
    return read, unreadable


def labelled_options(options: list[dict[str, str]]) -> list[dict[str, str]]:
    """Give an option sent without a label the one its position implies."""
    return [
        {"label": option["label"] or positional_label(index), "body": option["body"]}
        for index, option in enumerate(options)
    ]


# A restated option inside prose: an optional bullet, the label, a separator,
# then that option's own text.
_OPTION_ECHO_TEMPLATE = r"(?:[-*+]\s*)?(?:\*\*)?{label}(?:\*\*)?\s*[.):]\s*{body}"


def strip_echoed_options(question: str, options: dict[str, str]) -> tuple[str, bool]:
    """Remove an option list the question also spelled out; whether one was removed.

    The card lists the options itself, so a stem restating them shows every
    choice twice. Only a list goes (two or more label-and-text pairs); a stem
    that quotes one option is fine, and a stem that is nothing but its options
    is left for validation to refuse.
    """
    stem = str(question or "")
    if len(options) < 2 or not stem.strip():
        return stem, False
    echo_starts: list[int] = []
    for label, body in options.items():
        needle = str(body or "").strip()
        if not needle:
            continue
        pattern = _OPTION_ECHO_TEMPLATE.format(
            label=re.escape(str(label).strip()), body=re.escape(needle)
        )
        match = re.search(pattern, stem, re.IGNORECASE)
        if match is not None:
            echo_starts.append(match.start())
    if len(echo_starts) < 2:
        return stem, False
    head = stem[: min(echo_starts)].rstrip().rstrip("-*+").rstrip()
    if not head:
        return stem, False
    return head, True


__all__ = [
    "labelled_options",
    "read_option_objects",
    "split_label_and_body",
    "strip_echoed_options",
]
