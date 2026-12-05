"""The learning path's hooks on the answer loop.

Active when a turn belongs to a path's conversation. It adds the tutor's tools to
what a chat turn would have and gives them the server-owned arguments: which
path, which mode, which conversation and turn. It also keeps the question
protocol: posing a question ends the turn on its card, a reply that promises a
question without posing one is sent back, and what the turn settled on a card
before it started is told to the tutor first.
"""

from __future__ import annotations

from collections.abc import Callable
import re
from typing import Any

from masterly.capabilities.learning_path.tools import TUTOR_TOOL_NAMES
from masterly.capabilities.protocol import PromptBlock
from masterly.core.context import UnifiedContext

PATH_KEY = "learning_path_id"
MODE_KEY = "learning_mode"
#: This turn's question protocol state.
TURN_STATE_KEY = "learning_path_turn"
#: Set when the tutor switched mode during the turn.
MODE_CHANGED_KEY = "learning_mode_changed"
#: Set by the turn runtime: the verdict on a card answer, and a declined card.
CARD_GRADE_KEY = "question_card_grade"
CARD_SKIP_KEY = "question_card_skip"

# A rendered option list: "A. …", "- **B)** …".
_PLAIN_CHOICE_OPTION_RE = re.compile(
    r"^(?:[-*+]\s*)?(?:\*\*)?([A-D])(?:\*\*)?\s*[.):-]\s*(\S.*)$", re.IGNORECASE
)
_PLAIN_QUIZ_PROMPT_RE = re.compile(
    r"\b(?:which|choose|select|answer)\b|\b(?:chọn|đáp án|câu nào|phương án nào|trả lời)\b",
    re.IGNORECASE,
)
# A reply announcing a question; read on its tail only, where an announcement lands.
_QUESTION_PROMISE_RE = re.compile(
    r"\bhere(?:’s| is|'s) (?:a|the|this) question\b|"
    r"\btry (?:this|the following|a|another) (?:question|one)\b|"
    r"\blet(?:’s|'s) (?:see|test|check) (?:if|whether|how|what) you\b|"
    r"\b(?:thử|làm|trả lời) (?:câu|bài) (?:này|sau|dưới đây)\b|"
    r"\bcâu hỏi (?:sau|dưới đây|tiếp theo)\b|"
    r"\b(?:thử|làm) thêm một (?:câu|bài)\b|"
    r"\b(?:kiểm tra|xem) (?:xem )?(?:bạn|em) (?:đã )?(?:hiểu|nắm|nhớ|biết)\b",
    re.IGNORECASE,
)
_PROMISE_TAIL_CHARS = 160
# A reply stopping on a colon promised what was meant to follow it.
_DANGLING_LEAD_IN_CHARS = frozenset(":")
# An instruction to pick from choices nobody can see.
_UNPOSTED_CHOICE_LEAD_IN_RE = re.compile(
    r"\b(?:three|four|\d+) (?:choices|options)[,:;\s]+(?:choose|pick|select) one[.!?]?\s*$|"
    r"\b(?:ba|bốn|năm|\d+) (?:lựa chọn|phương án|đáp án)[,:;\s]+"
    r"(?:hãy )?chọn một[^.!?\n]*[.!?]?\s*$",
    re.IGNORECASE,
)
# A claim that a card was put up: both a card or question and a delivery verb.
_CARD_DELIVERY_RE = re.compile(
    r"\bI(?:['’]ve| have)? (?:just |now )?(?:posted|reopened|displayed) "
    r"(?:the|a|this) (?:(?:question|quiz|answer) )?card\b|"
    r"\b(?:the|this) (?:(?:question|quiz|answer) )?card "
    r"(?:is|has been) (?:ready|posted|displayed|reopened|below)\b|"
    r"\b(?:thẻ|câu hỏi)[^.!?\n,;]{0,24}\b(?:ở|nằm|bên) (?:ngay )?(?:dưới|bên dưới)\b|"
    r"\b(?:đã|vừa) (?:đưa|gửi|đặt|hiện|mở lại) (?:thẻ|câu hỏi)\b",
    re.IGNORECASE,
)
_NON_DELIVERY_CLAUSE_RE = re.compile(
    r"[?]|\b(?:not|never|if|earlier|previously|yesterday)\b|"
    r"\b(?:không|chưa|nếu|lúc nãy|trước đó|hôm qua)\b",
    re.IGNORECASE,
)
_QUOTED_CARD_TEXT_RE = re.compile(
    r"```.*?```|~~~.*?~~~|`[^`\n]*`|“[^”]*”|\"[^\"\n]*\"|^\s*>[^\n]*",
    re.DOTALL | re.MULTILINE,
)
_CONDITIONAL_DELIVERY_RE = re.compile(r"^\s*(?:if|when|after|nếu|khi|sau khi)\b", re.IGNORECASE)


