"""Turn assembly for the exploring-loop agent.

This is the loop's *host*: it owns everything :class:`~masterly.agents.loop.agent_loop.AgentLoop`
needs to run a turn — the LLM client, the round and token budgets, the tool
surface, the message list, tool dispatch and kwargs injection, the capability
hooks — and none of what makes a turn a *chat* turn.

What a specific loop owns is stated as three class attributes
(:attr:`~AgenticLoopPipeline.prompt_module`, :attr:`~AgenticLoopPipeline.prompt_agent`,
:attr:`~AgenticLoopPipeline.prompt_assembler_class`): which prompt pack to load
and how to assemble it into a system prompt. Chat is the default profile; a loop
with its own protocol subclasses and swaps the profile instead of adding a
correction block on top of chat's.
"""

from __future__ import annotations

import logging
from typing import Any

from masterly.agents.loop.agent_loop import AgentLoop
from masterly.agents.loop.context_budget import LLMRequestSnapshot, build_context_budget
from masterly.agents.loop.prompt_blocks import LoopPromptAssembler
from masterly.capabilities import (
    LoopExtension,
    PromptBlock,
    active_loop_capabilities,
    capability_tool_names,
)
from masterly.core.context import UnifiedContext
from masterly.core.tool_protocol import ToolLookup
from masterly.core.trace import build_trace_metadata, merge_trace_metadata, new_call_id
from masterly.runtime.agentic import (
    DispatchOutcome,
    LLMClientConfig,
    UsageTracker,
    build_completion_kwargs,
    build_openai_client,
    can_use_native_tool_calling,
    dispatch_tool_calls,
)
from masterly.runtime.agentic.tool_dispatch import (
    MAX_PARALLEL_TOOL_CALLS,
    tool_error_message_factory,
)
from masterly.runtime.registry.tool_registry import get_tool_registry
from masterly.tools.knowledge import KNOWLEDGE_SEARCH, KNOWLEDGE_TOOLS
from masterly.tools.notes import NOTE_EDIT
from masterly.tools.read_attachment import READ_ATTACHMENT
from masterly.tools.web_search import CITING_TOOLS
from masterly.runtime.stream_bus import StreamBus
from masterly.services.config import get_chat_params
from masterly.services.llm import get_llm_config, prepare_multimodal_messages
from masterly.services.llm.context_window import resolve_effective_context_window
from masterly.services.prompt import get_prompt_manager, normalize_language
from masterly.services.prompt.lookup import prompt_text as _prompt_text

logger = logging.getLogger(__name__)

# Exploring-loop budget: max LLM rounds in one turn's loop. A round without
# tool calls ends the loop early — that is the normal exit.
DEFAULT_MAX_ROUNDS = 8
# How much of a free-text reply later turns and the page still see.
MAX_REPLY_PREVIEW_CHARS = 4000
CONTEXT_WINDOW_GUARD_RATIO = 0.9
# Provider image token accounting varies by model and resolution. Reserve a
# conservative amount for each image instead of treating source pixels as free.
IMAGE_TOKEN_GUARD_RESERVE = 4096


def _read_int(cfg: Any, *, key: str, default: int) -> int:
    if isinstance(cfg, dict):
        value = cfg.get(key, default)
    else:
        value = default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _normalise_user_reply(raw: Any) -> tuple[str, list[dict[str, str]] | None]:
    if isinstance(raw, str):
        return raw, None
    if isinstance(raw, dict):
        text = str(raw.get("text") or "")
        answers_raw = raw.get("answers")
        if isinstance(answers_raw, list) and answers_raw:
            answers: list[dict[str, str]] = []
            for entry in answers_raw:
                if not isinstance(entry, dict):
                    continue
                qid = str(entry.get("questionId") or entry.get("id") or "").strip()
                if qid:
                    answers.append({"questionId": qid, "text": str(entry.get("text") or "")})
            return text, answers or None
        return text, None
    return str(raw or ""), None


def _format_user_reply_body(
    text: str,
    answers: list[dict[str, str]] | None,
    ask_user_payload: dict[str, Any],
    *,
    prompts: dict[str, Any] | None = None,
) -> str:
    prompt_map = prompts or {}
    empty = _prompt_text(prompt_map, ("empty", "empty_reply"), "(empty reply)")
    skipped = _prompt_text(prompt_map, ("empty", "skipped_reply"), "(skipped)")
    question_fallback = _prompt_text(prompt_map, ("empty", "question_fallback"), "(question)")
    user_answered = _prompt_text(prompt_map, ("empty", "user_answered"), "User answered:")
    if answers:
        prompts_by_id: dict[str, str] = {}
        for q in ask_user_payload.get("questions") or []:
            if isinstance(q, dict):
                qid = str(q.get("id") or "")
                prompts_by_id[qid] = str(q.get("prompt") or qid)
        lines = [user_answered]
        for entry in answers:
            qid = entry.get("questionId", "")
            prompt = prompts_by_id.get(qid) or qid or question_fallback
            value = (entry.get("text") or "").strip() or skipped
            lines.append(f"- {prompt}\n  -> {value}")
        return "\n".join(lines)
    flat = (text or "").strip() or empty
    return f"{user_answered} {flat}"


