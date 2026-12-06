"""Dropping attachments that nothing uses any more."""

from __future__ import annotations

import logging

from .store import get_attachment_store

logger = logging.getLogger(__name__)


async def discard_unused(ids: list[str], *, keep: set[str] = frozenset()) -> None:
    """Delete the attachments among *ids* that no question of the account came
    with and that are not in *keep* (a learning path's sources)."""
    from masterly.services.session.store import get_session_store

    attachments = get_attachment_store()
    sessions = get_session_store()
    for attachment_id in dict.fromkeys(ids):
        if attachment_id in keep:
            continue
        try:
            kept = await attachments.get(attachment_id)
            if kept is not None and not await sessions.uses_attachment(kept.id):
                await attachments.delete(kept)
        except Exception:
            logger.warning("Could not discard attachment %s", attachment_id)


__all__ = ["discard_unused"]
