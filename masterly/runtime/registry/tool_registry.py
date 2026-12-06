"""The tools a turn can call, and their prompt text and schemas."""

from __future__ import annotations

from typing import Any

from masterly.core.tool_protocol import BaseTool, ToolDefinition, ToolPromptHints
from masterly.tools.prompting import compose_prompt_text


class ToolRegistry:
    """Tools by name, in the order they were registered."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def resolve_request(
        self, name: str, kwargs: dict[str, Any] | None = None
    ) -> tuple[str, dict[str, Any]]:
        return name, dict(kwargs or {})

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def list_tools(self) -> list[str]:
        return list(self._tools)

    def get_enabled(self, names: list[str]) -> list[BaseTool]:
        """The named tools that exist, without repeats."""
        return [self._tools[name] for name in dict.fromkeys(names) if name in self._tools]

    def get_definitions(self, names: list[str] | None = None) -> list[ToolDefinition]:
        chosen = self.list_tools() if names is None else names
        return [tool.get_definition() for tool in self.get_enabled(chosen)]

    def get_prompt_hints(
        self, names: list[str], language: str = "en"
    ) -> list[tuple[str, ToolPromptHints]]:
        return [
            (tool.name, tool.get_prompt_hints(language=language))
            for tool in self.get_enabled(names)
        ]

    def build_prompt_text(
        self, names: list[str], format: str = "list", language: str = "en", **opts: Any
    ) -> str:
        return compose_prompt_text(
            self.get_prompt_hints(names, language=language),
            format=format,
            language=language,
            **opts,
        )

    def build_openai_schemas(self, names: list[str] | None = None) -> list[dict[str, Any]]:
        return [definition.to_openai_schema() for definition in self.get_definitions(names)]

    async def execute(self, name: str, /, **kwargs: Any):
        """Run a tool. ``name`` is positional-only: a tool may take a ``name`` argument."""
        tool = self._tools.get(name)
        if tool is None:
            raise KeyError(f"Unknown tool: {name}")
        return await tool.execute(**kwargs)


_default_registry: ToolRegistry | None = None


def get_tool_registry() -> ToolRegistry:
    global _default_registry
    if _default_registry is None:
        from masterly.tools.ask_user import AskUserTool
        from masterly.tools.knowledge import KnowledgeFilesTool, KnowledgeSearchTool
        from masterly.tools.notes import NoteEditTool
        from masterly.tools.read_attachment import ReadAttachmentTool
        from masterly.tools.web_search import WebFetchTool, WebSearchTool

        _default_registry = ToolRegistry()
        for tool in (
            WebSearchTool(),
            WebFetchTool(),
            KnowledgeSearchTool(),
            KnowledgeFilesTool(),
            ReadAttachmentTool(),
            NoteEditTool(),
            AskUserTool(),
        ):
            _default_registry.register(tool)
        from masterly.capabilities.learning_path.tools import TUTOR_TOOL_TYPES

        for tool_type in TUTOR_TOOL_TYPES:
            _default_registry.register(tool_type())
    return _default_registry
