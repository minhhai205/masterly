"""A copy of one of the account's conversations, kept as an attachment."""

from __future__ import annotations

from masterly.core.citations import strip_citation_marks
from masterly.services.session.context_builder import format_messages_as_transcript
from masterly.services.session.store import get_session_store

from .store import AttachmentRecord, get_attachment_store


class ConversationNotFound(LookupError):
    """No such conversation, or nothing in it yet."""


async def copy_conversation(session_id: str) -> AttachmentRecord:
    """The conversation as it reads now; what is added to it later is not included.

    Raises :class:`ConversationNotFound`, or ``AttachmentError`` when it has no text.
    """
    store = get_session_store()
    session = await store.get_session(session_id)
    last = await store.get_last_message(session_id)
    if session is None or last is None:
        raise ConversationNotFound(session_id)
    messages = await store.get_messages_for_context(session_id, leaf_message_id=last["id"])
    # Its source numbers belong to that conversation and name nothing here.
    transcript = strip_citation_marks(format_messages_as_transcript(messages))
    return await get_attachment_store().add_conversation(
        session["id"], session["title"], transcript
    )


__all__ = ["ConversationNotFound", "copy_conversation"]
