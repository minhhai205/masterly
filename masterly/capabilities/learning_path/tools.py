"""The tutor's tools: the seam between the answer loop and the learning path.

The model decides what to ask and how to design; these tools read the path and
change it through the rules in :mod:`masterly.learning`. The path id, the
conversation's mode and the turn are added by the server (``_path_id``,
``_learning_mode``, ``_session_id``, ``_turn_id``); the model never supplies them.
"""

from __future__ import annotations

import json
import re
from typing import Any

from masterly.capabilities.learning_path.mode import (
    normalize_mode,
    tool_is_allowed,
    wrong_mode_message,
)
from masterly.core.tool_protocol import BaseTool, ToolDefinition, ToolParameter, ToolResult
from masterly.learning.edits import LEARNER_PROFILE_FIELDS, build_outline, record_learner_profile
from masterly.learning.models import (
    KnowledgePoint,
    KnowledgeType,
    LearningModule,
    PathState,
    TopicSourceKind,
)
from masterly.learning.naming import provisional_name
from masterly.learning.policy import is_mastered, map_summary, next_objective, path_display_name
from masterly.learning.relations import ObjectiveRelationError, RelationRefs, normalize_refs

TUTOR_TOOL_NAMES: tuple[str, ...] = (
    "mastery_status",
    "mastery_profile",
    "mastery_build",
    "mastery_revise",
)

_ALLOWED_KP_TYPES = {t.value for t in KnowledgeType}
_BUILD_SHAPE_ERROR = (
    "mastery_build could not read any objective. Send modules as "
    '\'modules\': [{"name": "<module>", "knowledge_points": '
    '[{"name": "<objective>", "type": "memory|procedure|concept|design"}]}] '
    "— every knowledge point needs a name of at least two characters."
)
#: A module the tutor keeps adding to stops being a module.
_MAX_POINTS_PER_MODULE = 7
_MAX_MODULE_OBJECTIVE = 300
_KP_NAME_KEYS = ("name", "title", "label", "objective", "topic", "description", "id")
_MODULE_NAME_KEYS = ("name", "title", "label", "module", "id")
_KP_LIST_KEYS = ("knowledge_points", "objectives", "points", "items")
#: Where a module's one-sentence purpose may arrive: ``objective`` is asked for,
#: the rest are what models substitute.
_MODULE_OBJECTIVE_KEYS = ("objective", "goal", "purpose", "summary", "description")


class _Refused(Exception):
    """Ends a change without saving; ``message`` goes back to the model."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _path_id(kwargs: dict[str, Any]) -> str:
    return str(kwargs.get("_path_id") or "").strip()


def _mode(kwargs: dict[str, Any]) -> str:
    return normalize_mode(kwargs.get("_learning_mode"))


def _json_result(payload: dict[str, Any], *, meta_key: str, success: bool = True) -> ToolResult:
    return ToolResult(
        content=json.dumps(payload, ensure_ascii=False),
        success=success,
        metadata={meta_key: payload},
    )


def _no_path_result() -> ToolResult:
    return ToolResult(
        content="No learning path is active on this turn; these tools are unavailable.",
        success=False,
    )


def _wrong_mode_result(tool_name: str, kwargs: dict[str, Any]) -> ToolResult | None:
    mode = kwargs.get("_learning_mode")
    if tool_is_allowed(tool_name, mode):
        return None
    return ToolResult(content=wrong_mode_message(tool_name, mode), success=False)


def _store():
    from masterly.services.learning_paths import get_path_store

    return get_path_store()


def _sources(state: PathState, shelf: Any) -> list[dict[str, Any]]:
    """The path's materials; ``read_as`` is the id ``read_attachment`` takes.

    One no longer kept is reported unavailable, so it is never described as read.
    """
    rows = []
    for source in state.sources:
        if source.kind == TopicSourceKind.GOAL:
            continue
        read_as = shelf.name_of(source.source_id) if shelf and source.source_id else ""
        rows.append(
            {
                "id": source.id,
                "kind": source.kind.value,
                "label": source.label,
                "available": source.available and bool(read_as),
                "read_as": read_as,
            }
        )
    return rows


def _profile_status(state: PathState) -> dict[str, Any]:
    """The profile and whether intake still has to happen; returned on every status read."""
    profile = state.learner_profile
    if profile is None or profile.is_empty():
        return {
            "learner_profile": None,
            "intake_needed": True,
            "intake_instruction": (
                "This learner has not been asked about themselves yet. Before "
                "designing the outline, ask what they can already do, what "
                "'done' looks like for them, how much time they have, and how "
                "they want it taught — then record the answers with "
                "mastery_profile. Ask only what you cannot read off the "
                "materials yourself."
            ),
        }
    return {
        "learner_profile": {field: getattr(profile, field) for field in LEARNER_PROFILE_FIELDS},
        "intake_needed": False,
    }


def _unbuilt_message(name: str, goal: str) -> str:
    """What to say about a path the learner just created: its outline is this talk's job."""
    return (
        f"This conversation is on the learning path {name!r}, which the learner "
        "created and which has no outline yet. Designing that outline is what this "
        "conversation is for — it is a first draft, not an edit of something they "
        f"already agreed to. In their own words they want: {goal!r}. The materials "
        "they chose for it, if any, are listed with the attachments; all of them are "
        "in play. Do NOT ask which course they mean — they are already in this one. "
        "Read the materials, ask what you cannot read off them, then call mastery_build."
    )


