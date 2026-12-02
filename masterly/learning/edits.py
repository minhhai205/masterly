"""Changes to a learning path: its outline, its learner profile, its name.

Each function changes a :class:`PathState` in place; the store wraps it in one
transaction. Identity is the rule that matters most: a knowledge point keeps its
id, and with it its progress, only while it is the same point. Position never
decides that, so reordering an outline cannot hand one point's progress to another.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Any
import uuid

from masterly.learning.models import (
    KnowledgePoint,
    KnowledgeType,
    LearnerProfile,
    LearningModule,
    PathState,
    TopicSource,
)
from masterly.learning.relations import (
    ObjectiveRelationError,
    RelationRefs,
    normalize_refs,
    resolve_relation_refs,
    validate_objective_relations,
)


class OutlineError(ValueError):
    """An outline edited by hand that cannot be saved as it is; says which entry."""

# A course title, short enough that a list row stays a row.
MAX_PATH_NAME_LEN = 200
# An outline edited by hand: past this it is a table of contents, not a route.
MAX_MODULES = 20
MAX_POINTS_PER_MODULE = 7
MAX_MODULE_OBJECTIVE_LEN = 300
MAX_ENTRY_NAME_LEN = 200
# One intake answer; the whole profile goes to the tutor on every turn.
MAX_PROFILE_FIELD_LEN = 600
LEARNER_PROFILE_FIELDS: tuple[str, ...] = (
    "prior_knowledge",
    "target_level",
    "time_budget",
    "preferences",
    "teaching_strategy",
    "notes",
)


def _fingerprint(kp: KnowledgePoint) -> tuple[str, str]:
    return (kp.name.strip().casefold(), kp.type.value)


def _unique_by_fingerprint(points: list[KnowledgePoint]) -> dict[tuple[str, str], KnowledgePoint]:
    counts: dict[tuple[str, str], int] = {}
    for kp in points:
        counts[_fingerprint(kp)] = counts.get(_fingerprint(kp), 0) + 1
    return {_fingerprint(kp): kp for kp in points if counts[_fingerprint(kp)] == 1}


def _reserved_ids(state: PathState) -> set[str]:
    """Every id the path has used, so a new point never inherits another's progress."""
    ids = {kp.id for module in state.modules for kp in module.knowledge_points}
    ids.update(state.mastery_levels)
    ids.update(state.qualitative_mastery)
    ids.update(state.repetition_states)
    ids.update(state.deferred_objectives)
    ids.discard("")
    return ids


def _new_point_id(module_id: str, reserved: set[str]) -> str:
    while True:
        candidate = f"{module_id}_kp_{uuid.uuid4().hex[:12]}"
        if candidate not in reserved:
            reserved.add(candidate)
            return candidate


@dataclass
class IdentityMap:
    """Which points kept their id, which got a new one, which left the outline."""

    mode: str
    preserved: list[str] = field(default_factory=list)
    minted: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "preserved": self.preserved,
            "minted": self.minted,
            "dropped": self.dropped,
        }


def assign_identities(
    state: PathState, modules: list[LearningModule], *, identity_mode: str
) -> IdentityMap:
    """Rewrite the ids in *modules* so no point inherits unrelated progress.

    ``semantic`` (a whole new outline) keeps an id only when the point's name and
    type are unique in both outlines. ``explicit`` (a revision that carries ids)
    keeps an id unless it now names a different point.
    """
    mode = "semantic" if identity_mode == "semantic" else "explicit"
    old_points = [kp for module in state.modules for kp in module.knowledge_points]
    old_by_id = {kp.id: kp for kp in old_points}
    reserved = _reserved_ids(state)
    result = IdentityMap(mode=mode)

    if mode == "semantic" and old_points:
        old_unique = _unique_by_fingerprint(old_points)
        new_unique = _unique_by_fingerprint(
            [kp for module in modules for kp in module.knowledge_points]
        )
        used: set[str] = set()
        for module in modules:
            for kp in module.knowledge_points:
                match = None
                fingerprint = _fingerprint(kp)
                if fingerprint in new_unique and fingerprint in old_unique:
                    candidate = old_unique[fingerprint]
                    if candidate.id not in used:
                        match = candidate
                if match is not None:
                    kp.id = match.id
                    used.add(match.id)
                    result.preserved.append(kp.id)
                elif kp.id not in reserved:
                    reserved.add(kp.id)
                    result.minted.append(kp.id)
                else:
                    kp.id = _new_point_id(module.id, reserved)
                    result.minted.append(kp.id)
                kp.module_id = module.id
    else:
        for module in modules:
            for kp in module.knowledge_points:
                old = old_by_id.get(kp.id)
                if old is not None and _fingerprint(old) == _fingerprint(kp):
                    result.preserved.append(kp.id)
                    reserved.add(kp.id)
                elif kp.id in reserved:
                    kp.id = _new_point_id(module.id, reserved)
                    result.minted.append(kp.id)
                else:
                    reserved.add(kp.id)
                    result.minted.append(kp.id)
                kp.module_id = module.id

    new_ids = {kp.id for module in modules for kp in module.knowledge_points}
    result.dropped = sorted(set(old_by_id) - new_ids)
    return result


