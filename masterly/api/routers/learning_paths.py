"""Learning paths: list, create, open, rename and delete.

The outline itself is designed with the tutor in the path's conversations.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from masterly.learning import policy
from masterly.learning.edits import rename
from masterly.learning.models import PathState
from masterly.learning.naming import provisional_name, suggest_path_name
from masterly.services.learning_paths import PathNotFound, PathRecord, get_path_store

router = APIRouter()


class CreatePath(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal: str = Field(min_length=1, max_length=2_000)
    emoji: str = Field(default="🧭", max_length=16)


class RenamePath(BaseModel):
    """An empty name gives the path back its derived name."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="", max_length=200)


def path_payload(record: PathRecord) -> dict[str, Any]:
    state = record.state
    fallback = provisional_name(record.goal)
    profile = state.learner_profile
    return {
        "id": record.id,
        "name": policy.path_display_name(state, fallback),
        "goal": record.goal,
        "emoji": state.emoji,
        "status": record.status,
        "revision": record.revision,
        "sources": [source.model_dump(mode="json") for source in state.sources],
        "map": policy.map_summary(state, fallback),
        "next": policy.next_objective(state).to_dict(),
        # Null until intake has happened.
        "learner_profile": (
            profile.model_dump(mode="json") if profile and not profile.is_empty() else None
        ),
        "session_count": record.session_count,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


@router.get("")
async def list_paths():
    return {"paths": [path_payload(record) for record in await get_path_store().list_paths()]}


@router.post("", status_code=201)
async def create_path(body: CreatePath):
    """A path with a goal and no outline yet; the task model names it."""
    goal = body.goal.strip()
    if not goal:
        raise HTTPException(status_code=422, detail="The goal is empty")
    name = await suggest_path_name(goal) or provisional_name(goal)
    state = PathState(name=name, emoji=body.emoji.strip() or "🧭")
    record = await get_path_store().create(goal, state)
    return path_payload(record)


@router.get("/{path_id}")
async def get_path(path_id: str):
    record = await get_path_store().get(path_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Learning path not found")
    return path_payload(record)


@router.patch("/{path_id}")
async def rename_path(path_id: str, body: RenamePath):
    try:
        record, _ = await get_path_store().mutate(path_id, lambda state: rename(state, body.name))
    except PathNotFound as exc:
        raise HTTPException(status_code=404, detail="Learning path not found") from exc
    return path_payload(record)


@router.delete("/{path_id}")
async def delete_path(path_id: str):
    """Its conversations stay, as ordinary conversations."""
    if not await get_path_store().delete(path_id):
        raise HTTPException(status_code=404, detail="Learning path not found")
    return {"deleted": True}
