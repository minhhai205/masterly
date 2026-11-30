"""
Capability Protocol
===================

Base class for what runs a turn: the chat, later a learning path.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from typing import Protocol

from .context import UnifiedContext
from .stream import StreamEvent


class StreamBusProtocol(Protocol):
    """Minimal output port required by a turn capability."""

    async def emit(self, event: StreamEvent) -> None: ...

    def stage(self, name: str, *, source: str = "") -> AbstractAsyncContextManager[None]: ...


@dataclass
class CapabilityManifest:
    """Static metadata for a capability."""

    name: str
    description: str
    stages: list[str] = field(default_factory=list)


class TurnCapability(ABC):
    """
    Abstract base for all capabilities.

    Subclasses must provide ``manifest`` and implement ``run``.
    """

    manifest: CapabilityManifest

    @abstractmethod
    async def run(self, context: UnifiedContext, stream: StreamBusProtocol) -> None:
        """Execute the full capability pipeline, emitting events to *stream*."""
        ...

    @property
    def name(self) -> str:
        return self.manifest.name

    @property
    def stages(self) -> list[str]:
        return self.manifest.stages


__all__ = [
    "CapabilityManifest",
    "StreamBusProtocol",
    "TurnCapability",
]