def _resolve_relations(
    applied: list[LearningModule],
    submitted: list[LearningModule],
    relation_refs: dict[str, RelationRefs],
    source_aliases: dict[str, str],
    sources: list[TopicSource],
    *,
    existing_modules: list[LearningModule] | None = None,
) -> None:
    """Turn the references of a request into the final ids of its points."""
    aliases = {point.id: point.id for module in existing_modules or [] for point in module.knowledge_points}
    final_refs: dict[str, RelationRefs] = {}
    for submitted_module, final_module in zip(submitted, applied, strict=True):
        for submitted_point, final_point in zip(
            submitted_module.knowledge_points, final_module.knowledge_points, strict=True
        ):
            # An appended point may reuse a provisional id an existing point has;
            # its client_ref tells them apart.
            if submitted_point.id not in aliases:
                aliases[submitted_point.id] = final_point.id
            aliases[final_point.id] = final_point.id
            specs = relation_refs.get(submitted_point.id)
            if specs is not None:
                final_refs[final_point.id] = specs
    for final_id, specs in final_refs.items():
        alias = specs.client_ref.strip()
        if not alias:
            continue
        if alias in aliases and aliases[alias] != final_id:
            raise ObjectiveRelationError(f"Objective reference {alias!r} is ambiguous")
        aliases[alias] = final_id
    resolve_relation_refs(
        applied,
        final_refs,
        prerequisite_aliases=aliases,
        source_aliases=source_aliases,
        sources=sources,
    )


def replace_modules(state: PathState, modules: list[LearningModule]) -> None:
    """Install *modules* and drop what the state held for points no longer there.

    Their graded answers go too: the store deletes the rows of points that left
    the outline when it saves.
    """
    module_of = {kp.id: module.id for module in modules for kp in module.knowledge_points}
    state.mastery_levels = {k: v for k, v in state.mastery_levels.items() if k in module_of}
    state.qualitative_mastery = {
        k: v for k, v in state.qualitative_mastery.items() if k in module_of
    }
    state.repetition_states = {
        k: v for k, v in state.repetition_states.items() if k in module_of
    }
    state.deferred_objectives = {
        k: v for k, v in state.deferred_objectives.items() if k in module_of
    }
    state.review_queue = [t for t in state.review_queue if t.knowledge_point_id in module_of]
    active = state.active_question
    if active is not None:
        kp_id = active.question.knowledge_point_id
        if kp_id in module_of:
            active.question.module_id = module_of[kp_id]
        else:
            state.active_question = None
    state.modules = list(modules)


def build_outline(
    state: PathState,
    path_id: str,
    modules: list[LearningModule],
    *,
    append: bool = False,
    name: str = "",
    identity_mode: str = "semantic",
    relation_refs: dict[str, RelationRefs] | None = None,
    source_aliases: dict[str, str] | None = None,
) -> IdentityMap:
    """Replace the outline with *modules*, or add them after it.

    *name* names the path only while it has none: a rebuilt outline is still the
    same path, and its name is the learner's. Raises :class:`ObjectiveRelationError`
    and changes nothing when the result would be inconsistent.
    """
    applied = [module.model_copy(deep=True) for module in modules]
    if append:
        reserved = _reserved_ids(state)
        offset = len(state.modules)
        identity = IdentityMap(mode="append")
        for index, module in enumerate(applied, start=offset):
            module.id = f"{path_id}_m{index}"
            module.order = index
            for kp_index, kp in enumerate(module.knowledge_points):
                kp.module_id = module.id
                candidate = f"{module.id}_kp{kp_index}"
                kp.id = _new_point_id(module.id, reserved) if candidate in reserved else candidate
                reserved.add(kp.id)
                identity.minted.append(kp.id)
        _resolve_relations(
            applied,
            modules,
            relation_refs or {},
            source_aliases or {},
            state.sources,
            existing_modules=state.modules,
        )
        validate_objective_relations([*state.modules, *applied], state.sources)
        state.modules = [*state.modules, *applied]
    else:
        identity = assign_identities(state, applied, identity_mode=identity_mode)
        _resolve_relations(applied, modules, relation_refs or {}, source_aliases or {}, state.sources)
        validate_objective_relations(applied, state.sources)
        replace_modules(state, applied)
    if name.strip() and not state.name.strip():
        state.name = name.strip()[:MAX_PATH_NAME_LEN]
    return identity


def _new_module_id(path_id: str, reserved: set[str]) -> str:
    while True:
        candidate = f"{path_id}_m_{uuid.uuid4().hex[:12]}"
        if candidate not in reserved:
            reserved.add(candidate)
            return candidate


