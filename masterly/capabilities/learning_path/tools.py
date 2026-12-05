"""The tutor's tools: the seam between the answer loop and the learning path.

The model decides what to ask and how to design; these tools read the path and
change it through the rules in :mod:`masterly.learning`. The path id, the
conversation's mode and the turn are added by the server (``_path_id``,
``_learning_mode``, ``_session_id``, ``_turn_id``); the model never supplies them.
"""

from __future__ import annotations

import json
import logging
import random
import re
from typing import Any
import uuid

from masterly.capabilities.learning_path.choices import (
    labelled_options,
    read_option_objects,
    strip_echoed_options,
)
from masterly.capabilities.learning_path.mode import (
    MODES,
    REVIEW,
    admission_error,
    normalize_mode,
    tool_is_allowed,
    wrong_mode_message,
)
from masterly.core.tool_protocol import BaseTool, ToolDefinition, ToolParameter, ToolResult
from masterly.learning.assessing import (
    QuestionError,
    UnreadableAnswer,
    abandon_active_question,
    defer_objective,
    grade_question,
    mark_question_awaiting,
    record_qualitative,
    register_question,
    repair_question,
)
from masterly.learning.edits import LEARNER_PROFILE_FIELDS, build_outline, record_learner_profile
from masterly.learning.models import (
    KnowledgePoint,
    KnowledgeType,
    LearningModule,
    PathState,
    PendingQuestion,
    QuestionStatus,
    TopicSourceKind,
)
from masterly.learning.naming import provisional_name
from masterly.learning.pending import (
    canonical_labels,
    has_option_bodies,
    option_label_intent,
    parse_options,
    positional_label,
    public_pending_question,
    resolve_answer,
)
from masterly.learning.policy import (
    QUALITATIVE_TYPES,
    display_mastery,
    find_knowledge_point,
    gate_kind,
    gate_threshold,
    is_mastered,
    map_summary,
    next_objective,
    path_display_name,
)
from masterly.learning.question_card import (
    GRADE_META_KEY,
    QUESTION_CARD_KEY,
    attempt_number,
    build_grade_result,
    build_question_card,
)
from masterly.learning.relations import ObjectiveRelationError, RelationRefs, normalize_refs

logger = logging.getLogger(__name__)

