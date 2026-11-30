"""Chat's binding of the agent loop.

Chat is the loop the base host describes, so this is only a name: the
exploring-loop protocol, the tool surface and the prompt pack in
``agents/chat/prompts`` are all the defaults declared on
:class:`~masterly.agents.loop.pipeline.AgenticLoopPipeline`.
"""

from __future__ import annotations

from masterly.agents.loop.pipeline import AgenticLoopPipeline


class AgenticChatPipeline(AgenticLoopPipeline):
    """Run a chat turn as one exploring agent loop."""


__all__ = ["AgenticChatPipeline"]
