"""A turn of studying: settle what the learner did, speak, and put the next question.

The question is written while the tutor is still speaking, so it is usually there
when the text ends. What was graded is saved before a word is said, and a turn that
breaks off afterwards goes on from there.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any
import uuid

from masterly.agents.study.pipeline import BRIEF_KEY, SOURCES_KEY, StudyPipeline
from masterly.core.capability_protocol import CapabilityManifest, TurnCapability
from masterly.core.context import UnifiedContext
from masterly.core.stream import StreamEvent, StreamEventType
from masterly.core.trace import build_trace_metadata
from masterly.runtime.stream_bus import StreamBus
from masterly.services.llm.structured import NoAnswer
from masterly.services.study.flow import Step, StudyError, StudyFlow
from masterly.services.study.materials import shown
from masterly.services.study.questions import write_question
from masterly.services.study.store import StudyQuestion, StudyStore

logger = logging.getLogger(__name__)

CAPABILITY = "study"
PATH_KEY = "study_path_id"
# What the learner did ({"action": ...}); absent for a message typed freely.
ACTION_KEY = "study_action"
# What the conversation is in the middle of, read before the turn and kept after it.
STATE_KEY = "study_state"
#: Set once a verdict or a question card went out: the turn may end without text.
SHOWED_KEY = "study_showed"

GRADE_STEP, QUESTION_STEP = "study_grade", "study_question"
# Questions of a part's end written at a time.
TOGETHER = 4


class StudyCapability(TurnCapability):
    manifest = CapabilityManifest(
        name=CAPABILITY,
        description="Studying a learning path: teach, ask, grade and review, step by step.",
        stages=["grading", "responding", "asking"],
    )

    async def run(self, context: UnifiedContext, stream: StreamBus) -> None:
        from masterly.multi_user.context import get_current_user

        user = get_current_user()
        store = StudyStore(user.id)
        path = await store.load(str(context.metadata.get(PATH_KEY) or ""))
        if path is None:
            raise StudyError("path_not_found")
        flow = StudyFlow(
            store, path, context.metadata.get(STATE_KEY), account_language=user.language
        )
        action = context.metadata.get(ACTION_KEY)
        async with _Row(stream, GRADE_STEP) if _grades(action) else _Nothing():
            try:
                await flow.settle(action, context.user_message)
            except NoAnswer as exc:
                raise AnswerNotGraded() from exc
        for verdict in flow.grades:
            await _show(stream, GRADE_STEP, verdict["question_id"], verdict)
            context.metadata[SHOWED_KEY] = True
        step = flow.plan()
        await flow.save()
        context.metadata[STATE_KEY] = flow.state
        logger.info("Study step %s (path %s)", step.kind, path.id)

        writing = asyncio.create_task(self._write(flow, step)) if step.asks else None
        try:
            await self._speak(context, stream, flow, step)
            if writing is not None:
                async with _Row(stream, QUESTION_STEP):
                    questions = await writing
                question = flow.posed(step, questions)
                await flow.save()
            else:
                question = step.card
        except NoAnswer as exc:
            raise QuestionNotWritten() from exc
        finally:
            if writing is not None and not writing.done():
                writing.cancel()
        if question is not None:
            await _show(stream, QUESTION_STEP, question.id, flow.card(step, question))
            context.metadata[SHOWED_KEY] = True
        context.metadata[STATE_KEY] = flow.state

    @staticmethod
    async def _write(flow: StudyFlow, step: Step) -> list[StudyQuestion]:
        gate = asyncio.Semaphore(TOGETHER)

        async def one(ask) -> StudyQuestion:
            async with gate:
                part = flow.path.part(ask.concept.part_id)
                return await write_question(
                    ask,
                    await flow.sources(ask.concept),
                    flow.language,
                    objective=part.objective if part else "",
                )

        return list(await asyncio.gather(*(one(ask) for ask in step.asks)))

    @staticmethod
    async def _speak(context: UnifiedContext, stream: StreamBus, flow: StudyFlow, step: Step) -> None:
        notes = [*flow.notes]
        if not step.brief and not notes:
            return
        if not step.brief:
            notes.append(
                "Say only what is above, in one or two sentences: a question card follows by itself."
            )
        context.metadata[BRIEF_KEY] = "\n\n".join([*notes, step.brief]).strip()
        if step.concept is not None:
            sources = await flow.sources(step.concept)
            context.metadata[SOURCES_KEY] = (
                f'What the documents say about "{step.concept.name}":\n\n{shown(sources)}'
                if sources
                else f'No document of the path teaches "{step.concept.name}": say so when you teach it.'
            )
        if not step.free:
            context.enabled_tools = []
            # The buttons are in the language of the page, the lesson in that of the path.
            context.metadata["reply_language_fixed"] = True
        await StudyPipeline(
            language=flow.language, event_source=CAPABILITY, emit_result=False
        ).run(context, stream)


class AnswerNotGraded(RuntimeError):
    """The model did not grade; the answer is kept and sending it again tries again."""

    error_code = "answer_not_graded"
    retryable = True

    def __init__(self) -> None:
        super().__init__("The answer could not be graded.")


class QuestionNotWritten(RuntimeError):
    """The model gave no usable question; going on tries again."""

    error_code = "question_not_written"
    retryable = True

    def __init__(self) -> None:
        super().__init__("The question could not be written.")


def _grades(action: Any) -> bool:
    return isinstance(action, dict) and action.get("action") in ("answer", "report", "regrade")


class _Nothing:
    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, *_exc: object) -> None:
        return None


class _Row:
    """A step shown as running while the learner waits for something other than text."""

    def __init__(self, stream: StreamBus, tool: str) -> None:
        self._stream, self._tool = stream, tool
        self._trace = _trace(tool, f"wait-{uuid.uuid4().hex[:12]}")

    async def __aenter__(self) -> None:
        await self._stream.emit(
            StreamEvent(
                type=StreamEventType.TOOL_CALL,
                source=CAPABILITY,
                content=self._tool,
                metadata={**self._trace, "trace_kind": "tool_call", "args": {}},
            )
        )

    async def __aexit__(self, kind: object, *_exc: object) -> None:
        await self._stream.emit(
            StreamEvent(
                type=StreamEventType.TOOL_RESULT,
                source=CAPABILITY,
                metadata={**self._trace, "trace_kind": "tool_result", "success": kind is None},
            )
        )


def _trace(tool: str, key: str) -> dict[str, Any]:
    return build_trace_metadata(
        call_id=key,
        phase="studying",
        label=tool,
        call_kind="tool_call",
        trace_id=key,
        tool_name=tool,
        tool_call_id=key,
    )


async def _show(stream: StreamBus, tool: str, question_id: str, payload: dict[str, Any]) -> None:
    """A verdict or a question card, as one finished step of the turn."""
    trace = _trace(tool, f"{tool}-{question_id}-{uuid.uuid4().hex[:8]}")
    await stream.emit(
        StreamEvent(
            type=StreamEventType.TOOL_CALL,
            source=CAPABILITY,
            content=tool,
            metadata={**trace, "trace_kind": "tool_call", "args": {"question_id": question_id}},
        )
    )
    await stream.emit(
        StreamEvent(
            type=StreamEventType.TOOL_RESULT,
            source=CAPABILITY,
            metadata={
                **trace,
                "trace_kind": "tool_result",
                "success": True,
                "tool_metadata": {tool: payload},
            },
        )
    )


__all__ = [
    "ACTION_KEY",
    "CAPABILITY",
    "PATH_KEY",
    "SHOWED_KEY",
    "STATE_KEY",
    "StudyCapability",
]
