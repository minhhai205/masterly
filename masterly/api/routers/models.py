"""The models a learner can have a conversation answered by."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from masterly.services.config import get_model_catalog_service
from masterly.services.model_selection import list_llm_options

router = APIRouter()

# What anyone in the group may know of a model; addresses and keys are not.
_SHOWN = (
    "profile_id",
    "model_id",
    "model_name",
    "model",
    "provider",
    "provider_label",
    "context_window",
)


@router.get("")
async def list_models():
    """The group's language models; ``default`` marks the one used when none is chosen."""
    options = list_llm_options(get_model_catalog_service().load())["options"]
    models: list[dict[str, Any]] = [
        {
            **{key: option[key] for key in _SHOWN if key in option},
            "default": option["is_active_default"],
        }
        for option in options
    ]
    return {"models": models}
