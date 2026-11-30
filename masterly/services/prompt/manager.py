"""Prompt packs: one YAML file per agent under ``agents/<module>/prompts/<language>``."""

from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

_AGENTS_DIR = Path(__file__).resolve().parents[2] / "agents"


@lru_cache(maxsize=64)
def _read_pack(module_name: str, agent_name: str, language: str) -> dict[str, Any]:
    for lang in dict.fromkeys((language, "en")):
        path = _AGENTS_DIR / module_name / "prompts" / lang / f"{agent_name}.yaml"
        if path.is_file():
            return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {}


class PromptManager:
    def load_prompts(
        self, module_name: str, agent_name: str, language: str = "en"
    ) -> dict[str, Any]:
        """The pack in ``language``, or the English one when there is none."""
        return deepcopy(_read_pack(module_name, agent_name, language))


_manager = PromptManager()


def get_prompt_manager() -> PromptManager:
    return _manager


__all__ = ["PromptManager", "get_prompt_manager"]
