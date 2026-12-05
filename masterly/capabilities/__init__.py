"""Turn-scoped extensions of the chat loop.

A loop capability reuses the full chat tool surface and, when active, adds its
own tools and a system prompt block on top. Chat itself has none; a learning
path's conversations have the tutor.
"""

from __future__ import annotations

from masterly.capabilities.learning_path.loop import LearningPathLoop
from masterly.capabilities.protocol import LoopExtension, PromptBlock
from masterly.core.context import UnifiedContext

LOOP_CAPABILITIES: tuple[LoopExtension, ...] = (LearningPathLoop(),)


def active_loop_capabilities(context: UnifiedContext) -> tuple[LoopExtension, ...]:
    return tuple(cap for cap in LOOP_CAPABILITIES if cap.is_active(context))


def capability_tool_names() -> tuple[str, ...]:
    """Every tool that belongs to a capability, and so never mounts on its own."""
    return tuple(name for cap in LOOP_CAPABILITIES for name in cap.owned_tools)


__all__ = [
    "LOOP_CAPABILITIES",
    "LoopExtension",
    "PromptBlock",
    "active_loop_capabilities",
    "capability_tool_names",
]
