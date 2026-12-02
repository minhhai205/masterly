"""The learning path's hooks on the answer loop.

Active when a turn belongs to a path's conversation. It adds the tutor's tools to
what a chat turn would have, and gives them the server-owned arguments: which
path, which mode, which conversation and turn.
"""

from __future__ import annotations

from typing import Any

from masterly.capabilities.learning_path.tools import TUTOR_TOOL_NAMES
from masterly.capabilities.protocol import PromptBlock
from masterly.core.context import UnifiedContext

PATH_KEY = "learning_path_id"
MODE_KEY = "learning_mode"


class LearningPathLoop:
    name = "learning_path"
    owned_tools = TUTOR_TOOL_NAMES

    def is_active(self, context: UnifiedContext) -> bool:
        return bool(context.metadata.get(PATH_KEY))

    def system_block(
        self, context: UnifiedContext, *, language: str, prompts: dict[str, Any]
    ) -> PromptBlock | None:
        # The tutor's protocol is the foundation of its own prompt pack.
        return None

    def augment_kwargs(
        self, tool_name: str, kwargs: dict[str, Any], context: UnifiedContext
    ) -> dict[str, Any]:
        if not self.is_active(context) or tool_name not in TUTOR_TOOL_NAMES:
            return kwargs
        return {
            **kwargs,
            "_path_id": str(context.metadata.get(PATH_KEY) or ""),
            "_learning_mode": context.metadata.get(MODE_KEY),
            "_session_id": str(context.session_id or ""),
            "_turn_id": str(context.runtime.turn_id or ""),
            # Where the path's materials are read, by the id the model knows them by.
            "_attachments": context.runtime.attachments,
        }

    def pre_loop_seed(self, context: UnifiedContext) -> str:
        return ""


__all__ = ["MODE_KEY", "PATH_KEY", "LearningPathLoop"]
