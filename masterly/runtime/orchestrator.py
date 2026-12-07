"""Runs one turn: routes it to its capability and streams what that emits."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import contextlib
import logging
from typing import Any

from masterly.core.capability_protocol import TurnCapability
from masterly.core.context import UnifiedContext
from masterly.core.stream import StreamEvent, StreamEventType
from masterly.runtime.stream_bus import StreamBus

logger = logging.getLogger(__name__)

DEFAULT_CAPABILITY = "chat"


def get_capability(name: str) -> TurnCapability | None:
    """What runs a turn, by name. Imported on use: the loop pulls in provider SDKs."""
    if name == "chat":
        from masterly.agents.chat.capability import ChatCapability

        return ChatCapability()
    if name == "learning_path":
        from masterly.agents.learning_path.capability import LearningPathCapability

        return LearningPathCapability()
    return None


async def run_turn(context: UnifiedContext) -> AsyncIterator[StreamEvent]:
    """Yield the turn's events, ending with ``done``.

    A failure inside the capability becomes an ``error`` event marked
    ``turn_terminal`` and a ``done`` with status ``failed``; it never raises.
    """
    name = context.active_capability or DEFAULT_CAPABILITY
    capability = get_capability(name)
    bus = StreamBus()

    async def _run() -> None:
        from masterly.services.llm.metrics import TurnUsage, current_usage

        usage = TurnUsage(
            session_id=context.session_id, turn_id=context.runtime.turn_id, source=name
        )
        usage_token = current_usage.set(usage)
        status = "completed"
        failure: dict[str, Any] = {}
        try:
            if capability is None:
                raise ValueError(f"Unknown capability: {name}")
            await capability.run(context, bus)
        except Exception as exc:
            status = "failed"
            logger.error("Capability %s failed: %s", name, exc, exc_info=True)
            failure = {
                key: value
                for key, kind in (
                    ("error_code", str),
                    ("retryable", bool),
                    ("partial_response", bool),
                )
                if isinstance(value := getattr(exc, key, None), kind)
            }
            if not failure.get("error_code"):
                from masterly.services.llm.failure import model_failure

                if code := model_failure(exc):
                    failure["error_code"] = code
            await bus.error(
                str(exc),
                source=name,
                metadata={"turn_terminal": True, "status": status, **failure},
            )
        finally:
            await bus.emit(
                StreamEvent(
                    type=StreamEventType.DONE,
                    source=name,
                    metadata={
                        "status": status,
                        **failure,
                        **({"usage_summary": usage.summary()} if usage.calls else {}),
                    },
                )
            )
            current_usage.reset(usage_token)
            await bus.close()

    events = bus.subscribe()
    task = asyncio.create_task(_run())
    try:
        async for event in events:
            yield event
        await task
    finally:
        # The capability runs in its own task: a consumer that stops reading,
        # such as a cancelled turn, must stop it too, or it keeps calling the
        # model for a turn already reported as stopped.
        if not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


__all__ = ["DEFAULT_CAPABILITY", "get_capability", "run_turn"]
