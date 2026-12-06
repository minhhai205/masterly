import type { Attachment } from "./attachments";
import type { ModelChoice } from "./models";
import type { EventMetadata, Source, TurnEvent } from "./protocol";
import { withSources, NO_SOURCES, type SourceMap } from "./citations";
import { applyStep, settle, type ToolStep } from "./steps";

export interface Failure {
  message: string;
  code: string;
  retryable: boolean;
}

export interface ChatMessage {
  /** Negative until the server has saved it. */
  id: number;
  role: "user" | "assistant";
  content: string;
  parentId: number | null;
  /** On a question: its last attempt failed. On an answer: it broke off. */
  failure?: Failure;
  stopped?: boolean;
  /** On an answer: the tools it used and the web pages they found. */
  steps?: ToolStep[];
  sources?: Source[];
  /** On a question: what it came with. */
  attachments?: Attachment[];
  /** On a question: the question card it answered or declined. */
  card?: CardMessage;
  /** On a question: the lines of the open note it was asked about. */
  noteSelection?: NoteSelectionShown;
  /** On an answer: the model that wrote it. */
  model?: string;
}

/** The lines of a note a question was asked about. */
export interface NoteSelectionShown {
  name: string;
  lines: number;
}

/** A message sent from a question card. */
export interface CardMessage {
  questionId: string;
  /** Absent when the card was declined. */
  answer?: string;
}

/** The answer being written. */
export interface LiveTurn {
  id: string;
  questionId: number;
  lastSeq: number;
  rounds: { callId: string | null; text: string }[];
  retracted: string[];
  steps: ToolStep[];
  /** The learner's answer to the open card: on its way, or not taken. */
  reply?: "sending" | "refused";
  stopping: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  archived: boolean;
  messages: ChatMessage[];
  /** The child shown after each message, where there are several. */
  selected: Record<string, number>;
  turn: LiveTurn | null;
  /** The model that answers next; null for the group's default. */
  model: ModelChoice | null;
  /** The chosen model was gone when the last question was asked. */
  modelReset?: boolean;
  /** The knowledge bases it searches; undefined until chosen (the default one). */
  knowledgeBases?: string[];
  /** The learning path the conversation belongs to; its tutor answers it. */
  pathId?: string | null;
  /** On a path: what the conversation is doing (outline, study, review). */
  learningMode?: string;
  /** The note open beside it, opened again with it. */
  noteId?: string | null;
}

const ROOT = "root";
const ANSWER_KINDS = new Set(["llm_final_response", "agent_loop_round"]);

function key(parentId: number | null): string {
  return parentId === null ? ROOT : String(parentId);
}

/** An unsaved message (negative id) is newer than any saved one. */
function rank(message: ChatMessage): number {
  return message.id < 0 ? 1e15 - message.id : message.id;
}

export function siblings(conversation: Conversation, message: ChatMessage): ChatMessage[] {
  return conversation.messages
    .filter((item) => item.parentId === message.parentId && item.role === message.role)
    .sort((a, b) => rank(a) - rank(b));
}

/** The one branch on screen: the selected child at each step, else the newest. */
export function visiblePath(conversation: Conversation): ChatMessage[] {
  const children = new Map<string, ChatMessage[]>();
  for (const message of conversation.messages) {
    const list = children.get(key(message.parentId)) ?? [];
    list.push(message);
    children.set(key(message.parentId), list);
  }
  const path: ChatMessage[] = [];
  const seen = new Set<number>();
  let parent: number | null = null;
  for (;;) {
    const options = children.get(key(parent));
    if (!options?.length) return path;
    const chosen =
      options.find((item) => item.id === conversation.selected[key(parent)]) ??
      options.reduce((a, b) => (rank(b) > rank(a) ? b : a));
    if (seen.has(chosen.id)) return path;
    seen.add(chosen.id);
    path.push(chosen);
    parent = chosen.id;
  }
}

export function selectSibling(conversation: Conversation, message: ChatMessage): Conversation {
  return {
    ...conversation,
    selected: { ...conversation.selected, [key(message.parentId)]: message.id },
  };
}

/**
 * What each message may cite: the pages found up to and including it. Numbers
 * run through the whole conversation, so a later answer can cite an earlier page.
 */
export function sourcesAlong(path: ChatMessage[]): Map<number, SourceMap> {
  const result = new Map<number, SourceMap>();
  let known = NO_SOURCES;
  for (const message of path) {
    known = withSources(known, message.sources ?? []);
    result.set(message.id, known);
  }
  return result;
}

export function liveText(turn: LiveTurn): string {
  return turn.rounds
    .filter((round) => !round.callId || !turn.retracted.includes(round.callId))
    .map((round) => round.text)
    .join("");
}

export function newTurn(id: string, questionId: number): LiveTurn {
  return { id, questionId, lastSeq: 0, rounds: [], retracted: [], steps: [], stopping: false };
}

export function failureOf(metadata: EventMetadata, message: string): Failure {
  return {
    message,
    code: metadata.error_code ?? "",
    retryable: Boolean(metadata.retryable),
  };
}

