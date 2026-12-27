"""A path in the database, agreed to and ready to be studied."""

from __future__ import annotations

from masterly.services.learning_paths.paths import PathStore
from tests.services.learning_paths.test_paths import a_draft


async def a_studied_path(owner, chosen=("ngăn xếp",)) -> str:
    store, path_id, _ = await a_draft(owner, chosen)
    path = await store.get(path_id)
    assert await PathStore(owner.id).approve(path_id, path.revision)
    return path_id