class MasteryStatusTool(BaseTool):
    """Read the path. Call first on every turn."""

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_status",
            description=(
                "Read the learner's learning path: its goal and sources, the next "
                "objective to work on (decided by a hard mastery gate), the learner "
                "profile, and a map of every objective's status (new / learning / "
                "mastered). Call this FIRST on every turn — it tells you what to do; "
                "never guess the next objective."
            ),
            parameters=[],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()
        record = await _store().get(path_id)
        if record is None:
            return _no_path_result()
        state = record.state
        name = path_display_name(state, provisional_name(record.goal))
        identity = {
            "path_id": record.id,
            "path_name": name,
            "goal": record.goal,
            "sources": _sources(state, kwargs.get("_attachments")),
            "mode": _mode(kwargs),
        }
        if not any(module.knowledge_points for module in state.modules):
            return _json_result(
                {
                    "status": "empty",
                    "path_revision": record.revision,
                    **identity,
                    "message": _unbuilt_message(name, record.goal),
                    **_profile_status(state),
                },
                meta_key="mastery_status",
            )
        return _json_result(
            {
                "status": "active",
                "path_revision": record.revision,
                **identity,
                "next": next_objective(state).to_dict(),
                "map": map_summary(state, name),
                **_profile_status(state),
            },
            meta_key="mastery_status",
        )