def materialize_modules(
    state: PathState, path_id: str, raw_modules: list[dict[str, Any]]
) -> tuple[list[LearningModule], dict[str, RelationRefs]]:
    """An outline the learner edited, checked strictly, with the ids it may keep.

    Nothing is dropped quietly: a blank name, an empty module or too many entries
    raise :class:`OutlineError` naming the entry. An id is kept only when it is
    one of this path's; anything else gets an id never used before. Returns the
    modules and, per point, the relations it carried (prerequisites, sources).
    """
    if not raw_modules:
        raise OutlineError("Keep at least one module")
    if len(raw_modules) > MAX_MODULES:
        raise OutlineError(f"An outline may have at most {MAX_MODULES} modules")
    module_ids = {module.id for module in state.modules}
    point_ids = {kp.id for module in state.modules for kp in module.knowledge_points}
    reserved_modules = set(module_ids)
    reserved_points = _reserved_ids(state)
    used: set[str] = set()
    modules: list[LearningModule] = []
    refs: dict[str, RelationRefs] = {}
    for index, raw in enumerate(raw_modules, start=1):
        name = str(raw.get("name") or "").strip()[:MAX_ENTRY_NAME_LEN]
        if not name:
            raise OutlineError(f"Module {index} needs a name")
        raw_points = raw.get("knowledge_points") or []
        if not raw_points:
            raise OutlineError(f"Module {index} needs at least one knowledge point")
        if len(raw_points) > MAX_POINTS_PER_MODULE:
            raise OutlineError(
                f"Module {index} may have at most {MAX_POINTS_PER_MODULE} knowledge points"
            )
        wanted = str(raw.get("id") or "").strip()
        if wanted in module_ids and wanted not in used:
            module_id = wanted
            used.add(wanted)
        else:
            module_id = _new_module_id(path_id, reserved_modules)
        points: list[KnowledgePoint] = []
        for point_index, raw_point in enumerate(raw_points, start=1):
            point_name = str(raw_point.get("name") or "").strip()[:MAX_ENTRY_NAME_LEN]
            if len(point_name) < 2:
                raise OutlineError(f"Module {index} knowledge point {point_index} needs a name")
            try:
                kp_type = KnowledgeType(str(raw_point.get("type") or "concept").strip().lower())
            except ValueError as exc:
                raise OutlineError(
                    f"Module {index} knowledge point {point_index} has an unknown type"
                ) from exc
            wanted_point = str(raw_point.get("id") or "").strip()
            if wanted_point in point_ids and wanted_point not in used:
                point_id = wanted_point
                used.add(wanted_point)
            else:
                point_id = _new_point_id(module_id, reserved_points)
            points.append(
                KnowledgePoint(id=point_id, name=point_name, type=kp_type, module_id=module_id)
            )
            refs[point_id] = RelationRefs(
                prerequisite_refs=normalize_refs(
                    raw_point.get("prerequisite_ids"), label="prerequisite"
                ),
                topic_source_refs=normalize_refs(
                    raw_point.get("topic_source_ids"), label="topic source"
                ),
            )
        modules.append(
            LearningModule(
                id=module_id,
                name=name,
                order=len(modules),
                objective=str(raw.get("objective") or "").strip()[:MAX_MODULE_OBJECTIVE_LEN],
                knowledge_points=points,
            )
        )
    return modules, refs


def edit_outline(state: PathState, path_id: str, raw_modules: list[dict[str, Any]]) -> IdentityMap:
    """Install an outline the learner edited by hand.

    A point keeps its id, and its progress, while its name and type stay the same;
    renamed or retyped, it is a different thing to learn and starts afresh. Order
    never decides that. Raises :class:`OutlineError` or ``ObjectiveRelationError``
    and changes nothing when the outline cannot be saved.
    """
    modules, refs = materialize_modules(state, path_id, raw_modules)
    return build_outline(state, path_id, modules, identity_mode="explicit", relation_refs=refs)


def record_learner_profile(state: PathState, fields: dict[str, str | None]) -> list[str]:
    """Merge intake answers into the profile; returns the fields that changed.

    Merge, never replace: "I have less time now" months later changes one answer
    and keeps the others.
    """
    cleaned = {
        key: str(value or "").strip()[:MAX_PROFILE_FIELD_LEN]
        for key, value in fields.items()
        if key in LEARNER_PROFILE_FIELDS and value is not None
    }
    if "teaching_strategy" in cleaned and cleaned["teaching_strategy"] not in {
        "probe_first",
        "teach_first",
    }:
        raise ValueError("teaching_strategy must be probe_first or teach_first")
    profile = state.learner_profile or LearnerProfile()
    changed = [key for key, value in cleaned.items() if getattr(profile, key) != value]
    if changed:
        state.learner_profile = profile.model_copy(update={**cleaned, "updated_at": time.time()})
    return changed


def rename(state: PathState, name: str) -> str:
    """Set the learner's name for the path; empty goes back to the derived name."""
    state.name = str(name or "").strip()[:MAX_PATH_NAME_LEN]
    return state.name


__all__ = [
    "LEARNER_PROFILE_FIELDS",
    "MAX_ENTRY_NAME_LEN",
    "MAX_MODULES",
    "MAX_MODULE_OBJECTIVE_LEN",
    "MAX_PATH_NAME_LEN",
    "MAX_POINTS_PER_MODULE",
    "IdentityMap",
    "OutlineError",
    "assign_identities",
    "build_outline",
    "edit_outline",
    "materialize_modules",
    "record_learner_profile",
    "rename",
    "replace_modules",
]
