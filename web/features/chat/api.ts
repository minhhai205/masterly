import { apiFetch, apiUrl } from "@/lib/api";
import type { ModelChoice } from "./models";
import type { Attachment } from "./attachments";
import { newTurn, type ChatMessage, type Conversation, type Failure } from "./conversation";
import type { Source, TurnEvent } from "./protocol";
import { applyStep, settle, type ToolStep } from "./steps";

interface StoredMessage {
  id: number;
  role: string;
  content: string;
  parent_message_id: number | null;
  events?: TurnEvent[];
  attachments?: Attachment[];
  metadata?: {
    sources?: Source[];
    model?: string;
    orphaned_failed_turn?: { error: string; failure_code: string; retryable: boolean };
    mastery_answer?: { question_id: string; text: string };
    mastery_skip?: { question_id: string };
    note_selection?: { note_id: string; name: string; lines: number };
  };
}

interface StoredSession {
  id: string;
  title: string;
  archived_at: number | null;
  active_turn_id: string;
  preferences?: {
    llm_selection?: ModelChoice | null;
    learning_mode?: string;
    knowledge_bases?: string[];
    note_id?: string | null;
  };
  path_id?: string | null;
  messages: StoredMessage[];
}

export class ConversationNotFound extends Error {}

function toMessage(stored: StoredMessage): ChatMessage {
  const failed = stored.metadata?.orphaned_failed_turn;
  let failure: Failure | undefined = failed && {
    message: failed.error,
    code: failed.failure_code,
    retryable: failed.retryable,
  };
  let stopped = false;
  let steps: ToolStep[] = [];
  for (const event of stored.events ?? []) {
    if (event.type === "error" && event.metadata?.turn_terminal) {
      failure = {
        message: event.content,
        code: event.metadata.error_code ?? "",
        retryable: Boolean(event.metadata.retryable),
      };
    }
    steps = applyStep(steps, event);
    if (event.type === "done") stopped = event.metadata?.status === "cancelled";
  }
  const answered = stored.metadata?.mastery_answer;
  const declined = stored.metadata?.mastery_skip;
  const card = answered
    ? { questionId: answered.question_id, answer: answered.text }
    : declined
      ? { questionId: declined.question_id }
      : undefined;
  return {
    id: stored.id,
    role: stored.role === "assistant" ? "assistant" : "user",
    ...(card ? { card } : {}),
    content: stored.content,
    parentId: stored.parent_message_id,
    failure,
    stopped,
    steps: settle(steps),
    sources: stored.metadata?.sources ?? [],
    attachments: stored.attachments ?? [],
    model: stored.metadata?.model,
    ...(stored.metadata?.note_selection
      ? {
          noteSelection: {
            name: stored.metadata.note_selection.name,
            lines: stored.metadata.note_selection.lines,
          },
        }
      : {}),
  };
}

/** A saved conversation, with a live turn to follow when one is still running. */
export async function loadConversation(id: string): Promise<Conversation> {
  const response = await apiFetch(apiUrl(`/api/v1/sessions/${encodeURIComponent(id)}`));
  if (response.status === 404) throw new ConversationNotFound();
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const session = (await response.json()) as StoredSession;
  const messages = session.messages.map(toMessage);
  const question = messages.findLast((message) => message.role === "user");
  return {
    id: session.id,
    title: session.title,
    archived: session.archived_at !== null,
    messages,
    selected: {},
    model: session.preferences?.llm_selection ?? null,
    knowledgeBases: session.preferences?.knowledge_bases,
    pathId: session.path_id ?? null,
    learningMode: session.preferences?.learning_mode,
    noteId: session.preferences?.note_id ?? null,
    turn: session.active_turn_id ? newTurn(session.active_turn_id, question?.id ?? 0) : null,
  };
}
