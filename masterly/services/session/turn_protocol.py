"""Commands the browser sends on ``/ws``.

Every command carries ``protocol_version``; an unknown field or version is
refused rather than half-understood. Server events are the stored turn events
(see ``ChatStore``) plus ``command_ack``, ``protocol_error``, ``active_turn_info``
and ``pong``.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from masterly.tools.ask_user import MAX_QUESTIONS

PROTOCOL_VERSION: Literal["1.0"] = "1.0"
MAX_MESSAGE_CHARS = 100_000
MAX_REPLY_CHARS = 4000
MAX_ATTACHMENTS = 10
# Knowledge bases one conversation searches at once.
MAX_KNOWLEDGE_BASES = 5
_UUID = "^[0-9a-fA-F-]{32,36}$"
MAX_NOTE_SELECTION_CHARS = 20_000


class _Command(BaseModel):
    model_config = ConfigDict(extra="forbid")

    protocol_version: Literal["1.0"]


class ModelChoice(BaseModel):
    """One of the group's language models, by its place in the catalog."""

    model_config = ConfigDict(extra="forbid")

    profile_id: str = Field(min_length=1, max_length=200)
    model_id: str = Field(min_length=1, max_length=200)


class NoteSelectionRef(BaseModel):
    """Lines selected in the open note: their text and where they are."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_NOTE_SELECTION_CHARS)
    first_line: int = Field(ge=1)
    last_line: int = Field(ge=1)


class NoteRef(BaseModel):
    """The note open beside the conversation as the question is asked."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=_UUID)
    selection: NoteSelectionRef | None = None


class _Asks(_Command):
    # The model to answer with, from now on: null is the group's default, and
    # left out is whatever the conversation already uses.
    model: ModelChoice | None = None
    # The knowledge bases to search, from now on: left out is what the
    # conversation already searches; empty is none.
    knowledge_bases: list[Annotated[str, Field(pattern=_UUID)]] = Field(
        default_factory=list, max_length=MAX_KNOWLEDGE_BASES
    )

    # The note open beside the conversation: the answer reads it and may change it.
    note: NoteRef | None = None

    @property
    def chooses_model(self) -> bool:
        return "model" in self.model_fields_set

    @property
    def chooses_knowledge(self) -> bool:
        return "knowledge_bases" in self.model_fields_set


class StudyAction(BaseModel):
    """What the learner did in a learning path's conversation, other than write to the tutor.

    ``answer``, ``unknown``, ``hint``, ``report`` (it is wrong) and ``regrade`` are about
    a question; ``later`` and ``learn`` about a concept or a part; ``review`` goes over a
    concept, a part, everything (``scope`` "all") or what is due.
    """

    model_config = ConfigDict(extra="forbid")

    action: Literal[
        "continue", "answer", "unknown", "hint", "report", "regrade", "later", "learn", "review"
    ]
    question_id: str | None = Field(default=None, pattern=_UUID)
    text: str = Field(default="", max_length=MAX_REPLY_CHARS)
    concept_id: str | None = Field(default=None, pattern=_UUID)
    part_id: str | None = Field(default=None, pattern=_UUID)
    scope: Literal["due", "all"] | None = None

    @model_validator(mode="after")
    def _names_what_it_is_about(self) -> StudyAction:
        if self.action in ("answer", "unknown", "hint", "report", "regrade") and not self.question_id:
            raise ValueError("this action is about a question")
        if self.action == "answer" and not self.text.strip():
            raise ValueError("an answer needs a text")
        return self


class StartTurn(_Asks):
    """Ask a question.

    ``parent_message_id`` left out continues the conversation; given, even as
    null, it starts a branch after that message (null: at the very start), which
    is what editing an earlier question does.
    """

    type: Literal["start_turn"]
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    session_id: str | None = None
    workspace_id: str | None = None
    # A new conversation on this learning path (only without ``session_id``).
    path_id: str | None = Field(default=None, min_length=1, max_length=64)
    parent_message_id: int | None = None
    # What the question comes with: ids given out by ``/api/v1/attachments``.
    attachments: list[Annotated[str, Field(pattern="^[0-9a-f]{32}$")]] = Field(
        default_factory=list, max_length=MAX_ATTACHMENTS
    )
    # On a learning path: what the learner did; left out, the message is for the tutor.
    study: StudyAction | None = None

    @property
    def branches(self) -> bool:
        return "parent_message_id" in self.model_fields_set

    @model_validator(mode="after")
    def _path_opens_a_conversation(self) -> StartTurn:
        if self.path_id is not None and self.session_id is not None:
            raise ValueError("path_id opens a new conversation; it cannot go with session_id")
        return self


class Regenerate(_Asks):
    """Answer the last question of the conversation again."""

    type: Literal["regenerate"]
    session_id: str = Field(min_length=1)


class SubscribeTurn(_Command):
    """Receive a turn's events after ``after_seq``, stored ones first."""

    type: Literal["subscribe_turn"]
    turn_id: str = Field(min_length=1)
    after_seq: int = Field(default=0, ge=0)


class Unsubscribe(_Command):
    type: Literal["unsubscribe"]
    turn_id: str = Field(min_length=1)


class CancelTurn(_Command):
    type: Literal["cancel_turn"]
    turn_id: str = Field(min_length=1)
    command_id: str = Field(min_length=1)


class ReplyAnswer(BaseModel):
    """The answer to one question of a card; empty text skips it."""

    model_config = ConfigDict(extra="forbid")

    question_id: str = Field(min_length=1, max_length=200)
    text: str = Field(default="", max_length=MAX_REPLY_CHARS)


class SubmitReply(_Command):
    """Answer the questions a turn is paused on: each of them, or in one text."""

    type: Literal["submit_reply"]
    turn_id: str = Field(min_length=1)
    command_id: str = Field(min_length=1)
    text: str = Field(default="", max_length=MAX_REPLY_CHARS)
    answers: list[ReplyAnswer] = Field(default_factory=list, max_length=MAX_QUESTIONS)

    @model_validator(mode="after")
    def _says_something(self) -> SubmitReply:
        if not self.answers and not self.text.strip():
            raise ValueError("a reply needs a text or answers")
        return self


class CheckActiveTurn(_Command):
    type: Literal["check_active_turn"]
    session_id: str = Field(min_length=1)


class Ping(_Command):
    type: Literal["ping"]


Command = Annotated[
    StartTurn
    | Regenerate
    | SubscribeTurn
    | Unsubscribe
    | CancelTurn
    | SubmitReply
    | CheckActiveTurn
    | Ping,
    Field(discriminator="type"),
]

_ADAPTER: TypeAdapter[Any] = TypeAdapter(Command)


def parse_command(data: Any) -> Any:
    """The typed command; raises ``pydantic.ValidationError`` when it is none."""
    return _ADAPTER.validate_python(data)


__all__ = [
    "CancelTurn",
    "CheckActiveTurn",
    "PROTOCOL_VERSION",
    "Ping",
    "Regenerate",
    "StartTurn",
    "StudyAction",
    "SubmitReply",
    "SubscribeTurn",
    "Unsubscribe",
    "parse_command",
]
