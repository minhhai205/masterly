"""The single data object that flows through one turn."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from .citations import CitationLedger


@dataclass
class Attachment:
    """A file or image attached to the user message."""

    type: str  # "image" | "file" | "pdf"
    url: str = ""
    base64: str = ""
    filename: str = ""
    mime_type: str = ""
    id: str = ""
    # Plain-text rendering of a document, for showing what the model read.
    extracted_text: str = ""


@dataclass
class TurnRuntimeContext:
    """Non-serializable execution state owned by the turn runtime."""

    turn_id: str = ""
    wait_for_user_reply: Callable[[], Awaitable[dict[str, Any] | None]] | None = None
    provider_response_state: dict[str, Any] | None = None
    # Private model history and this turn's retained protocol. Display history
    # remains separate.
    model_history: list[dict[str, Any]] | None = None
    model_turn: dict[str, Any] | None = None
    previous_model_turn: dict[str, Any] | None = None
    min_loop_rounds: int = 0
    # What the learner attached on this branch (``AttachmentShelf``).
    attachments: Any = None
    # Numbers the pages the turn finds; seeded with the conversation's earlier ones.
    citations: CitationLedger = field(default_factory=CitationLedger)
    # The knowledge bases the conversation searches (``ChatKnowledge``), if any.
    knowledge: Any = None
    # The note open beside the conversation (``OpenNote``), if any.
    note: Any = None


@dataclass
class InteractionState:
    """Mutable state exchanged between the loop and interactive tools."""

    end_loop: bool = False
    user_answers: list[dict[str, Any]] = field(default_factory=list)
    answer_published: bool = False


@dataclass
class UnifiedContext:
    """Everything a capability or tool needs to process one turn.

    Attributes:
        session_id: The conversation.
        user_message: The question being answered.
        conversation_history: Previous messages in OpenAI format.
        enabled_tools: Tools the request allows; ``None`` allows every
            registered one, ``[]`` allows none.
        active_capability: What runs the turn; ``None`` is the chat.
        attachments: Images and files sent with the question.
        language: Language to write in when the question does not tell.
        memory_context: What is remembered about the learner.
        source_manifest: The attached sources, one line each.
        knowledge_manifest: The chosen knowledge bases and their documents.
        note_manifest: The note open beside the conversation, and what is selected in it.
        runtime: Private callbacks and provider state.
        interaction: Mutable user/loop interaction state.
        metadata: Serializable extras for this turn.
    """

    session_id: str = ""
    user_message: str = ""
    conversation_history: list[dict[str, Any]] = field(default_factory=list)
    enabled_tools: list[str] | None = None
    active_capability: str | None = None
    attachments: list[Attachment] = field(default_factory=list)
    language: str = "en"
    memory_context: str = ""
    source_manifest: str = ""
    knowledge_manifest: str = ""
    note_manifest: str = ""
    runtime: TurnRuntimeContext = field(default_factory=TurnRuntimeContext)
    interaction: InteractionState = field(default_factory=InteractionState)
    metadata: dict[str, Any] = field(default_factory=dict)


__all__ = ["Attachment", "InteractionState", "TurnRuntimeContext", "UnifiedContext"]