def _claims_card_delivery(text: str) -> bool:
    """A claim that a card is up, outside quotes and conditions."""
    prose = _QUOTED_CARD_TEXT_RE.sub(" ", text)
    for sentence in re.split(r"\n|(?<=[.!?])\s+", prose):
        if _CONDITIONAL_DELIVERY_RE.search(sentence):
            continue
        for clause in re.split(r"[,;]", sentence):
            if _CARD_DELIVERY_RE.search(clause) and not _NON_DELIVERY_CLAUSE_RE.search(clause):
                return True
    return False


def _looks_like_plain_choice_quiz(text: str) -> bool:
    """A question with at least three labelled options written out as text."""
    labels: set[str] = set()
    prompt_lines: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        match = _PLAIN_CHOICE_OPTION_RE.match(line)
        if match:
            labels.add(match.group(1).upper())
        else:
            prompt_lines.append(line)
    return len(labels) >= 3 and any(_PLAIN_QUIZ_PROMPT_RE.search(line) for line in prompt_lines)


def _announces_an_unposed_question(text: str) -> bool:
    body = (text or "").strip()
    if not body:
        return False
    if body[-1] in _DANGLING_LEAD_IN_CHARS:
        return True
    return bool(_QUESTION_PROMISE_RE.search(body[-_PROMISE_TAIL_CHARS:]))


def turn_state(context: UnifiedContext) -> dict[str, Any]:
    state = context.metadata.get(TURN_STATE_KEY)
    if not isinstance(state, dict):
        state = context.metadata[TURN_STATE_KEY] = {}
    return state


def posted_a_card(context: UnifiedContext) -> bool:
    """Whether this turn put a question card in front of the learner."""
    return bool(turn_state(context).get("card_ever_posted"))


def _turn_has_graded(context: UnifiedContext) -> bool:
    """A verdict this turn, by the tutor or on a card answer before the turn began.

    Going over the options one by one after a verdict is the point of the turn,
    not a question written out as text.
    """
    return bool(turn_state(context).get("quiz_graded") or context.metadata.get(CARD_GRADE_KEY))


def _card_end_marker(context: UnifiedContext) -> Callable[[], None]:
    """What ``mastery_quiz`` calls once its card is up."""

    def mark() -> None:
        state = turn_state(context)
        state["card_posted"] = True
        state["card_ever_posted"] = True

    return mark


def _mode_binder(context: UnifiedContext) -> Callable[[str], None]:
    """What ``mastery_mode`` calls to put the rest of the turn in another mode."""

    def bind(mode: str) -> None:
        context.metadata[MODE_KEY] = mode
        context.metadata[MODE_CHANGED_KEY] = True

    return bind


