"""Tool that reads a part of something the user attached."""

from __future__ import annotations

from typing import Any

from masterly.core.tool_protocol import (
    BaseTool,
    ToolDefinition,
    ToolParameter,
    ToolPromptHints,
    ToolResult,
)
from masterly.tools.prompting import load_prompt_hints

READ_ATTACHMENT = "read_attachment"


class ReadAttachmentTool(BaseTool):
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=READ_ATTACHMENT,
            description=(
                "Read part of an attached document or past conversation: from a page, from a "
                "character offset, or around a phrase; or the outline of a long one."
            ),
            parameters=[
                ToolParameter(
                    name="source", type="string", description="Its id in the list, e.g. at-1."
                ),
                ToolParameter(
                    name="page",
                    type="integer",
                    description="Page or slide to start at.",
                    required=False,
                ),
                ToolParameter(
                    name="offset",
                    type="integer",
                    description="Character to start at.",
                    required=False,
                ),
                ToolParameter(
                    name="outline",
                    type="boolean",
                    description="Show the outline of the whole of a long attachment instead.",
                    required=False,
                ),
                ToolParameter(
                    name="find",
                    type="string",
                    description="Phrase to look for; returns the places it appears.",
                    required=False,
                ),
            ],
        )

    def get_prompt_hints(self, language: str = "en") -> ToolPromptHints:
        return load_prompt_hints(self.name, language)

    async def execute(self, **kwargs: Any) -> ToolResult:
        shelf = kwargs.get("_attachments")
        if shelf is None:
            return ToolResult(content="Nothing is attached.", success=False)
        record, text = await shelf.read(
            str(kwargs.get("source") or "").strip(),
            offset=_number(kwargs.get("offset")),
            page=_number(kwargs.get("page")),
            find=str(kwargs.get("find") or ""),
            outline=str(kwargs.get("outline")).lower() == "true",
        )
        if record is None:
            return ToolResult(content=text, success=False)
        return ToolResult(content=text, metadata={"attachment": record.name})


def _number(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


__all__ = ["READ_ATTACHMENT", "ReadAttachmentTool"]
