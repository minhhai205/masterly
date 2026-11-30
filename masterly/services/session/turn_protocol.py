"""Commands the browser sends on ``/ws``.

Every command carries ``protocol_version``; an unknown field or version is
refused rather than half-understood. Server events are the stored turn events
(see ``ChatStore``) plus ``command_ack``, ``protocol_error``, ``active_turn_info``
and ``pong``.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

PROTOCOL_VERSION: Literal["1.0"] = "1.0"
MAX_MESSAGE_CHARS = 100_000


class _Command(BaseModel):
    model_config = ConfigDict(extra="forbid")

    protocol_version: Literal["1.0"]


class StartTurn(_Command):
    """Ask a question.

    ``parent_message_id`` left out continues the conversation; given, even as
    null, it starts a branch after that message (null: at the very start), which
    is what editing an earlier question does.
    """

    type: Literal["start_turn"]
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    session_id: str | None = None
    workspace_id: str | None = None
    parent_message_id: int | None = None

    @property
    def branches(self) -> bool:
        return "parent_message_id" in self.model_fields_set


class Regenerate(_Command):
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


class CheckActiveTurn(_Command):
    type: Literal["check_active_turn"]
    session_id: str = Field(min_length=1)


class Ping(_Command):
    type: Literal["ping"]


Command = Annotated[
    StartTurn | Regenerate | SubscribeTurn | Unsubscribe | CancelTurn | CheckActiveTurn | Ping,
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
    "SubscribeTurn",
    "Unsubscribe",
    "parse_command",
]