def _merge_prompt_packs(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Overlay *override* onto *base*, one nesting level at a time.

    Recursive because a pack's sections are dicts (``loop``, ``notices``): a
    loop that restates ``loop.system`` must not thereby drop ``loop.user`` and
    every notice its engine still emits.
    """
    merged = dict(base)
    for key, value in override.items():
        current = merged.get(key)
        if isinstance(current, dict) and isinstance(value, dict):
            merged[key] = _merge_prompt_packs(current, value)
        else:
            merged[key] = value
    return merged


def _flatten_ask_user_summary(ask_user_payload: dict[str, Any]) -> str:
    questions = ask_user_payload.get("questions") or []
    if isinstance(questions, list) and questions:
        prompts = [str(q.get("prompt") or "") for q in questions if isinstance(q, dict)]
        prompts = [p for p in prompts if p]
        if prompts:
            return " | ".join(prompts)
    return str(ask_user_payload.get("question") or "")


class AgenticLoopPipeline:
    """Run one turn as a single exploring agent loop.

    Subclass to build a loop that is not chat: point the three profile
    attributes below at your own prompt pack and assembler. Everything else —
    the tool surface, dispatch, budgets, capability hooks — is inherited as-is.
    """

    #: Prompt pack this loop reads its copy from, resolved by the prompt
    #: manager as ``<module>/<agent>`` per language.
    prompt_module: str = "chat"
    prompt_agent: str = "agentic_chat"
    #: Optional pack loaded *underneath* the one above, key by key. Most of a
    #: pack is engine copy — tool-call labels, retry notices, the snip marker —
    #: which belongs to the loop machinery rather than to any one loop. A
    #: specialised pack states only what makes it that loop and inherits the
    #: rest from here, so a new notice added to the engine reaches every loop
    #: instead of silently falling back to an English default in all but one.
    prompt_base_module: str | None = None
    prompt_base_agent: str | None = None
    #: Assembler that turns the turn's fragments into the system prompt. The
    #: base one describes chat; a loop with its own protocol supplies its own
    #: (see :meth:`LoopPromptAssembler.foundation_blocks`).
    prompt_assembler_class: type[LoopPromptAssembler] = LoopPromptAssembler

    def __init__(
        self,
        language: str = "en",
        *,
        max_rounds: int | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        initial_tool_choice: str | None = None,
        event_source: str = "chat",
        event_stage: str = "responding",
        emit_result: bool = True,
    ) -> None:
        # Prompt resources fall back to English; the requested output language
        # must still reach the assembler's final language directive.
        self.language = normalize_language(language)
        self.llm_config = get_llm_config()
        self.binding = getattr(self.llm_config, "binding", None) or "openai"
        self.model = getattr(self.llm_config, "model", None)
        self.api_key = getattr(self.llm_config, "api_key", None)
        self.base_url = getattr(self.llm_config, "base_url", None)
        self.api_version = getattr(self.llm_config, "api_version", None)
        self.extra_headers = getattr(self.llm_config, "extra_headers", None) or {}
        self.reasoning_effort = getattr(self.llm_config, "reasoning_effort", None)
        self.registry: ToolLookup = get_tool_registry()
        self._usage = UsageTracker(model=self.model)
        # A selected capability may require one specific tool on the first
        # internal loop round. Later rounds return to model-directed selection.
        self.initial_tool_choice = (initial_tool_choice or "").strip() or None
        # The blocks the turn's system prompt was rendered from, kept for the
        # context-budget breakdown (see ``measure_context_budget``).
        self._last_prompt_blocks: list[PromptBlock] = []
        # The loop engine is capability-neutral. Chat keeps these defaults;
        # capabilities such as visualize can reuse the exact loop while owning
        # their stream namespace and final result envelope.
        self.event_source = str(event_source or "chat")
        self.event_stage = str(event_stage or "responding")
        self.emit_result = bool(emit_result)
        self.last_result: dict[str, Any] | None = None

        try:
            chat_cfg = get_chat_params()
        except Exception as exc:
            logger.warning("Failed to load chat params, using defaults: %s", exc)
            chat_cfg = {}
        try:
            self._chat_temperature = float(chat_cfg.get("temperature", 0.2))
        except (TypeError, ValueError):
            self._chat_temperature = 0.2
        self._max_rounds = _read_int(chat_cfg, key="max_rounds", default=DEFAULT_MAX_ROUNDS)
        self._exploring_max_tokens = _read_int(
            chat_cfg.get("exploring"), key="max_tokens", default=1600
        )
        self._respond_max_tokens = _read_int(
            chat_cfg.get("responding"), key="max_tokens", default=8000
        )
        # Per-capability overrides (e.g. deep solve forwards its own round
        # budget / temperature / answer-token cap, read from the solve
        # settings). Chat itself passes none and keeps the chat_cfg values.
        if max_rounds is not None:
            self._max_rounds = max(1, int(max_rounds))
        if temperature is not None:
            self._chat_temperature = float(temperature)
        if max_tokens is not None:
            self._respond_max_tokens = max(256, int(max_tokens))

        self._prompts: dict[str, Any] = self._load_prompt_pack()
        self._prompt_assembler = self.prompt_assembler_class(
            prompts=self._prompts,
            language=self.language,
        )
        self._client_config = LLMClientConfig(
            binding=self.binding,
            model=self.model,
            api_key=self.api_key,
            base_url=self.base_url,
            api_version=self.api_version,
            extra_headers=self.extra_headers or None,
            reasoning_effort=self.reasoning_effort,
            wire_api=getattr(self.llm_config, "wire_api", None) or "auto",
            api_format=getattr(self.llm_config, "api_format", None) or "auto",
        )

    def _load_prompt_pack(self) -> dict[str, Any]:
        """This loop's copy, with :attr:`prompt_base_module` merged underneath."""
        pack = self._read_prompt_pack(self.prompt_module, self.prompt_agent)
        if not self.prompt_base_module or not self.prompt_base_agent:
            return pack
        base = self._read_prompt_pack(self.prompt_base_module, self.prompt_base_agent)
        return _merge_prompt_packs(base, pack)

    def _read_prompt_pack(self, module_name: str, agent_name: str) -> dict[str, Any]:
        try:
            return (
                get_prompt_manager().load_prompts(
                    module_name=module_name,
                    agent_name=agent_name,
                    language=self.language,
                )
                or {}
            )
        except Exception as exc:
            logger.warning("Failed to load %s/%s prompts: %s", module_name, agent_name, exc)
            return {}

    @property
    def usage(self) -> UsageTracker:
        return self._usage

    @property
    def max_rounds(self) -> int:
        return max(1, self._max_rounds)

    def effective_max_rounds(self, context: UnifiedContext) -> int:
        """Round budget for this turn, lifted to satisfy any capability minimum.

        A capability that needs guaranteed loop headroom — the subagent
        capability, which must allow its full consult budget plus a finishing
        round — sets ``context.runtime.min_loop_rounds``; the loop honours
        the larger of that and the configured budget. A generic seam (like
        solve's ``solve_max_replans``) so the loop stays capability-agnostic.
        """
        try:
            floor = int(context.runtime.min_loop_rounds or 0)
        except (TypeError, ValueError):
            floor = 0
        return max(self.max_rounds, floor)

    @property
    def exploring_max_tokens(self) -> int:
        return max(128, self._exploring_max_tokens)

    @property
    def respond_max_tokens(self) -> int:
        return max(256, self._respond_max_tokens)

    @property
    def loop_max_tokens(self) -> int:
        """Single per-round token budget for the merged loop.

        The loop has no separate exploring/respond split, so every round —
        including the round that writes the final answer — uses one budget.
        It must be large enough for a full answer; the responding budget is
        that ceiling (tool-only rounds rarely approach it).
        """
        return self.respond_max_tokens

    async def run(self, context: UnifiedContext, stream: StreamBus) -> dict[str, Any]:
        enabled_tools = self._compose_enabled_tools(context)
        use_native_tools = bool(enabled_tools) and self._can_use_native_tool_calling()
        tool_schemas = self._build_llm_tool_schemas(enabled_tools) if use_native_tools else None
        if tool_schemas:
            # Keep the order of the previous turn, so the cached prefix stays valid.
            prior = (context.runtime.previous_model_turn or {}).get("tools") or []
            order = {item["function"]["name"]: i for i, item in enumerate(prior)}
            tool_schemas.sort(key=lambda item: order.get(item["function"]["name"], len(order)))

        loop = AgentLoop(
            pipeline=self,
            context=context,
            stream=stream,
            client=self._build_openai_client(),
            enabled_tools=enabled_tools if use_native_tools else [],
            tool_schemas=tool_schemas,
        )
        self.last_result = await loop.run()
        return self.last_result

    # ---- prompt assembly -------------------------------------------------

    def _build_system_prompt(
        self,
        enabled_tools: list[str],
        context: UnifiedContext,
        *,
        include_tool_manifest: bool = True,
    ) -> str:
        # Assemble once, then render: the context-budget breakdown is measured
        # from these very blocks, so a second ``blocks()`` call could drift from
        # the prompt actually sent.
        self._last_prompt_blocks = self._prompt_assembler.blocks(
            context=context,
            tool_manifest=self._tool_manifest(enabled_tools),
            capability_blocks=self._capability_system_blocks(context),
            include_tool_manifest=include_tool_manifest,
        )
        stable_blocks, self._runtime_snapshots = self._prompt_assembler.split_for_replay(
            self._last_prompt_blocks
        )
        return self._prompt_assembler.render(
            stable_blocks,
            fixed_language=bool(context.metadata.get("reply_language_fixed")),
        )

    def _build_loop_messages(
        self,
        *,
        context: UnifiedContext,
        enabled_tools: list[str],
        seed: str = "",
        include_tool_manifest: bool = True,
    ) -> list[dict[str, Any]]:
        """Build the turn's ONE conversation.

        The loop appends each round (assistant + ``role=tool`` results) to
        this list, so the system prompt stays byte-stable for the whole turn
        and the KB cache prefix is preserved. The KB seed rides inside the
        trailing user message, not the system prompt.
        """
        system_prompt = self._build_system_prompt(
            enabled_tools,
            context,
            include_tool_manifest=include_tool_manifest,
        )
        user_content = self._prompt_assembler.user_message(
            context=context,
            seed=seed,
        )
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        history = context.runtime.model_history
        if history is not None:
            from copy import deepcopy

            messages.extend(deepcopy(history))
        for item in context.conversation_history if history is None else []:
            role = item.get("role")
            content = item.get("content")
            if role in {"user", "assistant"} and isinstance(content, (str, list)):
                message: dict[str, Any] = {"role": role, "content": content}
                if role == "assistant" and isinstance(item.get("_provider_response_state"), dict):
                    message["_provider_response_state"] = item["_provider_response_state"]
                messages.append(message)
            elif role == "system" and isinstance(content, str) and content.strip():
                # ContextBuilder emits the compressed-history summary as a
                # leading system message; deliver it right after the system
                # prompt so compacted turns stay visible to the model.
                header = _prompt_text(
                    self._prompts,
                    ("notices", "conversation_summary_header"),
                    "[Conversation summary]",
                )
                messages.append({"role": "system", "content": f"{header}\n{content}"})
        self._model_turn_start = len(messages)
        previous_snapshots = {
            item["_context_snapshot"]: item.get("content")
            for item in messages
            if isinstance(item.get("_context_snapshot"), str)
        }
        snapshots = dict(self._runtime_snapshots)
        for name in sorted(previous_snapshots.keys() - snapshots.keys()):
            snapshots[name] = (
                f"[Runtime context: {name}]\nThis section is now empty; earlier values no longer apply."
            )
        for name, snapshot in snapshots.items():
            if previous_snapshots.get(name) != snapshot:
                messages.append({"role": "user", "content": snapshot, "_context_snapshot": name})
        messages.append({"role": "user", "content": user_content})
        return self._prepare_messages_with_attachments(messages, context)

    def _finish_exhausted_instruction(self) -> str:
        return self._prompt_assembler.finish_exhausted_instruction()

    def _settle_exhausted_instruction(self) -> str:
        return self._prompt_assembler.settle_exhausted_instruction()

    def _tool_manifest(self, enabled_tools: list[str]) -> str:
        try:
            return self.registry.build_prompt_text(
                enabled_tools,
                format="list_with_usage",
                language=self.language,
            )
        except Exception:
            logger.warning("failed to build tool prompt text", exc_info=True)
            return ""

    def _tool_result_snip_marker(self) -> str:
        return self._t(
            "notices.tool_result_snipped",
            default=(
                "[earlier tool result snipped to stay within context window; "
                "call the same tool again if the content is still needed]"
            ),
        )

    def _prepare_messages_with_attachments(
        self,
        messages: list[dict[str, Any]],
        context: UnifiedContext,
    ) -> list[dict[str, Any]]:
        return prepare_multimodal_messages(
            messages,
            context.attachments,
            binding=self.binding,
            model=self.model,
        ).messages

    # ---- tool composition ------------------------------------------------

    def _compose_enabled_tools(self, context: UnifiedContext) -> list[str]:
        """The turn's tools: the registered ones the request allows, then capability-owned.

        ``enabled_tools`` of ``None`` means every registered tool; a list keeps
        only those named. Tools the group's settings turn off are left out. A
        capability's own tools are always added.
        """
        names = [
            tool.name
            for tool in self.registry.get_enabled(self.registry.list_tools())
            if tool.is_available()
        ]
        shelf = context.runtime.attachments
        if shelf is None or not shelf.has_text:
            names = [name for name in names if name != READ_ATTACHMENT]
        if context.runtime.knowledge is None:
            names = [name for name in names if name not in KNOWLEDGE_TOOLS]
        if context.runtime.note is None:
            names = [name for name in names if name != NOTE_EDIT]
        owned = self._capability_owned_tools(context)
        all_owned = set(capability_tool_names())
        names = [name for name in names if name not in all_owned]
        if context.enabled_tools is not None:
            allowed = set(context.enabled_tools)
            names = [name for name in names if name in allowed]
        return list(dict.fromkeys([*names, *owned]))

    def _build_llm_tool_schemas(self, enabled_tools: list[str]) -> list[dict[str, Any]]:
        schemas = self.registry.build_openai_schemas(enabled_tools)
        for schema in schemas:
            function = schema.get("function") if isinstance(schema, dict) else None
            parameters = function.get("parameters") if isinstance(function, dict) else None
            if isinstance(parameters, dict):
                parameters["additionalProperties"] = False
        return schemas

    def _active_loop_capabilities(self, context: UnifiedContext) -> tuple[LoopExtension, ...]:
        return active_loop_capabilities(context)

    def _capability_owned_tools(self, context: UnifiedContext) -> tuple[str, ...]:
        """The active capabilities' own tools — added on top of chat's full surface."""
        names: list[str] = []
        for cap in self._active_loop_capabilities(context):
            names.extend(cap.owned_tools)
        return tuple(names)

    def _capability_rebinding_tools(self, context: UnifiedContext) -> frozenset[str]:
        """Tools that repoint the rest of the round at a different target.

        Optional, like ``pre_loop``: a capability declares the tools whose
        effect the round's other calls must see (``mastery_switch`` moves the
        turn onto another path), and the dispatcher runs them first and
        re-binds the rest against the result.
        """
        names: list[str] = []
        for cap in self._active_loop_capabilities(context):
            names.extend(getattr(cap, "rebinding_tools", ()) or ())
        return frozenset(names)

    def _capability_system_blocks(self, context: UnifiedContext):
        blocks = []
        for cap in self._active_loop_capabilities(context):
            block = cap.system_block(
                context,
                language=self.language,
                prompts=self._prompts,
            )
            if block is not None:
                blocks.append(block)
        return blocks

    def _capability_pre_loop_seed(self, context: UnifiedContext) -> str:
        seeds = [
            seed.strip()
            for cap in self._active_loop_capabilities(context)
            if (seed := cap.pre_loop_seed(context))
        ]
        return "\n\n".join(seed for seed in seeds if seed)

    def _capability_finish_instruction(self, context: UnifiedContext, final_text: str) -> str:
        """Let an active capability reject a narrow tool-less finish once.

        This is a protocol guard, not a content generator: capabilities return
        a short instruction only when their own state proves that required tool
        work remains. A guard failure must not sink the learner's answer.
        """
        for cap in self._active_loop_capabilities(context):
            hook = getattr(cap, "finish_instruction", None)
            if not callable(hook):
                continue
            try:
                instruction = hook(context, final_text)
            except Exception:
                logger.warning(
                    "finish guard failed for capability %s",
                    getattr(cap, "name", "?"),
                    exc_info=True,
                )
                continue
            content = str(instruction or "").strip()
            if content:
                return content
        return ""

    def _capability_tool_round_output_policy(
        self,
        context: UnifiedContext,
        final_text: str,
        tool_names: tuple[str, ...],
    ) -> str:
        """Let a finish-guard capability classify a tool round's prose."""
        for cap in self._active_loop_capabilities(context):
            hook = getattr(cap, "tool_round_output_policy", None)
            if not callable(hook):
                continue
            try:
                policy = str(hook(context, final_text, tool_names) or "").strip()
            except Exception:
                logger.warning(
                    "tool-round policy failed for capability %s",
                    getattr(cap, "name", "?"),
                    exc_info=True,
                )
                continue
            if policy in {"publish", "discard"}:
                return policy
        return ""

    def _capability_final_text_override(
        self,
        context: UnifiedContext,
        final_text: str,
    ) -> str | None:
        """Return a capability-owned canonical answer after private protocol work."""
        for cap in self._active_loop_capabilities(context):
            hook = getattr(cap, "final_text_override", None)
            if not callable(hook):
                continue
            try:
                override = hook(context, final_text)
            except Exception:
                logger.warning(
                    "final-text override failed for capability %s",
                    getattr(cap, "name", "?"),
                    exc_info=True,
                )
                continue
            if override is not None:
                return str(override).strip()
        return None

    def _has_capability_finish_guard(self, context: UnifiedContext) -> bool:
        """Whether a capability may need to inspect a tool-less finish first."""
        return any(
            callable(getattr(cap, "finish_instruction", None))
            for cap in self._active_loop_capabilities(context)
        )

    def _capability_buffers_visible_output(self, context: UnifiedContext) -> bool:
        """Whether an active capability must see a round before the user does.

        Buffering a round costs the turn its streaming: nothing reaches the
        reader until the round is complete and its protocol has ruled. That is
        the right trade only for a capability whose rounds are *protocol
        artefacts* — a visualization payload, a private decision — where the prose either never belongs to the reader or is
        republished verbatim by ``final_text_override`` and would otherwise
        appear twice.

        It is the wrong trade for a capability that merely guards how a turn
        may *end*. Mastery streams ordinary teaching prose
        and reject a finish only in the uncommon case (a question that was
        never posed, a draft that was never created). Buffering every round of
        its own to catch that case removed streaming from those surfaces
        entirely; a rejected finish is instead withdrawn after the fact by the
        round's ``narration`` marker, which is how the reader's answer text is
        reconciled anyway.

        Declared explicitly rather than inferred, because the two groups are
        indistinguishable from their hooks: both define ``finish_instruction``.
        """
        return any(
            bool(getattr(cap, "buffers_visible_output", False))
            for cap in self._active_loop_capabilities(context)
        )

    async def _capability_pre_loop_briefings(
        self,
        context: UnifiedContext,
        stream: StreamBus,
    ) -> str:
        """Run each active capability's optional async ``pre_loop`` hook and
        join their returned blocks into one seed fragment.

        The hook is optional (read via ``getattr`` so plain capabilities are
        unaffected) and runs once before the answer loop's first LLM call —
        see the ``pre_loop`` note on :class:`LoopExtension`. Failures are
        swallowed: a pre-pass is best-effort grounding and must never sink the
        turn.
        """
        blocks: list[str] = []
        for cap in self._active_loop_capabilities(context):
            hook = getattr(cap, "pre_loop", None)
            if not callable(hook):
                continue
            try:
                block = await hook(context, stream, usage=self._usage)
            except Exception:
                logger.warning(
                    "pre_loop hook failed for capability %s",
                    getattr(cap, "name", "?"),
                    exc_info=True,
                )
                continue
            content = (getattr(block, "content", "") or "").strip()
            if content:
                blocks.append(content)
        return "\n\n".join(blocks)

    # ---- tool execution --------------------------------------------------

    async def _dispatch_tool_calls(
        self,
        *,
        tool_calls: list[dict[str, Any]],
        context: UnifiedContext,
        stream: StreamBus,
        iteration_index: int,
        stage: str = "exploring",
    ) -> DispatchOutcome:
        too_many = None
        if len(tool_calls) > MAX_PARALLEL_TOOL_CALLS:
            too_many = self._t(
                "notices.too_many_tool_calls",
                requested=len(tool_calls),
                limit=MAX_PARALLEL_TOOL_CALLS,
            )
        return await dispatch_tool_calls(
            tool_calls=tool_calls,
            context=context,
            stream=stream,
            source=self.event_source,
            stage=stage,
            iteration_index=iteration_index,
            registry=self.registry,
            kwarg_augmenter=self._augment_tool_kwargs,
            rebinding_tools=self._capability_rebinding_tools(context),
            retrieve_meta_factory=lambda _meta, _name, _args: None,
            tool_call_label=self._t("labels.tool_call", default="Tool call"),
            retrieve_label=self._t("labels.retrieve", default="Retrieve"),
            empty_tool_result_message=self._t("notices.empty_tool_result"),
            start_retrieval_message=self._t(
                "notices.start_retrieval", default="Starting retrieval"
            ),
            too_many_tool_calls_message=too_many,
            tool_error_message_factory=tool_error_message_factory(self._t),
            trace_id_prefix=f"{self.event_source}-loop",
        )

    async def _notify_pause_hooks(
        self,
        context: UnifiedContext,
        hook_name: str,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        """Tell the active loop capabilities about an ``ask_user`` boundary.

        These hooks record side state (a mastery path commits the question's
        awaiting/answered transitions here) — they do not produce the reply.
        So one failing is a bookkeeping problem, not a reason to throw away a
        turn the learner is in the middle of: log it and keep the conversation
        alive, rather than surfacing a traceback where a question should be.
        """
        for capability in self._active_loop_capabilities(context):
            hook = getattr(capability, hook_name, None)
            if not callable(hook):
                continue
            try:
                await hook(*args, **kwargs)
            except Exception:
                logger.warning(
                    "Loop capability %s failed in %s",
                    getattr(capability, "name", type(capability).__name__),
                    hook_name,
                    exc_info=True,
                )

    async def _await_user_reply_and_resolve(
        self,
        *,
        context: UnifiedContext,
        stream: StreamBus,
        dispatch: DispatchOutcome,
    ) -> bool:
        ask_user = (dispatch.pause_payload or {}).get("ask_user") or {}
        await self._notify_pause_hooks(context, "on_user_pause", context, ask_user)
        waiter = context.runtime.wait_for_user_reply
        if not callable(waiter):
            await self._emit_terminator_final_response(
                stream,
                {
                    "tool_name": (dispatch.pause_payload or {}).get("tool_name", "ask_user"),
                    "content": _flatten_ask_user_summary(ask_user),
                    "metadata": {"ask_user": ask_user},
                },
            )
            return False

        raw_reply = await waiter()
        if raw_reply is None:
            return False
        reply_text, answers = _normalise_user_reply(raw_reply)
        await self._notify_pause_hooks(
            context,
            "on_user_resume",
            context,
            ask_user,
            reply_text=reply_text,
            answers=answers,
        )
        # The reply happened, so it belongs in the transcript whether or not the
        # loop goes on — emit the trace before deciding to stop.
        meta: dict[str, Any] = {
            "trace_kind": "user_reply",
            "ask_user_resolved": True,
            "ask_user_tool_call_id": dispatch.pause_tool_call_id,
            "reply_preview": (reply_text or "")[:MAX_REPLY_PREVIEW_CHARS],
        }
        if answers:
            meta["answers"] = list(answers)
        await stream.progress(
            "",
            source=self.event_source,
            stage=self.event_stage,
            metadata=meta,
        )

        # Neutral stop signal for loop plugins (e.g. a crisis redirect): the
        # outer capability owns the final message, so skip further LLM rounds.
        # Everything below only exists to feed the answer back to the model.
        if context.interaction.end_loop:
            return False

        body_text = _format_user_reply_body(
            reply_text,
            answers,
            ask_user,
            prompts=self._prompts,
        )
        continue_directive = self._t(
            "notices.ask_user_resolved_directive",
            default=(
                "[ask_user resolved. Continue the user's original request using these answers. "
                "Do not stop with an acknowledgement.]"
            ),
        )
        directive = f"{body_text}\n\n{continue_directive}"
        for tm in dispatch.tool_messages:
            if tm.get("tool_call_id") == dispatch.pause_tool_call_id:
                tm["content"] = directive
                break
        return True

    def _augment_tool_kwargs(
        self,
        tool_name: str,
        args: dict[str, Any],
        context: UnifiedContext,
    ) -> dict[str, Any]:
        """Server-owned arguments added to a tool call; capabilities add theirs."""
        kwargs = dict(args)
        if tool_name in CITING_TOOLS or tool_name == KNOWLEDGE_SEARCH:
            kwargs["_citations"] = context.runtime.citations
        if tool_name in KNOWLEDGE_TOOLS:
            kwargs["_knowledge"] = context.runtime.knowledge
        if tool_name == READ_ATTACHMENT:
            kwargs["_attachments"] = context.runtime.attachments
        if tool_name == NOTE_EDIT:
            kwargs["_note"] = context.runtime.note
        for cap in self._active_loop_capabilities(context):
            kwargs = cap.augment_kwargs(tool_name, kwargs, context)
        return kwargs


    # ---- emissions / context guard --------------------------------------

    async def _emit_final_text(
        self,
        stream: StreamBus,
        text: str,
        final_meta: dict[str, Any],
    ) -> None:
        if not text:
            return
        await stream.content(
            text,
            source=self.event_source,
            stage=self.event_stage,
            metadata=merge_trace_metadata(final_meta, {"trace_kind": "llm_output"}),
        )

    async def _emit_protocol_fallback_final_response(
        self,
        stream: StreamBus,
        content: str,
    ) -> None:
        final_meta = build_trace_metadata(
            call_id=new_call_id(f"{self.event_source}-final-response"),
            phase=self.event_stage,
            label=self._t("labels.final_response", default="Final response"),
            call_kind="llm_final_response",
            trace_id=f"{self.event_source}-final-response",
            trace_role="response",
            trace_group="stage",
            fallback=True,
        )
        await self._emit_final_text(stream, content, final_meta)

    async def _emit_terminator_final_response(
        self,
        stream: StreamBus,
        payload: dict[str, Any] | None,
    ) -> None:
        if not payload:
            return
        content = str(payload.get("content") or "").strip()
        if not content:
            return
        final_meta = build_trace_metadata(
            call_id=new_call_id(f"{self.event_source}-final-response"),
            phase=self.event_stage,
            label=self._t("labels.final_response", default="Final response"),
            call_kind="llm_final_response",
            trace_id=f"{self.event_source}-final-response",
            trace_role="response",
            trace_group="stage",
            terminator_tool=str(payload.get("tool_name") or ""),
        )
        merged: dict[str, Any] = {"trace_kind": "llm_output"}
        tool_metadata = payload.get("metadata") or {}
        if isinstance(tool_metadata, dict) and tool_metadata:
            merged["tool_metadata"] = dict(tool_metadata)
        await stream.content(
            content,
            source=self.event_source,
            stage=self.event_stage,
            metadata=merge_trace_metadata(final_meta, merged),
        )

    async def _guard_context_window(
        self,
        messages: list[dict[str, Any]],
        stream: StreamBus,
    ) -> None:
        try:
            window = resolve_effective_context_window(
                context_window=getattr(self.llm_config, "context_window", None),
                model=str(self.model or ""),
                max_tokens=getattr(self.llm_config, "max_tokens", None),
            )
        except Exception:
            return
        if not window or window <= 0:
            return
        budget = int(window * CONTEXT_WINDOW_GUARD_RATIO)
        if self._estimate_messages_tokens(messages) <= budget:
            return
        snipped = False
        for msg in messages:
            if msg.get("role") != "tool":
                continue
            marker = self._tool_result_snip_marker()
            if msg.get("content") == marker:
                continue
            msg["content"] = marker
            snipped = True
            if self._estimate_messages_tokens(messages) <= budget:
                break
        if snipped:
            await stream.progress(
                self._t("notices.context_window_guard"),
                source=self.event_source,
                stage=self.event_stage,
                metadata={"trace_kind": "warning"},
            )

    def measure_context_budget(self, request: LLMRequestSnapshot) -> dict[str, Any] | None:
        """Break the turn's last real request down for the composer's chip.

        Measured after the fact from what was actually sent — never a dry run.
        Returns ``None`` when the measurement fails, so the turn is unaffected.
        """
        return build_context_budget(
            blocks=self._last_prompt_blocks,
            request=request,
            model=str(self.model or ""),
            context_window=getattr(self.llm_config, "context_window", None),
            max_tokens=getattr(self.llm_config, "max_tokens", None),
        )

    @staticmethod
    def _estimate_messages_tokens(messages: list[dict[str, Any]]) -> int:
        from masterly.services.session.context_builder import count_tokens

        total = 0
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, str):
                total += count_tokens(content)
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        total += count_tokens(str(part.get("text") or ""))
                    elif isinstance(part, dict) and part.get("type") == "image_url":
                        total += IMAGE_TOKEN_GUARD_RESERVE
        return total

    # ---- LLM client ------------------------------------------------------

    def _build_openai_client(self):
        return build_openai_client(self._client_config)

    def _completion_kwargs(self, max_tokens: int) -> dict[str, Any]:
        return build_completion_kwargs(
            temperature=self._chat_temperature,
            model=self.model,
            max_tokens=max_tokens,
            binding=self.binding,
            reasoning_effort=self.reasoning_effort,
        )

    def _can_use_native_tool_calling(self) -> bool:
        return can_use_native_tool_calling(binding=self.binding, model=self.model)

    # ---- small helpers ---------------------------------------------------

    def _t(self, key: str, default: str = "", **kwargs: Any) -> str:
        value: Any = self._prompts
        for part in key.split("."):
            if not isinstance(value, dict) or part not in value:
                value = default
                break
            value = value[part]
        if not isinstance(value, str):
            value = default
        if kwargs:
            try:
                return value.format(**kwargs)
            except (KeyError, IndexError, ValueError):
                return value
        return value


__all__ = ["AgenticLoopPipeline"]
