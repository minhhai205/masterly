"""Tutoring a learning path: its conversations run on the tutor's loop."""

from __future__ import annotations

from masterly.agents.learning_path.pipeline import TutorLoopPipeline
from masterly.core.capability_protocol import CapabilityManifest, TurnCapability
from masterly.core.context import UnifiedContext
from masterly.runtime.stream_bus import StreamBus

CAPABILITY = "learning_path"


class LearningPathCapability(TurnCapability):
    manifest = CapabilityManifest(
        name=CAPABILITY,
        description=(
            "Tutoring on a learning path: one agent loop with the tutor's tools, over a "
            "hard per-type mastery gate."
        ),
        stages=["responding"],
    )

    async def run(self, context: UnifiedContext, stream: StreamBus) -> None:
        await TutorLoopPipeline(language=context.language).run(context, stream)


__all__ = ["CAPABILITY", "LearningPathCapability"]