/** Add a question shown at once, before the server confirms it. */
export function addQuestion(
  conversation: Conversation,
  content: string,
  parentId: number | null,
  id: number,
  attachments: Attachment[] = [],
  card?: CardMessage,
  noteSelection?: NoteSelectionShown,
): Conversation {
  return {
    ...conversation,
    messages: [
      ...conversation.messages,
      {
        id,
        role: "user",
        content,
        parentId,
        attachments,
        ...(card ? { card } : {}),
        ...(noteSelection ? { noteSelection } : {}),
      },
    ],
    selected: { ...conversation.selected, [key(parentId)]: id },
  };
}

export function removeMessage(conversation: Conversation, id: number): Conversation {
  return {
    ...conversation,
    messages: conversation.messages.filter((message) => message.id !== id),
  };
}

/** Give an unsaved question the id the server saved it under. */
export function confirmQuestion(
  conversation: Conversation,
  temporaryId: number,
  id: number,
): Conversation {
  const selected = Object.fromEntries(
    Object.entries(conversation.selected).map(([parent, child]) => [
      parent,
      child === temporaryId ? id : child,
    ]),
  );
  return {
    ...conversation,
    selected,
    messages: conversation.messages.map((message) =>
      message.id === temporaryId ? { ...message, id } : message,
    ),
  };
}

/** Apply one event of the conversation's turn; events already applied change nothing. */
export function applyEvent(conversation: Conversation, event: TurnEvent): Conversation {
  if (event.type === "session_meta") {
    const { title, learning_mode: learningMode } = event.metadata;
    if (!title && !learningMode) return conversation;
    return {
      ...conversation,
      ...(title ? { title } : {}),
      ...(learningMode ? { learningMode } : {}),
    };
  }
  const turn = conversation.turn;
  if (!turn || turn.id !== event.turn_id || event.seq <= turn.lastSeq) return conversation;
  const { metadata } = event;
  const next: LiveTurn = { ...turn, lastSeq: event.seq };

  if (event.type === "session" && metadata.user_message_id) {
    next.questionId = metadata.user_message_id;
    return {
      ...conversation,
      ...(metadata.model_reset ? { model: null, modelReset: true } : {}),
      turn: next,
      messages: conversation.messages.map((message) =>
        message.id === next.questionId ? { ...message, failure: undefined } : message,
      ),
    };
  }
  const written = event.type === "progress" ? Array.from(liveText(turn)).length : 0;
  const steps = applyStep(turn.steps, event, written);
  if (steps !== turn.steps) {
    next.steps = steps;
    if (metadata.ask_user_resolved) next.reply = undefined;
    return { ...conversation, turn: next };
  }
  if (event.type === "content") {
    const callId = metadata.call_id ?? null;
    if (callId && !ANSWER_KINDS.has(metadata.call_kind ?? "")) {
      return { ...conversation, turn: next };
    }
    const last = turn.rounds.at(-1);
    next.rounds =
      last && last.callId === callId
        ? [...turn.rounds.slice(0, -1), { callId, text: last.text + event.content }]
        : [...turn.rounds, { callId, text: event.content }];
    return { ...conversation, turn: next };
  }
  if (
    metadata.trace_kind === "call_status" &&
    metadata.call_state === "complete" &&
    metadata.answer_visible === false &&
    metadata.call_id
  ) {
    next.retracted = [...turn.retracted, metadata.call_id];
    return { ...conversation, turn: next };
  }
  if (event.type === "error" && metadata.turn_terminal) {
    return attachFailure({ ...conversation, turn: next }, failureOf(metadata, event.content));
  }
  if (event.type === "done") return finish({ ...conversation, turn: next }, next, metadata);
  return { ...conversation, turn: next };
}

function attachFailure(conversation: Conversation, failure: Failure): Conversation {
  const questionId = conversation.turn?.questionId;
  return {
    ...conversation,
    messages: conversation.messages.map((message) =>
      message.id === questionId ? { ...message, failure } : message,
    ),
  };
}

function finish(
  conversation: Conversation,
  turn: LiveTurn,
  metadata: EventMetadata,
): Conversation {
  const text = liveText(turn);
  let { messages } = conversation;
  const question = messages.find((message) => message.id === turn.questionId);
  let failure = question?.failure;
  if (metadata.status === "failed" && !failure) failure = failureOf(metadata, metadata.error ?? "");
  const answerId = metadata.assistant_message_id;
  if (answerId && !messages.some((message) => message.id === answerId)) {
    messages = messages.map((message) =>
      message.id === turn.questionId ? { ...message, failure: undefined } : message,
    );
    messages = [
      ...messages,
      {
        id: answerId,
        role: "assistant",
        content: text,
        parentId: turn.questionId,
        failure,
        stopped: metadata.status === "cancelled",
        model: metadata.model,
        steps: settle(turn.steps),
        sources: turn.steps.flatMap((step) => step.sources),
      },
    ];
  } else if (!answerId && metadata.status === "failed") {
    messages = messages.map((message) =>
      message.id === turn.questionId ? { ...message, failure } : message,
    );
  }
  const selected = answerId
    ? { ...conversation.selected, [key(turn.questionId)]: answerId }
    : conversation.selected;
  return { ...conversation, messages, selected, turn: null };
}