TUTOR_TOOL_NAMES: tuple[str, ...] = (
    "mastery_status",
    "mastery_profile",
    "mastery_build",
    "mastery_revise",
    "mastery_quiz",
    "mastery_grade",
    "mastery_skip_question",
    "mastery_mode",
    "mastery_assess",
    "mastery_repair_question",
    "mastery_defer_objective",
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


def _review_scope_refusal(kwargs: dict[str, Any], state: PathState, kp: KnowledgePoint) -> None:
    """In review, refuse a knowledge point the learner has not mastered yet.

    Reviewing re-tests what the learner has already proven. Examining an
    untouched objective there would make it a study session wearing a review
    label, and the frontier would advance in a sitting opened to consolidate.
    """
    if _mode(kwargs) != REVIEW or is_mastered(state, kp):
        return
    raise _Refused(
        f"{kp.name!r} is not mastered yet, and this conversation is reviewing. "
        "Review re-tests what the learner has already proven; teaching something "
        "new is what 'study' is for. Either pick a mastered knowledge point, or "
        "call mastery_mode with mode='study' and say why you are switching."
    )


def _store():
    from masterly.services.learning_paths import get_path_store

    return get_path_store()


def _sources(state: PathState, shelf: Any, knowledge: Any = None) -> list[dict[str, Any]]:
    """The path's materials; ``read_as`` is the id ``read_attachment`` takes, and
    ``search_in`` the knowledge base ``knowledge_search`` looks in.

    One no longer kept is reported unavailable, so it is never described as read.
    """
    rows = []
    for source in state.sources:
        if source.kind == TopicSourceKind.GOAL:
            continue
        row: dict[str, Any] = {"id": source.id, "kind": source.kind.value, "label": source.label}
        if source.kind == TopicSourceKind.KNOWLEDGE_BASE:
            base = knowledge.find(source.source_id) if knowledge and source.source_id else None
            document = str(source.metadata.get("document_id") or "")
            kept = base is not None and (
                not document
                or any(item.id == document for item in knowledge.documents.get(base.id, []))
            )
            row["available"] = source.available and kept
            row["search_in"] = base.name if kept else ""
            if document:
                row["only_document"] = source.metadata.get("path") or source.label
        else:
            read_as = shelf.name_of(source.source_id) if shelf and source.source_id else ""
            row["available"] = source.available and bool(read_as)
            row["read_as"] = read_as
        rows.append(row)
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
            "sources": _sources(state, kwargs.get("_attachments"), kwargs.get("_knowledge")),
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
        payload = {
            "status": "active",
            "path_revision": record.revision,
            **identity,
            "next": next_objective(state).to_dict(),
            "map": map_summary(state, name),
            **_profile_status(state),
        }
        pending = _pending_interaction(state)
        if pending is not None:
            payload["pending_interaction"] = pending
        return _json_result(payload, meta_key="mastery_status")


def _pending_interaction(state: PathState) -> dict[str, Any] | None:
    """The open question, with the learner's answer once they gave one."""
    active = state.active_question
    if active is None:
        return None
    pending: dict[str, Any] = {
        "question_id": active.question.question_id,
        "status": active.status.value,
    }
    if active.status == QuestionStatus.ANSWERED:
        # The learner's own words, not the answer key: a restarted turn grades
        # this instead of asking twice.
        pending["learner_answer"] = active.user_answer
    else:
        # A learner often answers in an ordinary message instead of on the card.
        pending["instruction"] = (
            "A question is already open. If the learner has answered it anywhere in "
            "this conversation — on the card or in an ordinary message — call "
            "mastery_grade with their answer and this question_id. If they asked you "
            "something instead, answer that first and leave the question open. Call "
            "mastery_quiz to put it back in front of them once they are ready — the "
            "engine holds the original and re-poses it verbatim, so what you pass is "
            "ignored, and that call ends the turn."
        )
    return pending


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


# -- questions ---------------------------------------------------------------

_QUESTION_TYPES = ("choice", "short", "open")
_DIFFICULTIES = ("easy", "medium", "hard")
_EXPLANATION_LIMIT = 2000


def _session_id(kwargs: dict[str, Any]) -> str:
    return str(kwargs.get("_session_id") or "").strip()


def _turn_id(kwargs: dict[str, Any]) -> str:
    return str(kwargs.get("_turn_id") or "").strip()


def _normalize_difficulty(raw: Any) -> str:
    """One of easy / medium / hard, or dropped: a wrong label never costs a question."""
    value = str(raw or "").strip().lower()
    return value if value in _DIFFICULTIES else ""


def _duplicate_option_body(options: dict[str, str]) -> str:
    """The first option text that appears twice, ignoring case and spacing.

    Two identical options cannot be answered: the learner picks the one they
    believe is right and is graded wrong for picking its twin.
    """
    seen: set[str] = set()
    for body in options.values():
        key = "".join(str(body or "").split()).casefold()
        if not key:
            continue
        if key in seen:
            return body
        seen.add(key)
    return ""


def _read_choice_options(raw_options: Any) -> list[dict[str, str]]:
    """The options as sent, in order, as ``[{label, body}]``."""
    if raw_options is None:
        return []
    read = read_option_objects(raw_options)
    if read is not None:
        options, unreadable = read
        if unreadable:
            raise ValueError(
                "mastery_quiz.options entries must each be an option — "
                "{'label': 'A', 'body': 'first answer'} or the string "
                f"'A: first answer'; got {unreadable[0]!r}."
            )
        return labelled_options(options)
    if not isinstance(raw_options, (list, tuple)):
        raise ValueError("mastery_quiz.options must be an array of non-empty strings.")
    if any(not option.strip() for option in raw_options):
        raise ValueError("mastery_quiz.options must contain only non-empty strings.")
    texts = [option.strip() for option in raw_options]
    intended = option_label_intent(texts)
    if intended is not None and set(intended) != canonical_labels(len(intended)):
        raise ValueError(
            f"Choice option labels must run A, B, C… with one option each; got "
            f"{intended}. Retry mastery_quiz with one full body per label."
        )
    return [{"label": label, "body": body} for label, body in parse_options(texts).items()]


def _normalize_quiz_contract(
    raw_question_type: Any, raw_options: Any, expected_answer: str
) -> tuple[str, list[dict[str, str]], str]:
    """``(type, options, expected)`` as stored; raises ``ValueError`` saying what to fix.

    Options without a type mean ``choice``, neither means ``short``; options with
    ``short`` or ``open`` are refused rather than dropped. A choice answer is
    stored as its label, so the card and grading compare the same thing.
    """
    options = _read_choice_options(raw_options)
    supplied = str(raw_question_type or "").strip().lower()
    if supplied and supplied not in _QUESTION_TYPES:
        raise ValueError(
            f"mastery_quiz.question_type must be one of: {', '.join(_QUESTION_TYPES)}."
        )
    question_type = supplied or ("choice" if options else "short")
    if question_type != "choice":
        if options:
            raise ValueError(
                f"mastery_quiz.options cannot be used with question_type={question_type!r}; "
                "omit options or use question_type='choice'."
            )
        return question_type, [], expected_answer

    labels = [option["label"] for option in options]
    if len(set(labels)) != len(labels) or set(labels) != canonical_labels(len(labels)):
        raise ValueError(
            f"Choice option labels must run A, B, C… with one option each; got "
            f"{labels}. Retry mastery_quiz with one full body per label."
        )
    choice_options = {option["label"]: option["body"] for option in options}
    duplicate = _duplicate_option_body(choice_options)
    if duplicate:
        raise ValueError(
            f"Two or more choice options have the same answer ({duplicate!r}), so the "
            "learner would be shown identical choices. Retry mastery_quiz with one "
            "distinct body per option."
        )
    if not has_option_bodies(choice_options):
        raise ValueError(
            "Choice questions need full option bodies in mastery_quiz.options "
            "(for example {'label': 'A', 'body': 'first answer'}), not only "
            "the labels A/B/C/D — the card renders the label itself, so a bare "
            "label leaves the learner with nothing to read."
        )
    resolved = resolve_answer(expected_answer, choice_options)
    if not resolved:
        raise ValueError(
            "Choice expected_answer must be an option label such as A/B/C/D, "
            "or uniquely match one full option body. Retry mastery_quiz with "
            "the correct label."
        )
    return question_type, options, resolved


def _shuffle_choice_options(
    options: list[dict[str, str]], expected: str, rng: random.Random
) -> tuple[list[dict[str, str]], str]:
    """Reorder the options so the right one is not always where the model put it.

    Models put the right option first almost every time. Labels are given
    again by position and the expected answer follows its text to its new label.
    """
    if len(options) < 2:
        return options, expected
    expected_body = next(option["body"] for option in options if option["label"] == expected)
    shuffled = list(options)
    rng.shuffle(shuffled)
    remapped = [
        {"label": positional_label(index), "body": option["body"]}
        for index, option in enumerate(shuffled)
    ]
    new_expected = next(option["label"] for option in remapped if option["body"] == expected_body)
    return remapped, new_expected


class MasteryQuizTool(BaseTool):
    """Pose a question; the engine keeps its answer."""

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_quiz",
            description=(
                "Pose a question for a MEMORY or PROCEDURE objective. This one "
                "call registers the expected answer with the engine (so grading "
                "is deterministic and you never re-state the answer later) AND "
                "puts the question in front of the learner on its own answer "
                "card — do not call ask_user for it. THE TURN ENDS HERE: unlike "
                "ask_user, this does not wait for a reply inside your turn, so "
                "call it last and plan nothing after it. Their answer arrives as "
                "the next message and you grade it on the next turn with "
                "mastery_grade. For CONCEPT / DESIGN objectives use "
                "mastery_assess instead."
            ),
            parameters=[
                ToolParameter(
                    name="knowledge_point_id",
                    type="string",
                    description="Objective id from mastery_status (verbatim).",
                ),
                ToolParameter(
                    name="question",
                    type="string",
                    description=(
                        "The question stem shown to the learner — the ask only. "
                        "For a choice question do NOT list the options here: the "
                        "card renders 'options' as its own labelled, clickable "
                        "list, so a stem that repeats them shows every choice "
                        "twice. Naming one option to ask about it is fine. "
                        "Make the stem self-contained: include all required code, "
                        "data, scenario details and diagrams (Markdown or Mermaid). "
                        "Do not refer only to a figure or example in an earlier "
                        "message. The options are shuffled before the learner sees "
                        "them, so never refer to an option by its letter or position."
                    ),
                ),
                ToolParameter(
                    name="expected_answer",
                    type="string",
                    description="The correct answer, used only server-side for grading.",
                    sensitive=True,
                ),
                ToolParameter(
                    name="question_type",
                    type="string",
                    description=(
                        "'choice' (exact match), 'short' (exact / fuzzy for ≤30 "
                        "chars), or 'open' (keyword overlap). When omitted, options "
                        "infer 'choice'; otherwise the default is 'short'."
                    ),
                    required=False,
                    default="short",
                    enum=list(_QUESTION_TYPES),
                ),
                ToolParameter(
                    name="options",
                    type="array",
                    description=(
                        "The choices in label order, as "
                        "{'label': 'A', 'body': 'the full answer text'} objects; "
                        "passing options infers question_type='choice' when the "
                        "type is omitted. Labels run A, B, C…, one option each. "
                        "Every option needs its own 'body': the card renders the "
                        "label itself, so a label with no answer text leaves the "
                        "learner nothing to read, and two options with the same "
                        "body are unanswerable. Never pass options for "
                        "'short'/'open'."
                    ),
                    required=False,
                    items={
                        "type": "object",
                        "properties": {
                            "label": {
                                "type": "string",
                                "description": "A, B, C… in order, one per option.",
                            },
                            "body": {
                                "type": "string",
                                "description": "The answer text this choice offers.",
                            },
                        },
                        "required": ["label", "body"],
                    },
                ),
                ToolParameter(
                    name="explanation",
                    type="string",
                    description=(
                        "Why the expected answer is right, in one or two sentences, "
                        "reasoning about its content, never its letter. Held "
                        "server-side like expected_answer — never shown on the card "
                        "the learner is answering — then shown with the verdict and "
                        "kept with the attempt, so a wrong answer can be reviewed later."
                    ),
                    required=False,
                    sensitive=True,
                ),
                ToolParameter(
                    name="difficulty",
                    type="string",
                    description="How hard this question is for this learner right now.",
                    required=False,
                    enum=list(_DIFFICULTIES),
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _wrong_mode_result("mastery_quiz", kwargs)
        if refusal is not None:
            return refusal
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()
        kp_id = str(kwargs.get("knowledge_point_id") or "").strip()
        question = str(kwargs.get("question") or "").strip()
        expected = str(kwargs.get("expected_answer") or "").strip()
        if not kp_id or not question or not expected:
            return ToolResult(
                content="mastery_quiz needs knowledge_point_id, question, and expected_answer.",
                success=False,
            )
        try:
            q_type, options, expected = _normalize_quiz_contract(
                kwargs.get("question_type"), kwargs.get("options"), expected
            )
        except ValueError as exc:
            return ToolResult(content=str(exc), success=False)
        question, echoed = strip_echoed_options(
            question, {option["label"]: option["body"] for option in options}
        )
        if q_type == "choice":
            options, expected = _shuffle_choice_options(options, expected, random.Random())
        session_id, turn_id = _session_id(kwargs), _turn_id(kwargs)

        def pose(state: PathState, ledger):
            kp, module_id, _ = find_knowledge_point(state, kp_id)
            if kp is None:
                raise _Refused(f"Unknown objective {kp_id!r}; call mastery_status for valid ids.")
            _review_scope_refusal(kwargs, state, kp)
            pending = PendingQuestion(
                question_id=uuid.uuid4().hex,
                knowledge_point_id=kp_id,
                module_id=module_id,
                prompt=question,
                question_type=q_type,
                expected_answer=expected,
                options=options,
                explanation=str(kwargs.get("explanation") or "").strip()[:_EXPLANATION_LIMIT],
                difficulty=_normalize_difficulty(kwargs.get("difficulty")),
            )
            try:
                active, created = register_question(
                    state, pending, session_id=session_id, turn_id=turn_id
                )
            except QuestionError as exc:
                raise _Refused(str(exc)) from exc
            posed = active.question
            # The card is the learner's to answer from here on.
            mark_question_awaiting(
                state, question_id=posed.question_id, session_id=session_id, turn_id=turn_id
            )
            posed_kp, _, _ = find_knowledge_point(state, posed.knowledge_point_id)
            card = build_question_card(
                posed,
                objective_name=posed_kp.name if posed_kp else "",
                attempt=attempt_number(ledger, posed.knowledge_point_id),
            )
            return posed, created, kp, card

        from masterly.services.learning_paths import PathNotFound

        try:
            record, (posed, created, kp, card) = await _store().assess(path_id, pose)
        except _Refused as refused:
            return ToolResult(content=refused.message, success=False)
        except PathNotFound:
            return _no_path_result()
        logger.info(
            "Question %s %s on path %s (session %s, turn %s)",
            posed.question_id,
            "posed" if created else "re-posed",
            path_id,
            session_id,
            turn_id,
        )
        payload = {
            "status": "registered" if created else "already_pending",
            "path_revision": record.revision,
            "knowledge_point_id": posed.knowledge_point_id,
            "question_id": posed.question_id,
            "pending_question": public_pending_question(posed).to_dict(),
        }
        end_turn = kwargs.get("_end_turn_on_card")
        if callable(end_turn):
            # Only a question that was posed ends the turn.
            end_turn()
        if created:
            notice = (
                "The question is on the learner's answer card and this turn ends "
                "here. Their answer arrives as the next message; grade it then "
                "with mastery_grade."
            )
        else:
            notice = (
                "No new question was posed: the learner already has an open "
                "question on their card, and this call re-presented that same "
                "one. Its parameters were ignored. The turn ends here — their "
                "answer arrives as the next message. Posing a question ends the "
                "turn, so do not call any further tools after mastery_quiz in "
                "the same round; nothing you plan after it will run."
            )
        if echoed:
            notice += (
                " Note: your question text also listed the options, so the card "
                "would have shown each choice twice — once as prose, once as a "
                "button. That list was removed from the stem. Pass the ask in "
                "'question' and the choices only in 'options'."
            )
        if kp.type in QUALITATIVE_TYPES:
            notice += (
                " This objective is gated qualitatively: grading this answer "
                "will not open it, however right the answer is. Use the "
                "question to probe, then have the learner explain the idea in "
                "their own words and record that with mastery_assess."
            )
        return ToolResult(
            content=notice,
            metadata={"mastery_quiz": payload, QUESTION_CARD_KEY: card},
        )


class _Unreadable(Exception):
    def __init__(self, answer: str, options: dict[str, str]) -> None:
        super().__init__(answer)
        self.answer = answer
        self.options = options


def _unreadable_choice_result(answer: str, options: dict[str, str]) -> ToolResult:
    """Ask for a definite choice rather than recording a guess as wrong."""
    shown = "; ".join(f"{label} = {body}" for label, body in options.items())
    blank = not str(answer or "").strip()
    return ToolResult(
        content=(
            (
                "The learner has not answered this question yet, so there is nothing to grade. "
                if blank
                else f"Could not tell which option {answer!r} picks, so it was NOT graded. "
            )
            + f"The options are: {shown}. Ask the learner which one they choose (or "
            "call mastery_quiz to put the question back in front of them), then call "
            "mastery_grade with the option label. Do not treat this as a wrong answer."
        ),
        success=False,
    )


class MasteryGradeTool(BaseTool):
    """Grade the learner's answer to the open question, by rule."""

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_grade",
            description=(
                "Grade the learner's answer to the question you registered with "
                "mastery_quiz. Grading is deterministic against the stored "
                "expected answer; this updates mastery, advances spaced "
                "repetition, and tells you whether the objective's gate is now "
                "cleared. Then give the learner feedback."
            ),
            parameters=[
                ToolParameter(
                    name="answer",
                    type="string",
                    description="The learner's answer, verbatim.",
                ),
                ToolParameter(
                    name="question_id",
                    type="string",
                    description=(
                        "Stable question_id from mastery_status. Pass it whenever "
                        "you have it: without one the engine can only grade the "
                        "question it is still holding open, and a question already "
                        "ruled on is not that."
                    ),
                    required=False,
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _wrong_mode_result("mastery_grade", kwargs)
        if refusal is not None:
            return refusal
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()
        answer = str(kwargs.get("answer") or "")
        question_id = str(kwargs.get("question_id") or "").strip()
        session_id, turn_id = _session_id(kwargs), _turn_id(kwargs)

        def grade(state: PathState, ledger):
            options = (
                state.active_question.question.choice_map
                if state.active_question is not None
                else {}
            )
            try:
                outcome = grade_question(
                    state,
                    ledger,
                    answer=answer,
                    question_id=question_id,
                    session_id=session_id,
                    turn_id=turn_id,
                )
            except UnreadableAnswer as exc:
                raise _Unreadable(answer, options) from exc
            except QuestionError as exc:
                raise _Refused(
                    f"{exc} — if the learner answered on their card, the engine graded "
                    "it when this turn began and the verdict is in your briefing above. "
                    "Give them feedback and carry on; do not grade it again."
                ) from exc
            return outcome, ledger.find(outcome.assessment_id)

        from masterly.services.learning_paths import PathNotFound

        try:
            record, (outcome, row) = await _store().assess(path_id, grade)
        except _Unreadable as unreadable:
            return _unreadable_choice_result(unreadable.answer, unreadable.options)
        except _Refused as refused:
            return ToolResult(content=refused.message, success=False)
        except PathNotFound:
            return _no_path_result()
        if not outcome.replayed:
            logger.info(
                "Question %s graded %s on path %s (session %s, turn %s)",
                outcome.question_id,
                "correct" if outcome.is_correct else "incorrect",
                path_id,
                session_id,
                turn_id,
            )
        state = record.state
        kp, _, _ = find_knowledge_point(state, outcome.knowledge_point_id)
        mastered = bool(kp and is_mastered(state, kp))
        gate = gate_kind(kp) if kp else ""
        if mastered:
            next_move = "going: this objective is mastered, so continue with mastery_status.next."
        elif gate == "qualitative":
            # Answers land in the accuracy, never in this gate: more questions
            # cannot clear it however many are right.
            next_move = (
                "going on the same objective — but this one is gated "
                "qualitatively, so more questions cannot clear it however many "
                "the learner gets right. Teach the gap this attempt exposed, "
                "then ask them to explain the idea in their own words and "
                "record your judgement with mastery_assess. That call is the "
                "only thing that opens this gate."
            )
        else:
            next_move = (
                "going on the same objective — teach the gap this attempt "
                "exposed, and when you pose the next question with "
                "mastery_quiz put that call last, since it ends the turn."
            )
        options = {option.label: option.body for option in row.options} if row else {}
        payload = {
            "is_correct": outcome.is_correct,
            "replayed": outcome.replayed,
            "path_revision": record.revision,
            "knowledge_point_id": outcome.knowledge_point_id,
            "question_id": outcome.question_id,
            "mastery": round(display_mastery(state, kp), 3) if kp else 0.0,
            "threshold": round(gate_threshold(kp.type), 3) if kp else 0.0,
            "gate": gate,
            "mastered": mastered,
            "next": next_objective(state).to_dict(),
            # The answer key, released to the card now that the question is graded.
            "result": build_grade_result(
                question_id=outcome.question_id,
                is_correct=outcome.is_correct,
                learner_answer=row.user_answer if row else answer,
                correct_label=row.expected_answer if row else "",
                choice_options=options,
                explanation=row.explanation if row else "",
            ),
            "instruction": (
                "The card now shows the verdict, the correct option and your "
                "explanation, so do not restate the answer key. Say what this "
                "attempt tells you about their grasp of the objective, then keep "
                + next_move
                + " Never end the turn without saying anything."
            ),
        }
        return _json_result(payload, meta_key=GRADE_META_KEY)


class MasterySkipQuestionTool(BaseTool):
    """Drop the open question without a graded result."""

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_skip_question",
            description=(
                "Abandon the currently open mastery question without grading "
                "it. This keeps every attempt and mastery level already earned, "
                "but gives no credit for the abandoned question. Use it only "
                "when the learner explicitly asks to skip this question or the "
                "question is unrecoverably stuck; if mastery_status reports an "
                "answered interaction, retry mastery_grade first."
            ),
            parameters=[],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _wrong_mode_result("mastery_skip_question", kwargs)
        if refusal is not None:
            return refusal
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()

        def skip(state: PathState):
            active = state.active_question
            question_id = active.question.question_id if active is not None else ""
            return question_id, abandon_active_question(state)

        from masterly.services.learning_paths import PathNotFound

        try:
            record, (question_id, skipped) = await _store().mutate(path_id, skip)
        except PathNotFound:
            return _no_path_result()
        if skipped:
            logger.info(
                "Question %s skipped on path %s (session %s, turn %s)",
                question_id,
                path_id,
                _session_id(kwargs),
                _turn_id(kwargs),
            )
        payload = {
            "status": "skipped" if skipped else "no_pending_question",
            "skipped": skipped,
            "path_revision": record.revision,
            "question_id": question_id,
            "next": next_objective(record.state).to_dict(),
            "instruction": (
                "The question was abandoned without an attempt or mastery credit. "
                "Continue the objective from mastery_status.next and register a "
                "different question with mastery_quiz."
                if skipped
                else "No question was open; follow mastery_status.next."
            ),
        }
        return _json_result(payload, meta_key="mastery_skip_question")


class MasteryAssessTool(BaseTool):
    """Judge a concept or design point from the learner's own explanation."""

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_assess",
            description=(
                "Record your judgement of a CONCEPT or DESIGN objective after the "
                "learner explains it in their own words (a Feynman-style check). "
                "Pass passed=true only when the explanation is correct and "
                "complete enough to count as mastery — this is the gate for these "
                "objective types. For MEMORY / PROCEDURE objectives use "
                "mastery_quiz + mastery_grade instead."
            ),
            parameters=[
                ToolParameter(
                    name="knowledge_point_id",
                    type="string",
                    description="Objective id from mastery_status (verbatim).",
                ),
                ToolParameter(
                    name="passed",
                    type="boolean",
                    description="True if the explanation demonstrates mastery.",
                ),
                ToolParameter(
                    name="feedback",
                    type="string",
                    description="Short note on what was strong or missing (stored as evidence).",
                    required=False,
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _wrong_mode_result("mastery_assess", kwargs)
        if refusal is not None:
            return refusal
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()
        kp_id = str(kwargs.get("knowledge_point_id") or "").strip()
        if not kp_id:
            return ToolResult(content="mastery_assess needs a knowledge_point_id.", success=False)
        passed = bool(kwargs.get("passed"))
        feedback = str(kwargs.get("feedback") or "").strip()
        session_id, turn_id = _session_id(kwargs), _turn_id(kwargs)

        def judge(state: PathState, ledger):
            kp, _, _ = find_knowledge_point(state, kp_id)
            if kp is None:
                raise _Refused(f"Unknown objective {kp_id!r}; call mastery_status for valid ids.")
            _review_scope_refusal(kwargs, state, kp)
            if kp.type not in QUALITATIVE_TYPES:
                raise _Refused(
                    f"Objective {kp.name!r} is a {kp.type.value} type — gate it with "
                    "mastery_quiz + mastery_grade, not mastery_assess."
                )
            try:
                return record_qualitative(
                    state,
                    ledger,
                    kp_id,
                    passed=passed,
                    evidence=feedback,
                    session_id=session_id,
                    turn_id=turn_id,
                )
            except QuestionError as exc:
                raise _Refused(str(exc)) from exc

        from masterly.services.learning_paths import PathNotFound

        try:
            record, recorded = await _store().assess(path_id, judge)
        except _Refused as refused:
            return ToolResult(content=refused.message, success=False)
        except PathNotFound:
            return _no_path_result()
        if recorded:
            logger.info(
                "Explanation of %s judged %s on path %s (session %s, turn %s)",
                kp_id,
                "passed" if passed else "not yet",
                path_id,
                session_id,
                turn_id,
            )
        state = record.state
        kp, _, _ = find_knowledge_point(state, kp_id)
        payload = {
            "knowledge_point_id": kp_id,
            "path_revision": record.revision,
            "passed": passed,
            "mastered": bool(kp and is_mastered(state, kp)),
            "mastery": round(display_mastery(state, kp), 3) if kp else 0.0,
            "next": next_objective(state).to_dict(),
        }
        return _json_result(payload, meta_key="mastery_assess")


class MasteryRepairQuestionTool(BaseTool):
    """Take back a bad question or fix its answer key, so it stops counting against the learner."""

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_repair_question",
            description=(
                "Repair an invalid mastery question or an incorrect answer key. "
                "action='void' removes the attempt from mastery, errors and review. "
                "action='correct' writes the true expected answer and re-grades the "
                "stored reply. Use this when the learner reports a bad question; do "
                "not keep quizzing the same objective on a known-wrong key."
            ),
            parameters=[
                ToolParameter(
                    name="action",
                    type="string",
                    description="void | correct",
                    enum=["void", "correct"],
                ),
                ToolParameter(
                    name="reason",
                    type="string",
                    description="Why this question or answer key is being repaired.",
                ),
                ToolParameter(
                    name="question_id",
                    type="string",
                    description="Question to repair. Defaults to the active or latest question.",
                    required=False,
                ),
                ToolParameter(
                    name="expected_answer",
                    type="string",
                    description="The corrected answer key. Required when action is correct.",
                    required=False,
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _wrong_mode_result("mastery_repair_question", kwargs)
        if refusal is not None:
            return refusal
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()

        def repair(state: PathState, ledger):
            try:
                return repair_question(
                    state,
                    ledger,
                    str(kwargs.get("question_id") or "").strip(),
                    action=str(kwargs.get("action") or ""),
                    expected_answer=str(kwargs.get("expected_answer") or ""),
                    reason=str(kwargs.get("reason") or ""),
                )
            except QuestionError as exc:
                raise _Refused(str(exc)) from exc

        from masterly.services.learning_paths import PathNotFound

        try:
            record, details = await _store().assess(path_id, repair)
        except _Refused as refused:
            return ToolResult(content=refused.message, success=False)
        except PathNotFound:
            return _no_path_result()
        logger.info(
            "Question %s repaired (%s) on path %s (session %s, turn %s)",
            details["question_id"],
            details["action"],
            path_id,
            _session_id(kwargs),
            _turn_id(kwargs),
        )
        state = record.state
        kp, _, _ = find_knowledge_point(state, details["knowledge_point_id"])
        payload = {
            "status": "repaired",
            "action": details["action"],
            "question_id": details["question_id"],
            "knowledge_point_id": details["knowledge_point_id"],
            "path_revision": record.revision,
            "is_correct": details["is_correct"],
            "mastery": round(display_mastery(state, kp), 3) if kp is not None else 0.0,
            "mastered": is_mastered(state, kp) if kp is not None else False,
            "next": next_objective(state).to_dict(),
            "instruction": (
                "The invalid question no longer counts as learner error. "
                "Continue from mastery_status.next."
                if details["action"] == "void"
                else "The answer key was corrected and the stored reply was re-graded. "
                "Continue from mastery_status.next."
            ),
        }
        return _json_result(payload, meta_key="mastery_repair_question")


class MasteryDeferObjectiveTool(BaseTool):
    """Leave a point for later without counting it mastered."""

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_defer_objective",
            description=(
                "Temporarily defer the current (or named) objective and continue "
                "with the next eligible one. This does not mark the objective "
                "mastered. Use it only when the learner explicitly asks to move on "
                "for now. Skipping a question is still mastery_skip_question."
            ),
            parameters=[
                ToolParameter(
                    name="knowledge_point_id",
                    type="string",
                    description="Objective to defer. Defaults to the current next objective.",
                    required=False,
                ),
                ToolParameter(
                    name="reason",
                    type="string",
                    description="Optional note for why this objective is deferred.",
                    required=False,
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        refusal = _wrong_mode_result("mastery_defer_objective", kwargs)
        if refusal is not None:
            return refusal
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()

        def defer(state: PathState):
            try:
                return defer_objective(
                    state,
                    str(kwargs.get("knowledge_point_id") or "").strip(),
                    note=str(kwargs.get("reason") or ""),
                )
            except QuestionError as exc:
                raise _Refused(str(exc)) from exc

        from masterly.services.learning_paths import PathNotFound

        try:
            record, details = await _store().mutate(path_id, defer)
        except _Refused as refused:
            return ToolResult(content=refused.message, success=False)
        except PathNotFound:
            return _no_path_result()
        logger.info(
            "Objective %s deferred on path %s (session %s, turn %s)",
            details["knowledge_point_id"],
            path_id,
            _session_id(kwargs),
            _turn_id(kwargs),
        )
        state = record.state
        kp, _, _ = find_knowledge_point(state, details["knowledge_point_id"])
        name = path_display_name(state, provisional_name(record.goal))
        payload = {
            "status": "deferred",
            "knowledge_point_id": details["knowledge_point_id"],
            "path_revision": record.revision,
            "mastered": is_mastered(state, kp) if kp is not None else False,
            "abandoned_question": details["abandoned_question"],
            "next": next_objective(state).to_dict(),
            "map": map_summary(state, name),
            "instruction": (
                "The objective is deferred, not mastered. Continue with "
                "mastery_status.next. Do not treat this as clearing the gate."
            ),
        }
        return _json_result(payload, meta_key="mastery_defer_objective")


# -- modes -------------------------------------------------------------------


def _mode_instructions(mode: str) -> str:
    """The prompt block of *mode*, handed back inside the tool result.

    The system prompt was assembled before the turn's first round and still
    frames the mode the turn opened in; only a tool result can correct that.
    """
    try:
        from masterly.services.prompt import get_prompt_manager

        pack = (
            get_prompt_manager().load_prompts(
                module_name="learning_path", agent_name="tutor_loop", language="en"
            )
            or {}
        )
    except Exception:
        return ""
    section = pack.get("session")
    return str(section.get(mode) or "").strip() if isinstance(section, dict) else ""


class MasteryModeTool(BaseTool):
    """Move the conversation between designing, learning and reviewing."""

    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="mastery_mode",
            description=(
                "Switch what this conversation is doing: 'outline' to design "
                "or change the outline, 'study' to work it forward, 'review' to "
                "re-test what is already mastered. Call it when the learner "
                "asks for something the current mode's tools cannot do — a "
                "refused tool names the mode it needs. Say what you are "
                "switching to and why: the learner sees the mode above the "
                "conversation and can change it themselves."
            ),
            parameters=[
                ToolParameter(
                    name="mode",
                    type="string",
                    description="outline | study | review",
                    enum=list(MODES),
                ),
                ToolParameter(
                    name="reason",
                    type="string",
                    description=(
                        "One short phrase for why, in the learner's language. "
                        "Shown with the mode change."
                    ),
                    required=False,
                ),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        path_id = _path_id(kwargs)
        if not path_id:
            return _no_path_result()
        requested = str(kwargs.get("mode") or "").strip().lower()
        if requested not in MODES:
            return ToolResult(
                content=(
                    f"{requested!r} is not a mode. Use one of: "
                    f"{', '.join(repr(mode) for mode in MODES)}."
                ),
                success=False,
            )
        record = await _store().get(path_id)
        if record is None:
            return _no_path_result()
        has_outline = any(module.knowledge_points for module in record.state.modules)
        refusal = admission_error(requested, has_outline=has_outline)
        if refusal:
            return ToolResult(content=refusal, success=False)
        current = _mode(kwargs)
        bind = kwargs.get("_bind_active_mode")
        if callable(bind):
            # The rest of this turn runs in the new mode.
            bind(requested)
        session_id = str(kwargs.get("_session_id") or "").strip()
        if session_id:
            # And so does the next turn, and a reload.
            from masterly.services.session.store import get_session_store

            await get_session_store().update_session_preferences(
                session_id, {"learning_mode": requested}
            )
        if requested != current:
            logger.info(
                "Mode %s -> %s on path %s (session %s, turn %s)",
                current,
                requested,
                path_id,
                session_id,
                kwargs.get("_turn_id") or "",
            )
        return _json_result(
            {
                "status": "unchanged" if requested == current else "switched",
                "previous_mode": current,
                "mode": requested,
                "instructions": _mode_instructions(requested),
                "reason": str(kwargs.get("reason") or "").strip()[:200],
            },
            meta_key="mastery_mode",
        )


TUTOR_TOOL_TYPES: tuple[type[BaseTool], ...] = (
    MasteryStatusTool,
    MasteryProfileTool,
    MasteryBuildTool,
    MasteryReviseTool,
    MasteryQuizTool,
    MasteryGradeTool,
    MasterySkipQuestionTool,
    MasteryModeTool,
    MasteryAssessTool,
    MasteryRepairQuestionTool,
    MasteryDeferObjectiveTool,
)

__all__ = [
    "TUTOR_TOOL_NAMES",
    "TUTOR_TOOL_TYPES",
    "MasteryAssessTool",
    "MasteryDeferObjectiveTool",
    "MasteryRepairQuestionTool",
    "MasteryBuildTool",
    "MasteryGradeTool",
    "MasteryModeTool",
    "MasteryProfileTool",
    "MasteryQuizTool",
    "MasteryReviseTool",
    "MasterySkipQuestionTool",
    "MasteryStatusTool",
]
