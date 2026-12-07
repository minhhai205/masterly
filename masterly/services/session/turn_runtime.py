"""Runs turns: question in, events out, answer saved.

A turn runs in its own task, independent of the connection that started it.
Closing the page only drops a subscriber; coming back replays the stored events
and follows the rest live. Events are written to ``turn_events`` in small
batches while the turn runs, and completely before its ``done`` is sent, so a
client that has seen ``done`` can always read the whole turn back.

Each account reaches only its own turns: every lookup goes through that
account's ``ChatStore``.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
import logging
import time
from typing import Any

from masterly.capabilities.learning_path.loop import (
    CARD_GRADE_KEY,
    CARD_SKIP_KEY,
    MODE_CHANGED_KEY,
    MODE_KEY,
    PATH_KEY,
    posted_a_card,
)
from masterly.capabilities.learning_path.mode import (
    DEFAULT_MODE,
    admission_error,
    normalize_mode,
)
from masterly.core.citations import CitationLedger
from masterly.core.context import TurnRuntimeContext, UnifiedContext
from masterly.core.stream import StreamEvent, StreamEventType
from masterly.core.trace import ANSWER_BEARING_CALL_KINDS, build_trace_metadata
from masterly.services.attachments import (
    AttachmentRecord,
    AttachmentShelf,
    AttachmentStore,
    get_attachment_store,
)
from masterly.services.config import get_model_catalog_service
from masterly.services.llm import clean_thinking_tags
from masterly.services.llm.multimodal import is_anthropic_binding
from masterly.services.model_selection import LLMSelection, model_name
from masterly.services.model_selection.runtime import activate_llm_selection

from .context_builder import ContextBuilder
from .provider_response_state import normalize_provider_response_state
from .session_title import fallback_title, generate_title
from .store import (
    ACTIVE_TURN_STATUSES,
    ActiveTurnConflict,
    DEFAULT_TITLE,
    ChatStore,
    SessionArchived,
    get_session_store,
)

logger = logging.getLogger(__name__)

# Turns of a learning path's conversations run on its tutor.
TUTOR_CAPABILITY = "learning_path"
# Where a path's conversation keeps its mode, in ``sessions.preferences``.
LEARNING_MODE = "learning_mode"

_FLUSH_SECONDS = 1.0
_POLL_SECONDS = 1.0

MODEL_NOT_CONFIGURED = "model_not_configured"
SERVER_SHUTDOWN = "server_shutdown"
INTERNAL_ERROR = "internal_error"


class TurnRejected(RuntimeError):
    """The request cannot start a turn; ``code`` says why."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class _Unchanged:
    """The conversation keeps the model it uses."""


_UNCHANGED = _Unchanged()


@dataclass(frozen=True)
class _ModelChoice:
    """``selection`` is None for the group's default."""

    selection: LLMSelection | None
    name: str
    gone: bool = False


@dataclass
class _Execution:
    turn_id: str
    session_id: str
    store: ChatStore
    capability: str
    # The learning path the conversation belongs to, and what it is doing.
    path_id: str | None
    mode: str
    # The account's interface language: for a question that does not tell its own.
    language: str
    question: str
    question_id: int
    # Where the context ends: the message the question follows, None at the start.
    parent_id: int | None
    # What the question came with.
    attachments: list[AttachmentRecord]
    attachment_store: AttachmentStore
    model: _ModelChoice
    # The knowledge bases the turn searches, by id; a learning path's come from its sources.
    knowledge_bases: list[str] | None = None
    # The learning path as read for this turn.
    path: Any = None
    # The note open beside the conversation (``OpenNote``), read as the question came.
    note: Any = None
    #: The question card this message answers (``question_id``, ``text``) or declines.
    card_answer: dict[str, str] | None = None
    card_skip: dict[str, str] | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    persisted: int = 0
    subscribers: list[asyncio.Queue[dict[str, Any] | None]] = field(default_factory=list)
    flush_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # ``task`` sees the turn through to a saved state; ``answering`` is the part
    # that can be cancelled.
    task: asyncio.Task[None] | None = None
    answering: asyncio.Task[None] | None = None
    # Set while the turn waits for the learner's answer to a card.
    reply: asyncio.Future[dict[str, Any]] | None = None
    cancel_requested: bool = False
    shutting_down: bool = False

    def stop(self) -> None:
        self.cancel_requested = True
        if self.answering is not None and not self.answering.done():
            self.answering.cancel()


class _Answer:
    """The visible answer text, assembled from the stream."""

    def __init__(self) -> None:
        self._segments: list[tuple[str | None, str]] = []
        self._retracted: set[str] = set()

    def add(self, event: StreamEvent) -> None:
        metadata = event.metadata or {}
        call_id = str(metadata["call_id"]) if metadata.get("call_id") else None
        if event.type == StreamEventType.CONTENT:
            if call_id is None or metadata.get("call_kind") in ANSWER_BEARING_CALL_KINDS:
                self._segments.append((call_id, event.content))
        elif (
            call_id
            and metadata.get("trace_kind") == "call_status"
            and metadata.get("call_state") == "complete"
            and metadata.get("answer_visible") is False
        ):
            # A round whose text was taken back out of the answer.
            self._retracted.add(call_id)

    @property
    def text(self) -> str:
        return clean_thinking_tags(
            "".join(text for call_id, text in self._segments if call_id not in self._retracted)
        )