class MasteryProfileTool(BaseTool):
    """Record what the learner said about themselves; merges, never replaces."""

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_profile",
            description=(
                "Record what the learner told you about themselves for this "
                "learning path: what they can already do, what finishing means "
                "to them, how much time they have, and how they want it "
                "taught. Call it during intake — before designing the outline "
                "— and again whenever they correct one of these. Pass only the "
                "fields they actually spoke to; omitted fields keep what they "
                "said before. Never invent an answer they did not give."
            ),
            parameters=[
                ToolParameter(
                    name="prior_knowledge",
                    type="string",
                    description=(
                        "What they can already do in this subject, in their own "
                        "words. Where the outline starts."
                    ),
                    required=False,
                ),
                ToolParameter(
                    name="target_level",
                    type="string",
                    description=(
                        "What 'done' means to them — the ability they want, not "
                        "the topics they want covered."
                    ),
                    required=False,
                ),
                ToolParameter(
                    name="time_budget",
                    type="string",
                    description=(
                        "How much time they have, as they said it ('hai tuần, mỗi tối "
                        "một tiếng'). Sizes the outline."
                    ),
                    required=False,
                ),
                ToolParameter(
                    name="preferences",
                    type="string",
                    description=(
                        "How they want it taught: language, worked examples over "
                        "prose, intuition before formalism."
                    ),
                    required=False,
                ),
                ToolParameter(
                    name="teaching_strategy",
                    type="string",
                    description=(
                        "Use 'teach_first' only when the learner explicitly asks to be taught "
                        "before being quizzed; use 'probe_first' to restore the diagnostic default."
                    ),
                    required=False,
                ),
                ToolParameter(
                    name="notes",
                    type="string",
                    description="Anything else worth carrying that the fields above do not hold.",
                    required=False,
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()
        fields = {
            key: kwargs[key]
            for key in LEARNER_PROFILE_FIELDS
            if key in kwargs and kwargs[key] is not None
        }
        if not fields:
            return ToolResult(
                content=(
                    "mastery_profile needs at least one of prior_knowledge, "
                    "target_level, time_budget, preferences, teaching_strategy or notes — pass "
                    "what the learner actually told you."
                ),
                success=False,
            )
        if "teaching_strategy" in fields and fields["teaching_strategy"] not in {
            "probe_first",
            "teach_first",
        }:
            return ToolResult(
                content="teaching_strategy must be probe_first or teach_first.", success=False
            )
        from masterly.services.learning_paths import PathNotFound

        try:
            record, changed = await _store().mutate(
                path_id, lambda state: record_learner_profile(state, fields)
            )
        except PathNotFound:
            return _no_path_result()
        return _json_result(
            {
                "status": "recorded",
                "path_revision": record.revision,
                # What changed, not what was passed: an answer sent again is not news.
                "updated_fields": changed,
                **_profile_status(record.state),
            },
            meta_key="mastery_profile",
        )


class MasteryBuildTool(BaseTool):
    """Create or extend the outline from what the tutor designed."""

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_build",
            description=(
                "Create or extend the learner's learning path. Design modules and "
                "their knowledge points from the learner's goal and materials (read "
                "attached materials first) and pass them here, with a short path_name "
                "the learner will recognise. Each module needs an 'objective': one "
                "sentence saying what the learner can do once it is cleared — it is "
                "shown beside the module and is the contract mastery_revise reshapes "
                "its knowledge points against. Each knowledge point needs a 'type': "
                "memory (facts), procedure (step-by-step skills), concept (ideas to "
                "understand), or design (open-ended judgement). Use mode='replace' to "
                "start a new outline — semantically new objectives get fresh IDs and "
                "do not inherit previous mastery — or 'append' to add to an existing path."
            ),
            parameters=[
                ToolParameter(
                    name="modules",
                    type="array",
                    description=(
                        "Ordered modules: each {name, objective, knowledge_points: "
                        "[{name, type}]}. objective is one sentence naming the "
                        "ability this module delivers. type is one of "
                        "memory/procedure/concept/design."
                    ),
                    items={
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "objective": {
                                "type": "string",
                                "description": (
                                    "What the learner can do once this module is "
                                    "cleared, as one sentence."
                                ),
                            },
                            "knowledge_points": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "type": {
                                            "type": "string",
                                            "enum": sorted(_ALLOWED_KP_TYPES),
                                        },
                                        "client_ref": {
                                            "type": "string",
                                            "description": (
                                                "Request-local alias for this new knowledge "
                                                "point. Use it in prerequisite_refs."
                                            ),
                                        },
                                        "prerequisite_refs": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                            "description": (
                                                "Required objectives. In append mode use an "
                                                "existing map id or a client_ref from this call."
                                            ),
                                        },
                                        "topic_source_refs": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                            "description": (
                                                "Source ids reported by mastery_status."
                                            ),
                                        },
                                    },
                                    "required": ["name"],
                                },
                            },
                        },
                        "required": ["name", "objective", "knowledge_points"],
                    },
                ),
                ToolParameter(
                    name="path_name",
                    type="string",
                    description=(
                        "What to call this path — a short course title the learner "
                        "will recognise in their list, such as 'Quadratic equations'. "
                        "Used only when the path has no name yet; rebuilding a named "
                        "path keeps its name, and renaming one is the learner's own call."
                    ),
                    required=False,
                ),
                ToolParameter(
                    name="mode",
                    type="string",
                    description="'replace' (default) starts a new outline with "
                    "fresh IDs for new objectives; 'append' adds modules.",
                    required=False,
                    default="replace",
                    enum=["replace", "append"],
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _wrong_mode_result("mastery_build", kwargs)
        if refusal is not None:
            return refusal
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()
        mode = str(kwargs.get("mode") or "replace").strip().lower()
        if mode not in {"replace", "append"}:
            mode = "replace"
        path_name = str(kwargs.get("path_name") or "").strip()[:200]

        def build(state: PathState):
            offset = len(state.modules) if mode == "append" else 0
            modules, refs, error = _parse_modules_with_refs(
                kwargs.get("modules"), path_id, offset, fallback_module_name=path_name
            )
            if error:
                raise _Refused(error)
            build_outline(
                state,
                path_id,
                modules,
                append=mode == "append",
                name=path_name,
                identity_mode="explicit" if mode == "append" else "semantic",
                relation_refs=refs,
            )
            return modules

        from masterly.services.learning_paths import PathNotFound

        try:
            record, modules = await _store().mutate(path_id, build)
        except _Refused as refused:
            return ToolResult(content=refused.message, success=False)
        except ObjectiveRelationError as exc:
            return ToolResult(content=str(exc), success=False)
        except PathNotFound:
            return _no_path_result()
        name = path_display_name(record.state, provisional_name(record.goal))
        return _json_result(
            {
                "status": "built",
                "path_revision": record.revision,
                "mode": mode,
                # The name in effect: an already-named path keeps the one the learner sees.
                "path_name": name,
                "modules_added": len(modules),
                "knowledge_points_added": sum(len(m.knowledge_points) for m in modules),
                "map": map_summary(record.state, name),
            },
            meta_key="mastery_build",
        )


class MasteryReviseTool(BaseTool):
    """Reshape one module's knowledge points without moving its objective.

    A rewritten point gets a fresh id, so the progress that cleared the old
    wording is not claimed for the new one; a mastered point is refused outright.
    """

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_revise",
            description=(
                "Reshape the knowledge points inside ONE module of the current "
                "learning path, keeping the module's objective unchanged. Use it "
                "when the learner objects to specific knowledge points — too "
                "easy, too advanced, badly worded, not what they meant, or "
                "something missing. Every revision must still serve the "
                "module's stated objective (read it from mastery_status); when "
                "the learner wants something the objective does not cover, say "
                "so and offer mastery_build instead of quietly widening the "
                "module. Rewriting a knowledge point resets its progress; a "
                "knowledge point the learner has already mastered cannot be "
                "rewritten or removed."
            ),
            parameters=[
                ToolParameter(
                    name="module_id",
                    type="string",
                    description="Which module to revise. Copy it verbatim from mastery_status's map.",
                ),
                ToolParameter(
                    name="rewrite",
                    type="array",
                    description=(
                        "Knowledge points to restate: each {knowledge_point_id, "
                        "name, type}. type is optional and keeps its current "
                        "value when omitted."
                    ),
                    required=False,
                    items={
                        "type": "object",
                        "properties": {
                            "knowledge_point_id": {"type": "string"},
                            "name": {"type": "string"},
                            "type": {"type": "string", "enum": sorted(_ALLOWED_KP_TYPES)},
                            "prerequisite_ids": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": (
                                    "Omit to inherit; [] explicitly clears required objectives."
                                ),
                            },
                            "topic_source_ids": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Omit to inherit; [] explicitly clears sources.",
                            },
                        },
                        "required": ["knowledge_point_id", "name"],
                    },
                ),
                ToolParameter(
                    name="add",
                    type="array",
                    description="Knowledge points to append to this module: each {name, type}.",
                    required=False,
                    items={
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "type": {"type": "string", "enum": sorted(_ALLOWED_KP_TYPES)},
                            "prerequisite_ids": {"type": "array", "items": {"type": "string"}},
                            "topic_source_ids": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["name"],
                    },
                ),
                ToolParameter(
                    name="remove",
                    type="array",
                    description="Knowledge point ids to drop from this module.",
                    required=False,
                    items={"type": "string"},
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _wrong_mode_result("mastery_revise", kwargs)
        if refusal is not None:
            return refusal
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()
        module_id = str(kwargs.get("module_id") or "").strip()

        def revise(state: PathState):
            if not state.modules:
                raise _Refused(
                    "This path has no outline yet, so mastery_revise has nothing to act "
                    "on. Design one with mastery_build."
                )
            target = next((m for m in state.modules if m.id == module_id), None)
            if target is None:
                known = ", ".join(f"{m.id!r} ({m.name})" for m in state.modules)
                raise _Refused(f"No module {module_id!r} in this path. Revise one of: {known}.")
            removals = {
                str(raw or "").strip() for raw in (kwargs.get("remove") or []) if str(raw or "").strip()
            }
            blocked_by = [
                f"{point.name!r} ({point.id})"
                for module in state.modules
                for point in module.knowledge_points
                if point.id not in removals and any(ref in removals for ref in point.prerequisite_ids)
            ]
            if blocked_by:
                raise _Refused(
                    "Those knowledge points are still required by: "
                    + ", ".join(blocked_by)
                    + ". Remove or change those prerequisites first."
                )
            revised, reset_names, rewrite_ids = _revise_points(state, target, kwargs)
            applied = [
                module.model_copy(deep=True, update={"knowledge_points": revised})
                if module.id == target.id
                else module.model_copy(deep=True)
                for module in sorted(state.modules, key=lambda m: m.order)
            ]
            for module in applied:
                for point in module.knowledge_points:
                    point.prerequisite_ids = [rewrite_ids.get(ref, ref) for ref in point.prerequisite_ids]
            build_outline(state, path_id, applied, identity_mode="explicit")
            module = next(m for m in state.modules if m.id == target.id)
            return target, module, reset_names

        from masterly.services.learning_paths import PathNotFound

        try:
            record, (target, module, reset_names) = await _store().mutate(path_id, revise)
        except _Refused as refused:
            return ToolResult(content=refused.message, success=False)
        except ObjectiveRelationError as exc:
            return ToolResult(content=str(exc), success=False)
        except PathNotFound:
            return _no_path_result()
        return _json_result(
            {
                "status": "revised",
                "path_revision": record.revision,
                "module_id": target.id,
                "module_name": target.name,
                # Echoed so the tutor reports against the promise it had to keep.
                "module_objective": target.objective,
                "knowledge_points": [
                    {
                        "id": kp.id,
                        "name": kp.name,
                        "type": kp.type.value,
                        "prerequisite_ids": kp.prerequisite_ids,
                        "topic_source_ids": kp.topic_source_ids,
                    }
                    for kp in module.knowledge_points
                ],
                "progress_reset": reset_names,
                "map": map_summary(
                    record.state, path_display_name(record.state, provisional_name(record.goal))
                ),
            },
            meta_key="mastery_revise",
        )


# --- reading what the model designed ---------------------------------------


def _humanized(value: str) -> str:
    """``concept_framework`` means the words, not the key; anything else stays as is."""
    if " " in value or not value.isascii():
        return value
    if "_" not in value and "-" not in value:
        return value
    return re.sub(r"[_-]+", " ", value).strip().title()


def _display_name(raw: Any, keys: tuple[str, ...]) -> str:
    if isinstance(raw, str):
        return _humanized(raw.strip())[:200]
    if not isinstance(raw, dict):
        return ""
    for key in keys:
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            return _humanized(value.strip())[:200]
    return ""


def _module_objective(raw: Any) -> str:
    if not isinstance(raw, dict):
        return ""
    for key in _MODULE_OBJECTIVE_KEYS:
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()[:_MAX_MODULE_OBJECTIVE]
    return ""


def _raw_knowledge_points(raw: dict[str, Any]) -> list[Any] | None:
    for key in _KP_LIST_KEYS:
        value = raw.get(key)
        if isinstance(value, list):
            return value
    return None


def _normalized_module_tree(raw_modules: Any, fallback_module_name: str) -> list[tuple[str, str, list[Any]]]:
    """Whatever the model sent, as ``[(name, objective, knowledge points)]``.

    Smaller models answer with ``objectives`` for ``modules``, ``title`` for
    ``name``, bare strings for points, or a flat list with no module layer. Read
    the meaning instead of rejecting the shape.
    """
    if isinstance(raw_modules, dict):
        for key in ("modules", *_KP_LIST_KEYS):
            value = raw_modules.get(key)
            if isinstance(value, list):
                raw_modules = value
                break
    if not isinstance(raw_modules, list):
        return []
    entries: list[tuple[str, str, list[Any]]] = []
    flat: list[Any] = []
    for raw in raw_modules:
        nested = _raw_knowledge_points(raw) if isinstance(raw, dict) else None
        if nested:
            entries.append((_display_name(raw, _MODULE_NAME_KEYS), _module_objective(raw), nested))
        elif nested is None:
            # No point list: this entry is itself a point of a flattened tree.
            flat.append(raw)
    if flat:
        entries.append((fallback_module_name, "", flat))
    return entries


def _parse_modules_with_refs(
    raw_modules: Any, path_id: str, offset: int, fallback_module_name: str = ""
) -> tuple[list[LearningModule], dict[str, RelationRefs], str | None]:
    """The designed tree as modules; ids are made here, never by the model."""
    entries = _normalized_module_tree(raw_modules, fallback_module_name or "Objectives")
    if not entries:
        return [], {}, _BUILD_SHAPE_ERROR
    modules: list[LearningModule] = []
    relation_refs: dict[str, RelationRefs] = {}
    for raw_name, raw_objective, raw_kps in entries:
        index = offset + len(modules)
        module_id = f"{path_id}_m{index}"
        points: list[KnowledgePoint] = []
        for raw_kp in raw_kps:
            kp_name = _display_name(raw_kp, _KP_NAME_KEYS)
            if len(kp_name) < 2:
                continue
            kp_type, prerequisite_refs, topic_source_refs, client_ref = "concept", [], [], ""
            if isinstance(raw_kp, dict):
                kp_type = str(raw_kp.get("type") or "concept").strip().lower()
                if kp_type not in _ALLOWED_KP_TYPES:
                    kp_type = "concept"
                prerequisite_refs = normalize_refs(raw_kp.get("prerequisite_refs"), label="prerequisite")
                topic_source_refs = normalize_refs(raw_kp.get("topic_source_refs"), label="topic source")
                client_ref = str(raw_kp.get("client_ref") or "").strip()
            points.append(
                KnowledgePoint(
                    id=f"{module_id}_kp{len(points)}",
                    name=kp_name,
                    type=KnowledgeType(kp_type),
                    module_id=module_id,
                )
            )
            relation_refs[points[-1].id] = RelationRefs(
                client_ref=client_ref,
                prerequisite_refs=prerequisite_refs,
                topic_source_refs=topic_source_refs,
            )
        if not points:
            continue
        modules.append(
            LearningModule(
                id=module_id,
                name=raw_name or fallback_module_name or f"Module {index + 1}",
                order=index,
                objective=raw_objective,
                knowledge_points=points,
            )
        )
    if not modules:
        return [], {}, _BUILD_SHAPE_ERROR
    return modules, relation_refs, None


def _revised_point_id(module_id: str, taken: set[str]) -> str:
    index = 0
    while True:
        candidate = f"{module_id}_kp{index}"
        if candidate not in taken:
            taken.add(candidate)
            return candidate
        index += 1


def _revise_points(
    state: PathState, module: LearningModule, kwargs: dict[str, Any]
) -> tuple[list[KnowledgePoint], list[str], dict[str, str]]:
    """One module's points after its rewrite / add / remove instructions.

    Returns the points, the names whose progress this resets, and the new id
    of each rewritten point. A refusal says what was wrong and what to do.
    """
    rewrites: dict[str, dict[str, Any]] = {}
    for raw in kwargs.get("rewrite") or []:
        if isinstance(raw, dict) and (kp_id := str(raw.get("knowledge_point_id") or "").strip()):
            rewrites[kp_id] = raw
    removals = {str(raw).strip() for raw in (kwargs.get("remove") or []) if str(raw or "").strip()}
    additions = [raw for raw in (kwargs.get("add") or []) if isinstance(raw, (dict, str))]
    if not rewrites and not removals and not additions:
        raise _Refused("mastery_revise needs at least one of rewrite, add or remove.")

    known = {kp.id for kp in module.knowledge_points}
    unknown = sorted((set(rewrites) | removals) - known)
    if unknown:
        listed = ", ".join(f"{kp.id!r} ({kp.name})" for kp in module.knowledge_points)
        raise _Refused(
            f"Module {module.id!r} has no knowledge point {unknown[0]!r}. Its knowledge "
            f"points are: {listed}."
        )
    protected = sorted(
        kp.name
        for kp in module.knowledge_points
        if kp.id in (set(rewrites) | removals) and is_mastered(state, kp)
    )
    if protected:
        raise _Refused(
            f"{protected[0]!r} is already mastered, so it cannot be rewritten or removed — "
            "that would erase proof the learner has earned. Leave it in place and add a "
            "new knowledge point if they want to go further."
        )

    taken = {kp.id for m in state.modules for kp in m.knowledge_points}
    points: list[KnowledgePoint] = []
    reset_names: list[str] = []
    rewrite_ids: dict[str, str] = {}

    def relation_values(raw: dict[str, Any], key: str, current: list[str]) -> list[str]:
        if key not in raw or raw[key] is None:
            return list(current)
        return normalize_refs(raw[key], label=key)

    for kp in module.knowledge_points:
        if kp.id in removals:
            continue
        raw = rewrites.get(kp.id)
        if raw is None:
            points.append(kp)
            continue
        name = _display_name(raw, _KP_NAME_KEYS)
        if len(name) < 2:
            raise _Refused(f"The rewrite for {kp.name!r} needs a 'name' of at least two characters.")
        # An unknown type keeps the current one: retyping would change its gate.
        kp_type = str(raw.get("type") or "").strip().lower()
        resolved = KnowledgeType(kp_type) if kp_type in _ALLOWED_KP_TYPES else kp.type
        points.append(
            KnowledgePoint(
                id=_revised_point_id(module.id, taken),
                name=name,
                type=resolved,
                module_id=module.id,
                prerequisite_ids=relation_values(raw, "prerequisite_ids", kp.prerequisite_ids),
                topic_source_ids=relation_values(raw, "topic_source_ids", kp.topic_source_ids),
            )
        )
        rewrite_ids[kp.id] = points[-1].id
        reset_names.append(kp.name)

    for raw in additions:
        name = _display_name(raw, _KP_NAME_KEYS)
        if len(name) < 2:
            continue
        kp_type = "concept"
        if isinstance(raw, dict):
            kp_type = str(raw.get("type") or "concept").strip().lower()
            if kp_type not in _ALLOWED_KP_TYPES:
                kp_type = "concept"
        points.append(
            KnowledgePoint(
                id=_revised_point_id(module.id, taken),
                name=name,
                type=KnowledgeType(kp_type),
                module_id=module.id,
                prerequisite_ids=(
                    normalize_refs(raw.get("prerequisite_ids"), label="prerequisite")
                    if isinstance(raw, dict)
                    else []
                ),
                topic_source_ids=(
                    normalize_refs(raw.get("topic_source_ids"), label="topic source")
                    if isinstance(raw, dict)
                    else []
                ),
            )
        )

    if not points:
        raise _Refused(
            f"That would leave module {module.name!r} with no knowledge points. A module "
            "needs at least one; remove the module with mastery_build if the learner wants "
            "it gone entirely."
        )
    if len(points) > _MAX_POINTS_PER_MODULE:
        raise _Refused(
            f"A module may hold at most {_MAX_POINTS_PER_MODULE} knowledge points; this "
            f"revision would give {module.name!r} {len(points)}. Drop some, or split the "
            "material across modules with mastery_build."
        )
    return points, reset_names, rewrite_ids


TUTOR_TOOL_TYPES: tuple[type[BaseTool], ...] = (
    MasteryStatusTool,
    MasteryProfileTool,
    MasteryBuildTool,
    MasteryReviseTool,
)

__all__ = [
    "TUTOR_TOOL_NAMES",
    "TUTOR_TOOL_TYPES",
    "MasteryBuildTool",
    "MasteryProfileTool",
    "MasteryReviseTool",
    "MasteryStatusTool",
]
