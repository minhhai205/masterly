"""Files and past conversations a learner attaches to a question."""

from .shelf import AttachmentShelf
from .store import (
    AttachmentError,
    AttachmentRecord,
    AttachmentStore,
    get_attachment_store,
)

__all__ = [
    "AttachmentError",
    "AttachmentRecord",
    "AttachmentShelf",
    "AttachmentStore",
    "get_attachment_store",
]
