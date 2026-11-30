"""Tool descriptions for the system prompt, from YAML under ``hints/``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from masterly.core.tool_protocol import ToolPromptHints

ToolHintEntry = tuple[str, ToolPromptHints]

_HINTS_DIR = Path(__file__).parent / "hints"


def load_prompt_hints(tool_name: str, language: str = "en") -> ToolPromptHints:
    """The tool's hints in ``language``, or the English ones when there are none."""
    for lang in dict.fromkeys((language.lower(), "en")):
        path = _HINTS_DIR / lang / f"{tool_name}.yaml"
        if path.is_file():
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            return ToolPromptHints(
                **{
                    key: str(data.get(key, "")).strip()
                    for key in ("short_description", "when_to_use", "input_format", "guideline", "note")
                }
            )
    return ToolPromptHints()


def compose_prompt_text(
    hints: list[ToolHintEntry], *, format: str = "list", language: str = "en", **opts: Any
) -> str:
    """One bullet per tool; ``list_with_usage`` adds when to use it and its input."""
    del language, opts
    blocks: list[str] = []
    for name, hint in hints:
        if not hint.short_description:
            continue
        if format == "list":
            blocks.append(f"- {name}: {hint.short_description}")
            continue
        if format != "list_with_usage":
            raise ValueError(f"Unsupported prompt format: {format}")
        entry = [f"- `{name}` — {hint.short_description}"]
        if hint.when_to_use:
            entry.append(f"    When to use: {hint.when_to_use}")
        if hint.input_format:
            entry.append(f"    Input: {hint.input_format}")
        blocks.append("\n".join(entry))
    return "\n".join(blocks)


__all__ = ["compose_prompt_text", "load_prompt_hints"]
