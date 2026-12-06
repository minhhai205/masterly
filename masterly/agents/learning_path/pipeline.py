"""The tutor's answer loop.

The same loop engine chat runs, with the tutor's protocol as the foundation of
its prompt instead of chat's: what this conversation is for (its mode) sits
right after who the tutor is, because it frames everything below it. The tool
surface is chat's plus the tutor's own, so moving into a path never takes a
tool away.
"""

from __future__ import annotations

from masterly.agents.loop.pipeline import AgenticLoopPipeline
from masterly.agents.loop.prompt_blocks import LoopPromptAssembler, PromptBlock
from masterly.capabilities.learning_path.loop import MODE_KEY
from masterly.capabilities.learning_path.mode import normalize_mode
from masterly.core.context import UnifiedContext


class TutorPromptAssembler(LoopPromptAssembler):
    def foundation_blocks(self, context: UnifiedContext) -> list[PromptBlock]:
        mode = normalize_mode(context.metadata.get(MODE_KEY))
        return [
            PromptBlock("tutor", self._t("general")),
            PromptBlock("session_mode", self._t(f"session.{mode}")),
            PromptBlock("runtime_context", self._runtime_context_block()),
            PromptBlock("runtime_policy", self._t("runtime_policy")),
            PromptBlock("tutor_loop", self._t("loop.system")),
            PromptBlock("tutor_playbook", self._t("playbook")),
        ]


class TutorLoopPipeline(AgenticLoopPipeline):
    prompt_module = "learning_path"
    prompt_agent = "tutor_loop"
    prompt_base_module = "chat"
    prompt_base_agent = "agentic_chat"
    prompt_assembler_class = TutorPromptAssembler


__all__ = ["TutorLoopPipeline", "TutorPromptAssembler"]
