"""Protocol shared by the chat loop and its loop capabilities."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from masterly.core.context import UnifiedContext

@dataclass(frozen=True, slots=True)
class PromptBlock:
    """One named prompt fragment contributed to the loop system prompt."""

    name: str
    content: str


class LoopExtension(Protocol):
    """Optional per-turn extension point for the chat agent loop.

    A loop capability reuses the *full* chat tool surface — every built-in,
    with the user's composer toggles respected exactly as in plain chat — and
    adds its own :attr:`owned_tools` on top when active. It does not curate or
    suppress the reused surface: a mastery turn sees the same built-ins a chat
    turn would, plus the capability's own tools.

    Optional async ``pre_loop`` hook
    --------------------------------
    A capability MAY define::

        async def pre_loop(
            self, context, stream, *, usage=None
        ) -> PromptBlock | None: ...

    which the chat pipeline awaits **once, before the answer loop's first LLM
    call**, when the capability is active. Its returned block is folded into
    the loop's user-message seed (alongside the KB seed) so the answer loop
    treats it as grounding context for the turn. Use it for a bounded
    pre-pass that produces context the loop should have up front.

    This hook is **optional** and not part of the required structural surface:
    the pipeline reads it with a ``getattr(cap, "pre_loop", None)`` default, so
    plain capabilities that omit it are unaffected. ``usage`` is the turn's token tracker, passed so a pre-pass can
    fold its own LLM cost into the turn total.

    Capabilities that own a durable user interaction MAY also define async
    ``on_user_pause(context, ask_user)`` and ``on_user_resume(context,
    ask_user, *, reply_text, answers)`` hooks.  The pipeline invokes them on
    the two sides of an ``ask_user`` wait so state can be committed before a
    disconnect or another LLM round.

    A capability whose tools can repoint the turn at a different target MAY
    declare those tool names as ``rebinding_tools: tuple[str, ...]`` (read with
    a ``getattr`` default, like ``pre_loop``). The dispatcher runs them before
    the round's other calls and re-binds those calls afterwards, so a switch
    and a write issued in the same round cannot land on different targets.

    A capability MAY also define ``finish_instruction(context, final_text)``.
    It is called after a tool-less LLM round and may return a short protocol
    instruction when that round must not finalize the turn. The answer loop
    gives the model one additional round with tools still mounted; capability
    implementations are responsible for keeping the check narrow and bounded.

    A finish-guard capability whose private decision may share a round with a
    tool call MAY additionally define ``tool_round_output_policy(context,
    final_text, tool_names)`` (``"publish"`` / ``"discard"``) and
    ``final_text_override(context, final_text)``. These hooks let it preserve a
    previously accepted public answer while keeping protocol-only prose private.
    """

    name: str
    # Tools this capability registers and contributes when active (added on top
    # of chat's standard composition). Static — so the settings UI can group
    # them under their owning capability without a turn context.
    owned_tools: tuple[str, ...]

    def is_active(self, context: UnifiedContext) -> bool:
        """Whether this capability participates in the current turn."""

    def system_block(
        self,
        context: UnifiedContext,
        *,
        language: str,
        prompts: dict[str, Any],
    ) -> PromptBlock | None:
        """Optional system prompt block contributed by the capability."""

    def augment_kwargs(
        self,
        tool_name: str,
        kwargs: dict[str, Any],
        context: UnifiedContext,
    ) -> dict[str, Any]:
        """Inject server-owned private kwargs for this capability's tools."""

    def pre_loop_seed(self, context: UnifiedContext) -> str:
        """Optional text appended to the initial user message seed."""


__all__ = ["LoopExtension", "PromptBlock"]