class LearningPathLoop:
    name = "learning_path"
    owned_tools = TUTOR_TOOL_NAMES
    # Bound and run before the other calls of its round, so they see the new mode.
    rebinding_tools = ("mastery_mode",)

    def is_active(self, context: UnifiedContext) -> bool:
        return bool(context.metadata.get(PATH_KEY))

    def system_block(
        self, context: UnifiedContext, *, language: str, prompts: dict[str, Any]
    ) -> PromptBlock | None:
        # The tutor's protocol is the foundation of its own prompt pack.
        return None

    def augment_kwargs(
        self, tool_name: str, kwargs: dict[str, Any], context: UnifiedContext
    ) -> dict[str, Any]:
        if not self.is_active(context) or tool_name not in TUTOR_TOOL_NAMES:
            return kwargs
        updated = {
            **kwargs,
            "_path_id": str(context.metadata.get(PATH_KEY) or ""),
            "_learning_mode": context.metadata.get(MODE_KEY),
            "_session_id": str(context.session_id or ""),
            "_turn_id": str(context.runtime.turn_id or ""),
            # Where the path's materials are read, by the id the model knows them by,
            # and the knowledge bases among them.
            "_attachments": context.runtime.attachments,
            "_knowledge": context.runtime.knowledge,
        }
        state = turn_state(context)
        if tool_name == "mastery_quiz":
            state["quiz_requested"] = True
            state["quiz_awaiting_grade"] = True
            updated["_end_turn_on_card"] = _card_end_marker(context)
        elif tool_name == "mastery_grade":
            state["quiz_awaiting_grade"] = False
            state["quiz_graded"] = True
        elif tool_name == "mastery_mode":
            updated["_bind_active_mode"] = _mode_binder(context)
        return updated

    def finish_instruction(self, context: UnifiedContext, final_text: str) -> str | None:
        """Send back a finish that leaves the learner with nothing to answer.

        A question asked for this turn must have reached its card. Otherwise a
        reply that announces a question, claims a card is up or writes a choice
        question out as text is sent back once. A question still open from an
        earlier turn is not one: it is already on its card.
        """
        if not self.is_active(context):
            return None
        state = turn_state(context)
        if state.get("quiz_requested") and not state.get("card_ever_posted"):
            return (
                "This turn selected mastery_quiz, but no question card was successfully "
                "posted. Inspect the tool error and retry mastery_quiz with corrected "
                "arguments. A prose reply or a grading call cannot complete the selected "
                "question delivery. If delivery remains unsuccessful, this turn must "
                "fail rather than report successful completion."
            )
        if not state.get("card_ever_posted") and (
            _announces_an_unposed_question(final_text)
            or _claims_card_delivery(final_text)
            or (
                not state.get("quiz_awaiting_grade")
                and _UNPOSTED_CHOICE_LEAD_IN_RE.search(final_text)
            )
        ):
            return (
                "That reply announced a question but never posed one, so the "
                "learner is looking at a promise and an empty space. Write the "
                "lead-in and call mastery_quiz in the SAME round — the call is "
                "what puts the question on their card, and it ends the turn. If "
                "you did not mean to quiz them yet, say what you meant to say "
                "without announcing a question."
            )
        if _turn_has_graded(context) or not _looks_like_plain_choice_quiz(final_text):
            return None
        if state.get("quiz_awaiting_grade"):
            return (
                "That question is already on the learner's answer card — do not "
                "write it out again in prose. Either end the turn on what you "
                "have taught and let their answer arrive as the next message, or "
                "call mastery_grade with the answer they already gave you (the "
                "engine grades the question it is holding open)."
            )
        return (
            "The previous reply posed a mastery assessment as plain text. Do not "
            "write the question or its choices in prose: call mastery_quiz "
            "instead — that one call registers the expected answer and puts the "
            "question on its own answer card, and the turn stops there for the "
            "learner to answer."
        )

    def final_text_override(self, context: UnifiedContext, final_text: str) -> str | None:
        """End the turn on the card once a question is posed.

        Answering the card is the next message, like typing one, so the learner
        may also ask something else or come back later. The prose written
        before the question is already the answer; nothing is added.
        """
        if not self.is_active(context):
            return None
        state = turn_state(context)
        if not state.get("card_posted") or final_text.strip():
            return None
        state["card_posted"] = False
        return ""

    def pre_loop_seed(self, context: UnifiedContext) -> str:
        """What this turn already settled on the open card, stated as fact."""
        if not self.is_active(context):
            return ""
        return "\n\n".join(part for part in (_skip_seed(context), _grade_seed(context)) if part)


def _skip_seed(context: UnifiedContext) -> str:
    skip = context.metadata.get(CARD_SKIP_KEY)
    if not isinstance(skip, dict) or not skip.get("skipped"):
        return ""
    return (
        "[Learning path] The learner declined the open question and the engine has "
        "already dropped it — do not call mastery_skip_question, and do not "
        "pose that same question again. Nothing was graded and no mastery "
        "credit was given, so the objective's gate is exactly where it was. "
        "Answer whatever they asked, then continue the objective from "
        "mastery_status.next — with a different question when you are ready "
        "to ask one."
    )


def _grade_seed(context: UnifiedContext) -> str:
    grade = context.metadata.get(CARD_GRADE_KEY)
    if not isinstance(grade, dict) or not grade:
        return ""
    result = grade.get("result") if isinstance(grade.get("result"), dict) else {}
    verdict = "correct" if grade.get("is_correct") else "incorrect"
    learner_answer = str(result.get("learner_answer") or "").strip()
    lines = [
        "[Learning path] The learner answered the open question on its card and the "
        f"engine has already graded it: {verdict}"
        + (f' (they answered "{learner_answer}")' if learner_answer else "")
        + ".",
        "Their card already shows the verdict, the correct option and the "
        "explanation the question was registered with, so do not restate the "
        "answer key and do not call mastery_grade for it again.",
    ]
    if grade.get("mastered"):
        lines.append(
            "This cleared the objective's gate. Say what the attempt showed, "
            "then continue with mastery_status.next."
        )
    else:
        lines.append(
            "The gate is not cleared yet. Say what the attempt showed, teach "
            "the gap if there is one, and pose the next question with "
            "mastery_quiz when you are ready — that call ends the turn, so "
            "put it last."
        )
    return "\n".join(lines)


__all__ = [
    "CARD_GRADE_KEY",
    "CARD_SKIP_KEY",
    "MODE_CHANGED_KEY",
    "MODE_KEY",
    "PATH_KEY",
    "LearningPathLoop",
    "posted_a_card",
]
