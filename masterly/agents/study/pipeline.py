"""The tutor's voice: chat's answer loop, told what to say this turn.

The brief and the sources are part of the system prompt, which is written anew each
turn, so a long conversation does not fill up with the passages of every lesson.
"""

from __future__ import annotations

from masterly.agents.loop.pipeline import AgenticLoopPipeline
from masterly.agents.loop.prompt_blocks import LoopPromptAssembler, PromptBlock
from masterly.core.context import UnifiedContext

BRIEF_KEY = "study_brief"
SOURCES_KEY = "study_sources"


class StudyPromptAssembler(LoopPromptAssembler):
    def foundation_blocks(self, context: UnifiedContext) -> list[PromptBlock]:
        return [
            PromptBlock("tutor", self._t("general")),
            PromptBlock("runtime_context", self._runtime_context_block()),
            PromptBlock("runtime_policy", self._t("runtime_policy")),
            PromptBlock("loop", self._t("loop.system")),
            PromptBlock("lesson_sources", str(context.metadata.get(SOURCES_KEY) or "")),
            PromptBlock("this_turn", str(context.metadata.get(BRIEF_KEY) or "")),
        ]


class StudyPipeline(AgenticLoopPipeline):
    prompt_module = "study"
    prompt_agent = "study"
    prompt_base_module = "chat"
    prompt_base_agent = "agentic_chat"
    prompt_assembler_class = StudyPromptAssembler


__all__ = ["BRIEF_KEY", "SOURCES_KEY", "StudyPipeline", "StudyPromptAssembler"]