async def _read_path(execution: _Execution) -> Any:
    """The conversation's learning path, read once per turn; None when there is
    none or it cannot be read (the turn is still worth answering)."""
    if not execution.path_id:
        return None
    if execution.path is not None:
        return execution.path
    from masterly.services.learning_paths import get_path_store

    try:
        execution.path = await get_path_store().get(execution.path_id)
    except Exception:
        logger.warning(
            "Could not read learning path %s for turn %s", execution.path_id, execution.turn_id
        )
        return None
    return execution.path


async def _path_sources(execution: _Execution) -> tuple[list[AttachmentRecord], dict[str, str]]:
    """The materials chosen for the conversation's learning path, those still
    kept, and the text of its notes as they read now."""
    from masterly.learning.models import TopicSourceKind

    record = await _read_path(execution)
    if record is None:
        return [], {}
    found: list[AttachmentRecord] = []
    texts: dict[str, str] = {}
    for source in sorted(record.state.sources, key=lambda item: item.position):
        if not source.source_id:
            continue
        if source.kind == TopicSourceKind.NOTE:
            note = await _path_note(source.source_id)
            if note is not None:
                found.append(note[0])
                texts[note[0].id] = note[1]
        elif source.kind in (TopicSourceKind.FILE, TopicSourceKind.CHAT):
            kept = await execution.attachment_store.get(source.source_id)
            if kept is not None:
                found.append(kept)
    return found, texts


async def _path_note(note_id: str) -> tuple[AttachmentRecord, str] | None:
    """A note chosen for the path, read like a Markdown file; None once it is
    gone or empty."""
    from masterly.multi_user.context import get_current_user
    from masterly.services.notes.chat import note_name
    from masterly.services.notes.store import NoteStore

    try:
        note = await NoteStore(get_current_user().id).get(note_id)
    except Exception:
        logger.warning("Could not read note %s of a learning path", note_id)
        return None
    text = (note.content or "") if note is not None else ""
    if note is None or not text.strip():
        return None
    record = AttachmentRecord(
        id=note.id,
        kind="document",
        name=f"{note_name(note.title, note.heading)}.md",
        mime="text/markdown",
        ext="md",
        size=len(text.encode()),
        chars=len(text),
    )
    return record, text


def _records(rows: list[dict[str, Any]]) -> list[AttachmentRecord]:
    return [record for row in rows if (record := AttachmentRecord.from_dict(row)) is not None]


@dataclass
class _Outcome:
    status: str = "completed"
    error: str = ""
    failure_code: str = ""
    retryable: bool = False


