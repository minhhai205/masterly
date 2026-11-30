"""Agentic chat capability."""

from __future__ import annotations

from masterly.agents.chat.agentic_pipeline import AgenticChatPipeline
from masterly.core.capability_protocol import CapabilityManifest, TurnCapability
from masterly.core.context import UnifiedContext
from masterly.runtime.stream_bus import StreamBus


class ChatCapability(TurnCapability):
    manifest = CapabilityManifest(
        name="chat",
        description=(
            "Agentic chat: an exploring agent loop with tools, followed by "
            "a respond stage that streams the answer."
        ),
        stages=["exploring", "responding"],
    )

    async def run(self, context: UnifiedContext, stream: StreamBus) -> None:
        await AgenticChatPipeline(language=context.language).run(context, stream)