class TurnRuntime:
    """The turns running in this process."""

    def __init__(self) -> None:
        self._executions: dict[str, _Execution] = {}
        self._background: set[asyncio.Task[Any]] = set()
        self._accepting = True

    # --- starting -----------------------------------------------------------

    async def start_turn(
        self,
        content: str,
        *,
        session_id: str | None = None,
        workspace_id: str | None = None,
        branch: bool = False,
        parent_message_id: int | None = None,
        path_id: str | None = None,
        learning_mode: str | None = None,
        attachments: list[str] | None = None,
        model: dict[str, str] | None | _Unchanged = _UNCHANGED,
        knowledge_bases: list[str] | _Unchanged = _UNCHANGED,
        card_answer: dict[str, str] | None = None,
        card_skip: dict[str, str] | None = None,
        note: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Save the question and start answering it.

        A conversation on a learning path is answered by its tutor; any other by
        chat. *card_answer* or *card_skip* says which question card the message
        settles; it is settled before the tutor starts.
        """
        self._ensure_accepting()
        store = get_session_store()
        records = await self._attached(attachments or [])
        if session_id:
            session = await store.get_session(session_id)
            if session is None:
                raise TurnRejected("session_not_found", "Conversation not found.")
        elif path_id:
            mode = await self._opening_mode(path_id, learning_mode)
            try:
                session = await store.create_session(
                    path_id=path_id, preferences={LEARNING_MODE: mode}
                )
            except LookupError as exc:
                raise TurnRejected("path_not_found", "Learning path not found.") from exc
        else:
            try:
                session = await store.create_session(workspace_id=workspace_id)
            except LookupError as exc:
                raise TurnRejected("workspace_not_found", "Workspace not found.") from exc
        sid = session["id"]
        capability = TUTOR_CAPABILITY if session.get("path_id") else "chat"
        opened = not session_id

        if branch:
            parent = parent_message_id
            if parent is not None and not await store.has_message(sid, parent):
                raise TurnRejected("message_not_found", "The edited message no longer exists.")
        else:
            last = await store.get_last_message(sid)
            parent = last["id"] if last else None

        try:
            turn = await self._begin(store, sid, capability)
        except ActiveTurnConflict:
            # The path is busy elsewhere: the conversation just opened for this
            # question would be left empty.
            if opened:
                await store.delete_session(sid)
            raise
        try:
            choice = await self._choose_model(store, session, model)
            searched = await self._choose_knowledge(store, session, knowledge_bases)
            opened_note = await _open_note(note)
            question_id = await store.add_message(
                sid,
                "user",
                content,
                capability=capability,
                attachments=[record.to_dict() for record in records],
                metadata={
                    "turn_id": turn["id"],
                    **({"mastery_answer": card_answer} if card_answer else {}),
                    **({"mastery_skip": card_skip} if card_skip else {}),
                    **_selection_metadata(opened_note),
                },
                parent_message_id=parent,
            )
        except Exception:
            await store.transition_turn(
                turn["id"], "failed", error="The question could not be saved.", retryable=True
            )
            raise
        self._launch(
            store,
            turn,
            content,
            question_id,
            parent,
            records,
            choice,
            session,
            knowledge_bases=searched,
            card_answer=card_answer,
            card_skip=card_skip,
            note=opened_note,
        )
        return turn

    @staticmethod
    async def _opening_mode(path_id: str, wanted: str | None) -> str:
        """The mode a new conversation on the path opens in; one it cannot enter gives way."""
        wanted = normalize_mode(wanted)
        if wanted == DEFAULT_MODE:
            return DEFAULT_MODE
        from masterly.services.learning_paths import get_path_store

        record = await get_path_store().get(path_id)
        has_outline = bool(record) and any(
            module.knowledge_points for module in record.state.modules
        )
        return DEFAULT_MODE if admission_error(wanted, has_outline=has_outline) else wanted

    @staticmethod
    async def _attached(ids: list[str]) -> list[AttachmentRecord]:
        if not ids:
            return []
        shelf = get_attachment_store()
        records = [await shelf.get(attachment_id) for attachment_id in dict.fromkeys(ids)]
        if any(record is None for record in records):
            raise TurnRejected("attachment_not_found", "An attachment no longer exists.")
        return [record for record in records if record is not None]

    @staticmethod
    async def _choose_model(
        store: ChatStore, session: dict[str, Any], model: dict[str, str] | None | _Unchanged
    ) -> _ModelChoice:
        """The model that answers, remembered for the conversation's next questions.

        One the group no longer has gives way to the default: the question is
        still worth answering.
        """
        kept = session["preferences"].get("llm_selection")
        wanted = kept if isinstance(model, _Unchanged) else model
        catalog = get_model_catalog_service().load()
        try:
            selection = LLMSelection.from_payload(wanted)
        except ValueError:
            selection = None
        name = model_name(catalog, selection)
        gone = selection is not None and not name
        if gone:
            selection, name = None, model_name(catalog, None)
        stored = selection.to_dict() if selection else None
        if stored != kept:
            await store.update_session_preferences(session["id"], {"llm_selection": stored})
        return _ModelChoice(selection, name, gone)

    @staticmethod
    async def _choose_knowledge(
        store: ChatStore, session: dict[str, Any], wanted: list[str] | _Unchanged
    ) -> list[str] | None:
        """The knowledge bases the conversation searches, remembered for its next questions.

        One it never chose searches none; bases since deleted drop out. A learning path's conversation keeps none (None).
        """
        if session.get("path_id"):
            return None
        from masterly.multi_user.context import get_current_user
        from masterly.services.knowledge.chat import PREFERENCE, chosen_ids, resolve_bases
        from masterly.services.knowledge.processing import store_for

        kept = chosen_ids(session.get("preferences"))
        asked = kept if isinstance(wanted, _Unchanged) else list(wanted)
        bases = await resolve_bases(
            store_for(get_current_user()), session.get("workspace_id"), asked
        )
        ids = [base.id for base in bases]
        if not isinstance(wanted, _Unchanged) and ids != kept:
            await store.update_session_preferences(session["id"], {PREFERENCE: ids})
        return ids

    async def regenerate(
        self,
        session_id: str,
        *,
        model: dict[str, str] | None | _Unchanged = _UNCHANGED,
        knowledge_bases: list[str] | _Unchanged = _UNCHANGED,
        note: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Answer the conversation's last question again.

        The earlier answer stays beside the new one, so a failed attempt never
        costs the learner what they already had.
        """
        self._ensure_accepting()
        store = get_session_store()
        session = await store.get_session(session_id)
        if session is None:
            raise TurnRejected("session_not_found", "Conversation not found.")
        last = await store.get_last_message(session_id)
        question = last
        if last and last["role"] == "assistant":
            question = await store.get_message(session_id, last["parent_message_id"])
        if question is None or question["role"] != "user":
            raise TurnRejected("nothing_to_regenerate", "There is no question to answer again.")
        capability = TUTOR_CAPABILITY if session.get("path_id") else "chat"
        turn = await self._begin(store, session_id, capability)
        try:
            choice = await self._choose_model(store, session, model)
            searched = await self._choose_knowledge(store, session, knowledge_bases)
            opened_note = await _open_note(note)
        except Exception:
            await store.transition_turn(
                turn["id"], "failed", error="The turn could not be started.", retryable=True
            )
            raise
        self._launch(
            store,
            turn,
            question["content"],
            question["id"],
            question["parent_message_id"],
            _records(question["attachments"]),
            choice,
            session,
            knowledge_bases=searched,
            note=opened_note,
        )
        return turn

    @staticmethod
    async def _begin(store: ChatStore, session_id: str, capability: str) -> dict[str, Any]:
        try:
            return await store.begin_turn(session_id, capability)
        except SessionArchived as exc:
            raise TurnRejected("session_archived", "This conversation is archived.") from exc

    def _ensure_accepting(self) -> None:
        if not self._accepting:
            raise TurnRejected(SERVER_SHUTDOWN, "The server is restarting. Please try again.")

    def _launch(
        self,
        store: ChatStore,
        turn: dict[str, Any],
        question: str,
        question_id: int,
        parent_id: int | None,
        attachments: list[AttachmentRecord],
        model: _ModelChoice,
        session: dict[str, Any],
        *,
        knowledge_bases: list[str] | None = None,
        card_answer: dict[str, str] | None = None,
        card_skip: dict[str, str] | None = None,
        note: Any = None,
    ) -> None:
        from masterly.multi_user.context import get_current_user

        path_id = session.get("path_id")
        mode = normalize_mode((session.get("preferences") or {}).get(LEARNING_MODE))
        execution = _Execution(
            turn_id=turn["id"],
            session_id=turn["session_id"],
            store=store,
            capability=turn["capability"],
            path_id=path_id,
            mode=mode,
            language=get_current_user().language,
            question=question,
            question_id=question_id,
            parent_id=parent_id,
            attachments=attachments,
            attachment_store=get_attachment_store(),
            model=model,
            knowledge_bases=None if path_id else knowledge_bases,
            card_answer=card_answer if path_id else None,
            card_skip=card_skip if path_id else None,
            note=note,
        )
        self._executions[execution.turn_id] = execution
        execution.task = asyncio.create_task(self._run(execution), name=f"turn-{turn['id']}")

    # --- running ------------------------------------------------------------

    async def _run(self, execution: _Execution) -> None:
        answer = _Answer()
        context = UnifiedContext(
            session_id=execution.session_id,
            user_message=execution.question,
            active_capability=execution.capability,
            language=execution.language,
            # What is remembered about the learner joins here (memory_context).
            runtime=TurnRuntimeContext(
                turn_id=execution.turn_id,
                wait_for_user_reply=lambda: self._wait_for_reply(execution),
            ),
            metadata={
                "turn_id": execution.turn_id,
                **(
                    {PATH_KEY: execution.path_id, MODE_KEY: execution.mode}
                    if execution.path_id
                    else {}
                ),
            },
        )
        outcome = _Outcome()
        usage: dict[str, Any] = {}
        flusher = asyncio.create_task(self._flush_periodically(execution))
        try:
            self._publish(
                execution,
                StreamEvent(
                    type=StreamEventType.SESSION,
                    source="turn_runtime",
                    metadata={
                        "session_id": execution.session_id,
                        "turn_id": execution.turn_id,
                        "user_message_id": execution.question_id,
                        # The model the learner had chosen is gone.
                        **({"model_reset": True} if execution.model.gone else {}),
                    },
                ),
            )
            execution.answering = asyncio.create_task(
                self._answer(execution, context, answer, outcome, usage)
            )
            if execution.cancel_requested:
                execution.answering.cancel()
            try:
                await execution.answering
            except asyncio.CancelledError:
                outcome.status = "failed" if execution.shutting_down else "cancelled"
                outcome.failure_code = SERVER_SHUTDOWN if execution.shutting_down else ""
                outcome.retryable = execution.shutting_down
                outcome.error = (
                    "The server restarted during this answer." if execution.shutting_down else ""
                )
            except Exception as exc:
                logger.error("Turn %s failed: %s", execution.turn_id, exc, exc_info=True)
                self._fail(outcome, exc)
        finally:
            flusher.cancel()
            try:
                await self._finish(execution, context, answer, outcome, usage)
            except Exception:
                logger.exception("Could not save the end of turn %s", execution.turn_id)
            finally:
                self._executions.pop(execution.turn_id, None)
                for queue in execution.subscribers:
                    queue.put_nowait(None)

    @staticmethod
    def _fail(outcome: _Outcome, exc: Exception) -> None:
        from masterly.services.llm.exceptions import LLMConfigError
        from masterly.services.llm.failure import model_failure

        outcome.status = "failed"
        outcome.error = str(exc) or type(exc).__name__
        if isinstance(exc, LLMConfigError):
            outcome.failure_code = MODEL_NOT_CONFIGURED
            return
        code = getattr(exc, "error_code", None)
        if not (isinstance(code, str) and code):
            code = model_failure(exc) or INTERNAL_ERROR
        retryable = getattr(exc, "retryable", None)
        outcome.failure_code = code
        outcome.retryable = retryable if isinstance(retryable, bool) else True

    async def _answer(
        self,
        execution: _Execution,
        context: UnifiedContext,
        answer: _Answer,
        outcome: _Outcome,
        usage: dict[str, Any],
    ) -> None:
        from masterly.runtime.orchestrator import run_turn
        from masterly.services.llm.config import get_llm_config

        async def forward(event: StreamEvent) -> None:
            self._publish(execution, event)

        if execution.model.selection is not None:
            # Scoped to this task, and so to this turn.
            llm_config, _ = activate_llm_selection(execution.model.selection)
        else:
            llm_config = get_llm_config()
        if execution.parent_id is not None:
            history = await ContextBuilder(execution.store).build(
                session_id=execution.session_id,
                llm_config=llm_config,
                language=execution.language,
                on_event=forward,
                leaf_message_id=execution.parent_id,
            )
            context.runtime.citations = CitationLedger(
                await execution.store.get_branch_sources(
                    execution.session_id, execution.parent_id
                )
            )
            context.conversation_history = history.conversation_history
            context.runtime.model_history = history.model_history
            context.runtime.previous_model_turn = history.previous_model_turn
        await self._put_attachments(execution, context, llm_config.binding)
        await self._put_knowledge(execution, context, llm_config)
        if execution.note is not None:
            context.runtime.note = execution.note
            context.note_manifest = execution.note.manifest()
        await self._settle_card(execution, context)

        async for event in run_turn(context):
            if event.type == StreamEventType.DONE:
                usage.update(event.metadata.get("usage_summary") or {})
                if event.metadata.get("status") == "failed" and outcome.status != "failed":
                    outcome.status = "failed"
                continue
            answer.add(event)
            if event.type == StreamEventType.ERROR and event.metadata.get("turn_terminal"):
                outcome.status = "failed"
                outcome.error = event.content
                outcome.failure_code = str(event.metadata.get("error_code") or INTERNAL_ERROR)
                outcome.retryable = bool(event.metadata.get("retryable", True))
                # ``_finish`` reports the failure once, with its code.
                continue
            if event.type == StreamEventType.TOOL_CALL or event.metadata.get("ask_user_resolved"):
                # A reload rebuilds the answer from its saved text; this mark
                # says where in it the tool row, or the learner's reply, belongs.
                event.metadata.setdefault("assistant_content_offset", len(answer.text))
            self._publish(execution, event)
            if context.metadata.pop(MODE_CHANGED_KEY, False):
                # The tutor switched mode: the buttons above the conversation follow.
                execution.mode = normalize_mode(context.metadata.get(MODE_KEY))
                self._publish(
                    execution,
                    StreamEvent(
                        type=StreamEventType.SESSION_META,
                        source="turn_runtime",
                        metadata={"learning_mode": execution.mode},
                    ),
                )

    async def _settle_card(self, execution: _Execution, context: UnifiedContext) -> None:
        """Grade a card answer, or drop a declined card, before the tutor writes a word.

        Everything the verdict needs is already stored, so the learner sees it at
        once instead of after a model round. The verdict goes out as a
        ``mastery_grade`` result, which is what the card reads. Best effort: a card
        that cannot be settled (stale, unreadable) is left for the tutor.
        """
        if not execution.path_id:
            return
        from masterly.capabilities.learning_path.tools import (
            MasteryGradeTool,
            MasterySkipQuestionTool,
        )
        from masterly.services.learning_paths import get_path_store

        private = {
            "_path_id": execution.path_id,
            "_learning_mode": execution.mode,
            "_session_id": execution.session_id,
            "_turn_id": execution.turn_id,
        }
        answer = execution.card_answer or {}
        if answer.get("question_id") and answer.get("text"):
            question_id = answer["question_id"]
            try:
                result = await MasteryGradeTool().execute(
                    **private, question_id=question_id, answer=answer["text"]
                )
            except Exception:
                logger.warning(
                    "Could not grade the card answer to %s in turn %s (session %s)",
                    question_id,
                    execution.turn_id,
                    execution.session_id,
                )
                result = None
            payload = (result.metadata or {}).get("mastery_grade") if result else None
            if result is not None and result.success and isinstance(payload, dict):
                context.metadata[CARD_GRADE_KEY] = payload
                self._publish_card_step(
                    execution, "mastery_grade", question_id, result.content, payload
                )
        skip = execution.card_skip or {}
        if skip.get("question_id"):
            question_id = skip["question_id"]
            try:
                record = await get_path_store().get(execution.path_id)
                active = record.state.active_question if record else None
                # Only the question the card named: another one is not what they declined.
                if active is None or active.question.question_id != question_id:
                    return
                result = await MasterySkipQuestionTool().execute(**private)
            except Exception:
                logger.warning(
                    "Could not drop the declined question %s in turn %s (session %s)",
                    question_id,
                    execution.turn_id,
                    execution.session_id,
                )
                return
            payload = (result.metadata or {}).get("mastery_skip_question")
            if result.success and isinstance(payload, dict) and payload.get("skipped"):
                context.metadata[CARD_SKIP_KEY] = payload
                self._publish_card_step(
                    execution, "mastery_skip_question", question_id, result.content, payload
                )

    def _publish_card_step(
        self,
        execution: _Execution,
        tool: str,
        question_id: str,
        content: str,
        payload: dict[str, Any],
    ) -> None:
        """One complete tool step, as if the tutor had called *tool* first."""
        call_id = f"{tool}-{execution.turn_id}-{question_id}"
        trace = build_trace_metadata(
            call_id=call_id,
            phase="grading",
            label=tool,
            call_kind="tool_call",
            trace_id=call_id,
            tool_name=tool,
            tool_call_id=call_id,
        )
        self._publish(
            execution,
            StreamEvent(
                type=StreamEventType.TOOL_CALL,
                source="learning_path",
                stage="grading",
                content=tool,
                metadata={
                    **trace,
                    "trace_kind": "tool_call",
                    "args": {"question_id": question_id},
                    "assistant_content_offset": 0,
                },
            ),
        )
        self._publish(
            execution,
            StreamEvent(
                type=StreamEventType.TOOL_RESULT,
                source="learning_path",
                stage="grading",
                content=content,
                metadata={
                    **trace,
                    "tool": tool,
                    "trace_kind": "tool_result",
                    "success": True,
                    "tool_metadata": {tool: payload},
                },
            ),
        )

    @staticmethod
    async def _put_attachments(
        execution: _Execution, context: UnifiedContext, binding: str | None
    ) -> None:
        """Give the turn what is attached on its branch of the conversation."""
        earlier: list[dict[str, Any]] = []
        if execution.parent_id is not None:
            earlier = await execution.store.get_branch_attachments(
                execution.session_id, execution.parent_id
            )
        records = [*_records(earlier), *execution.attachments]
        path_sources, path_texts = await _path_sources(execution)
        if not records and not path_sources:
            return
        shelf = AttachmentShelf(
            execution.attachment_store, records, path_sources=path_sources, texts=path_texts
        )
        context.runtime.attachments = shelf
        context.source_manifest = shelf.manifest()
        text = await shelf.question_text(execution.attachments)
        if text:
            context.user_message = f"{context.user_message}\n\n{text}"
        shown: set[str] = set()
        if context.runtime.model_history:
            context.runtime.model_history, shown = await shelf.take_out_images(
                context.runtime.model_history, anthropic=is_anthropic_binding(binding)
            )
        context.attachments = await shelf.images(execution.attachments, shown)

    @staticmethod
    async def _put_knowledge(execution: _Execution, context: UnifiedContext, llm_config) -> None:
        """Give the turn the knowledge bases its conversation, or its learning path, searches."""
        from masterly.multi_user.context import get_current_user
        from masterly.services.knowledge.chat import load_knowledge, path_bases
        from masterly.services.knowledge.processing import store_for
        from masterly.services.llm.capabilities import supports_vision

        wanted, only = execution.knowledge_bases or [], {}
        if execution.path_id:
            record = await _read_path(execution)
            wanted, only = path_bases(record.state.sources) if record else ([], {})
        if not wanted:
            return
        store = store_for(get_current_user())
        bases = [base for base_id in wanted if (base := await store.get_base(base_id)) is not None]
        binding = getattr(llm_config, "binding", None) or ""
        knowledge = await load_knowledge(
            store,
            bases,
            vision=supports_vision(binding, getattr(llm_config, "model", None)),
            anthropic=is_anthropic_binding(binding),
            for_path=bool(execution.path_id),
            only=only,
        )
        if knowledge is not None:
            context.runtime.knowledge = knowledge
            context.knowledge_manifest = knowledge.inventory()

    async def _wait_for_reply(self, execution: _Execution) -> dict[str, Any]:
        """Hold the turn until the learner answers, or stops it."""
        # Ready before the card can be answered from anywhere.
        reply = execution.reply = asyncio.get_running_loop().create_future()
        try:
            await execution.store.transition_turn(
                execution.turn_id, "waiting_input", expected_status="running"
            )
            answer = await reply
        finally:
            execution.reply = None
        await execution.store.transition_turn(
            execution.turn_id, "running", expected_status="waiting_input"
        )
        return answer

    async def _finish(
        self,
        execution: _Execution,
        context: UnifiedContext,
        answer: _Answer,
        outcome: _Outcome,
        usage: dict[str, Any],
    ) -> None:
        """Save the answer, settle the turn, then announce it."""
        store = execution.store
        text = answer.text
        answer_id: int | None = None
        try:
            # A turn that ended on a question card says what it says on the card.
            if text.strip() or (outcome.status == "completed" and posted_a_card(context)):
                answer_id = await store.add_message(
                    execution.session_id,
                    "assistant",
                    text,
                    capability=execution.capability,
                    metadata=self._answer_metadata(context, execution.model.name),
                    parent_message_id=execution.question_id,
                )
                await store.link_turn_message(execution.turn_id, answer_id)
            elif outcome.status == "completed":
                outcome.status = "failed"
                outcome.error = "The model returned an empty answer."
                outcome.failure_code = "empty_answer"
                outcome.retryable = True
        except Exception as exc:
            logger.exception("Could not save the answer of turn %s", execution.turn_id)
            outcome.status, outcome.error = "failed", str(exc)
            outcome.failure_code, outcome.retryable = INTERNAL_ERROR, True

        failure = {
            key: value
            for key, value in (
                ("error_code", outcome.failure_code),
                ("retryable", outcome.retryable),
            )
            if value
        }
        if outcome.status == "failed":
            self._publish(
                execution,
                StreamEvent(
                    type=StreamEventType.ERROR,
                    source="turn_runtime",
                    content=outcome.error,
                    metadata={"turn_terminal": True, "status": "failed", **failure},
                ),
            )
        done = StreamEvent(
            type=StreamEventType.DONE,
            source="turn_runtime",
            metadata={
                "status": outcome.status,
                **failure,
                "user_message_id": execution.question_id,
                **({"assistant_message_id": answer_id} if answer_id else {}),
                **({"usage_summary": usage} if usage else {}),
                **({"model": execution.model.name} if execution.model.name else {}),
            },
        )
        # Stored first, sent last: whoever sees ``done`` can read it all back.
        payload = self._number(execution, done)
        try:
            await self._flush(execution)
        except Exception:
            logger.exception("Could not store the events of turn %s", execution.turn_id)
        await store.transition_turn(
            execution.turn_id,
            outcome.status,
            error=outcome.error,
            failure_code=outcome.failure_code,
            retryable=outcome.retryable,
        )
        self._send(execution, payload)
        if not execution.shutting_down:
            await self._name_session(execution, text if outcome.status == "completed" else "")

    @staticmethod
    def _answer_metadata(context: UnifiedContext, model: str) -> dict[str, Any] | None:
        """The answer's sources and model, and what the next turn replays to it.

        Only the first two are ever sent to the browser.
        """
        state = normalize_provider_response_state(context.runtime.provider_response_state)
        metadata: dict[str, Any] = {}
        if state:
            metadata["provider_response_state"] = state
        if turn := context.runtime.model_turn:
            shelf = context.runtime.attachments
            metadata["model_turn"] = shelf.put_away_images(turn) if shelf else turn
        if sources := context.runtime.citations.found:
            metadata["sources"] = sources
        if model:
            metadata["model"] = model
        return metadata or None

    async def _name_session(self, execution: _Execution, answer: str) -> None:
        """Title a conversation that still has none, after its first turn.

        Without a finished answer the question itself serves, so a stopped or
        failed start can still be told apart in the list.
        """
        try:
            session = await execution.store.get_session(execution.session_id)
            if session is None or session["title"] != DEFAULT_TITLE:
                return
            title = (
                await generate_title(execution.question, answer)
                if answer
                else fallback_title(execution.question)
            )
            if not title or not await execution.store.update_session_title(
                execution.session_id, title
            ):
                return
            self._publish(
                execution,
                StreamEvent(
                    type=StreamEventType.SESSION_META,
                    source="turn_runtime",
                    content=title,
                    metadata={"title": title, "session_id": execution.session_id},
                ),
            )
            await self._flush(execution)
        except Exception:
            logger.warning("Naming session %s failed", execution.session_id, exc_info=True)

    # --- events -------------------------------------------------------------

    @staticmethod
    def _number(execution: _Execution, event: StreamEvent) -> dict[str, Any]:
        event.session_id = execution.session_id
        event.turn_id = execution.turn_id
        event.seq = len(execution.events) + 1
        payload = event.to_dict()
        execution.events.append(payload)
        return payload

    @staticmethod
    def _send(execution: _Execution, payload: dict[str, Any]) -> None:
        for queue in execution.subscribers:
            queue.put_nowait(payload)

    def _publish(self, execution: _Execution, event: StreamEvent) -> None:
        self._send(execution, self._number(execution, event))

    async def _flush(self, execution: _Execution) -> None:
        async with execution.flush_lock:
            pending = execution.events[execution.persisted :]
            if pending:
                await execution.store.append_events(execution.turn_id, pending)
                execution.persisted += len(pending)

    async def _flush_periodically(self, execution: _Execution) -> None:
        while True:
            await asyncio.sleep(_FLUSH_SECONDS)
            try:
                # Shielded: cancelling this loop must not cut a write in half.
                await asyncio.shield(self._track(self._flush(execution)))
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Storing events of turn %s failed", execution.turn_id, exc_info=True)

    def _track(self, coroutine: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coroutine)
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return task

    async def subscribe_turn(
        self, turn_id: str, after_seq: int = 0
    ) -> AsyncIterator[dict[str, Any]]:
        """The turn's events after ``after_seq``, until it has nothing more to send.

        Always ends with a ``done``: one is made from the stored turn when the
        original never got written, e.g. after a crash.
        """
        store = get_session_store()
        turn = await store.get_turn(turn_id)
        if turn is None:
            raise TurnRejected("turn_not_found", "Turn not found.")
        last_seq = after_seq
        done = False

        execution = self._executions.get(turn_id)
        if execution is not None:
            # No await between reading the list and joining it: nothing is missed
            # and nothing arrives twice.
            queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
            backlog = [event for event in execution.events if event["seq"] > last_seq]
            execution.subscribers.append(queue)
            try:
                for event in backlog:
                    done = done or event["type"] == "done"
                    last_seq = event["seq"]
                    yield event
                while (event := await queue.get()) is not None:
                    if event["seq"] <= last_seq:
                        continue
                    done = done or event["type"] == "done"
                    last_seq = event["seq"]
                    yield event
            finally:
                if queue in execution.subscribers:
                    execution.subscribers.remove(queue)

        # Not running here: read what is stored, and keep reading while another
        # process may still be writing it.
        while True:
            turn = await store.get_turn(turn_id)
            for event in await store.get_events(turn_id, after_seq=last_seq):
                done = done or event["type"] == "done"
                last_seq = event["seq"]
                yield event
            if turn is None or turn["status"] not in ACTIVE_TURN_STATUSES:
                break
            await asyncio.sleep(_POLL_SECONDS)
        if not done:
            yield self._made_up_done(turn_id, turn, last_seq + 1)

    @staticmethod
    def _made_up_done(turn_id: str, turn: dict[str, Any] | None, seq: int) -> dict[str, Any]:
        turn = turn or {}
        return {
            "type": "done",
            "source": "turn_runtime",
            "stage": "",
            "content": "",
            "metadata": {
                "status": turn.get("status") or "failed",
                "synthesized": True,
                "error": turn.get("error") or "",
                "error_code": turn.get("failure_code") or "",
                "retryable": bool(turn.get("retryable")),
                **(
                    {"assistant_message_id": turn["assistant_message_id"]}
                    if turn.get("assistant_message_id")
                    else {}
                ),
            },
            "session_id": turn.get("session_id") or "",
            "turn_id": turn_id,
            "seq": seq,
            "timestamp": time.time(),
        }

    # --- stopping -----------------------------------------------------------

    async def active_turn(self, session_id: str) -> dict[str, Any] | None:
        return await get_session_store().get_active_turn(session_id)

    async def cancel_turn(self, turn_id: str) -> bool:
        """Stop a turn, keeping what it has answered so far."""
        store = get_session_store()
        turn = await store.get_turn(turn_id)
        if turn is None or turn["status"] not in ACTIVE_TURN_STATUSES:
            return False
        execution = self._executions.get(turn_id)
        if execution is None:
            # Nothing runs it any more; free the conversation.
            return await store.transition_turn(turn_id, "cancelled")
        execution.stop()
        return True

    async def stop_turns(self, turn_ids: list[str], timeout: float = 8.0) -> None:
        """Stop the turns this process runs among *turn_ids* and wait, at most
        *timeout* seconds, for what they produced to be saved."""
        executions = [self._executions[turn_id] for turn_id in turn_ids if turn_id in self._executions]
        for execution in executions:
            execution.stop()
        tasks = [execution.task for execution in executions if execution.task is not None]
        if tasks:
            await asyncio.wait(tasks, timeout=timeout)

    async def submit_reply(
        self, turn_id: str, *, text: str = "", answers: list[dict[str, str]] | None = None
    ) -> bool:
        """Answer the card a turn waits on; false when it waits for none (any more)."""
        if await get_session_store().get_turn(turn_id) is None:
            return False
        execution = self._executions.get(turn_id)
        reply = execution.reply if execution is not None else None
        if reply is None or reply.done():
            return False
        reply.set_result({"text": text, "answers": answers or []})
        return True

    async def close(self, timeout: float = 8.0) -> None:
        """Stop every turn and wait for what they produced to be saved."""
        self._accepting = False
        executions = list(self._executions.values())
        for execution in executions:
            execution.shutting_down = True
            execution.stop()
        tasks = [execution.task for execution in executions if execution.task is not None]
        if tasks:
            await asyncio.wait(tasks, timeout=timeout)


_runtime: TurnRuntime | None = None


def get_turn_runtime() -> TurnRuntime:
    global _runtime
    if _runtime is None:
        _runtime = TurnRuntime()
    return _runtime


async def close_turn_runtime() -> None:
    global _runtime
    if _runtime is not None:
        await _runtime.close()
    _runtime = None



async def _open_note(note: dict[str, Any] | None) -> Any:
    """The learner's note the question was asked beside, if it is still theirs."""
    if not note or not note.get("id"):
        return None
    from masterly.multi_user.context import get_current_user
    from masterly.services.notes.chat import open_note

    return await open_note(get_current_user().id, str(note["id"]), note.get("selection"))


def _selection_metadata(note: Any) -> dict[str, Any]:
    """What the question shows of the lines it was asked about."""
    if note is None or note.selection is None:
        return {}
    return {"note_selection": {"note_id": note.id, "name": note.name, "lines": note.selection.lines}}

__all__ = ["TurnRejected", "TurnRuntime", "close_turn_runtime", "get_turn_runtime"]
