"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { rememberNote, type NoteRef } from "@/features/notes/api";
import { randomUuid } from "@/lib/random-uuid";
import type { Attachment } from "./attachments";
import { ConversationNotFound, loadConversation } from "./api";
import {
  addQuestion,
  applyEvent,
  confirmQuestion,
  newTurn,
  removeMessage,
  selectSibling,
  visiblePath,
  type CardMessage,
  type ChatMessage,
  type Conversation,
  type NoteSelectionShown,
} from "./conversation";
import type { ModelChoice } from "./models";
import { deleteConversation, renameConversation, setArchived } from "./history-api";
import { useHistory } from "./HistoryProvider";
import { isTurnEvent, type ServerMessage } from "./protocol";
import { openCard, type CardReply } from "./steps";
import { ChatSocket, type ConnectionState } from "./socket";

/** Where the conversation not yet created on the server is kept. */
export const NEW = "new";

/** Where a new conversation on a learning path is kept until it is created. */
export function newOnPath(pathId: string): string {
  return `${NEW}:${pathId}`;
}

function isNew(id: string): boolean {
  return id === NEW || id.startsWith(`${NEW}:`);
}

function pathOf(id: string): string | null {
  return id.startsWith(`${NEW}:`) ? id.slice(NEW.length + 1) : null;
}

/** The knowledge bases to send: only once the conversation chose. */
function chosenKnowledge(conversation: Conversation): { knowledge_bases?: string[] } {
  return conversation.knowledgeBases === undefined || conversation.pathId
    ? {}
    : { knowledge_bases: conversation.knowledgeBases };
}

/** A question sent and not yet confirmed by the server. */
interface Pending {
  temporaryId: number;
  content: string;
  attachments: Attachment[];
}

export interface Refusal {
  code: string;
  message: string;
  /** The question, to put back in the composer. */
  content: string;
  attachments: Attachment[];
  /** On `path_busy`: the conversation of the path that is being answered. */
  busySessionId?: string;
}

type LoadState = "loading" | "ready" | "not_found" | "error";

interface ChatContextValue {
  connection: ConnectionState;
  conversations: Record<string, Conversation>;
  loads: Record<string, LoadState>;
  refusals: Record<string, Refusal>;
  /** The id each new conversation (by its key) was created under, once it has been. */
  created: Record<string, string>;
  open: (id: string) => void;
  reload: (id: string) => void;
  /** Forget what the new conversation under this key became. */
  startNew: (key?: string) => void;
  ask: (
    id: string,
    content: string,
    attachments: Attachment[],
    editing?: ChatMessage,
    /** The question card this message answers or declines. */
    card?: CardMessage,
  ) => boolean;
  regenerate: (id: string) => boolean;
  /** Answer the next questions with this model; null for the group's default. */
  setModel: (id: string, model: ModelChoice | null) => void;
  /** Search these knowledge bases for the next questions. */
  setKnowledge: (id: string, bases: string[]) => void;
  /** What a conversation on a path is doing, as saved or as a new one opens. */
  setLearningMode: (id: string, mode: string) => void;
  /** The note open beside a conversation; kept with it once it exists. */
  setNote: (id: string, noteId: string | null) => void;
  /** What of the open note goes with the next questions; null while none is open. */
  attachNote: (id: string, note: NoteRef | null, shown?: NoteSelectionShown) => void;
  stop: (id: string) => void;
  /** Answer the card the conversation waits on. */
  reply: (id: string, reply: CardReply) => boolean;
  select: (id: string, message: ChatMessage) => void;
  dismissRefusal: (id: string) => void;
  /** Rejects with `ConversationBusy` while an answer is being written. */
  archive: (id: string) => Promise<void>;
  restore: (id: string) => Promise<void>;
  rename: (id: string, title: string) => Promise<void>;
  /** For good. Rejects with `ConversationBusy` while an answer is being written. */
  deleteForever: (id: string) => Promise<void>;
}

const ChatContext = createContext<ChatContextValue | null>(null);

const EMPTY: Conversation = {
  id: NEW,
  title: "",
  archived: false,
  messages: [],
  selected: {},
  turn: null,
  model: null,
};

/**
 * Keeps the open conversations and the one connection that feeds them, for as
 * long as the signed-in pages are mounted.
 */
export function ChatProvider({ children }: { children: ReactNode }) {
  const [connection, setConnection] = useState<ConnectionState>("connecting");
  const [conversations, setConversations] = useState<Record<string, Conversation>>({});
  const [loads, setLoads] = useState<Record<string, LoadState>>({});
  const [refusals, setRefusals] = useState<Record<string, Refusal>>({});
  const [created, setCreated] = useState<Record<string, string>>({});
  const { touch, remove, refresh } = useHistory();

  const socket = useRef<ChatSocket | null>(null);
  // Socket callbacks run outside render and need the latest state at once.
  const latest = useRef<Record<string, Conversation>>({});
  const pending = useRef<Record<string, Pending>>({});

  const update = useCallback((id: string, next: Conversation | null) => {
    const copy = { ...latest.current };
    if (next) copy[id] = next;
    else delete copy[id];
    latest.current = copy;
    setConversations(copy);
  }, []);

  const follow = useCallback((conversation: Conversation) => {
    if (conversation.turn) {
      socket.current?.send({
        type: "subscribe_turn",
        turn_id: conversation.turn.id,
        after_seq: conversation.turn.lastSeq,
      });
    }
  }, []);

  const load = useCallback(
    async (id: string) => {
      setLoads((current) => ({ ...current, [id]: "loading" }));
      try {
        const loaded = await loadConversation(id);
        // Asked or answered meanwhile: what is on screen is newer.
        if (!pending.current[id] && !latest.current[id]?.turn) {
          update(id, loaded);
          follow(loaded);
        }
        setLoads((current) => ({ ...current, [id]: "ready" }));
      } catch (error) {
        const state = error instanceof ConversationNotFound ? "not_found" : "error";
        setLoads((current) => ({ ...current, [id]: state }));
      }
    },
    [follow, update],
  );

  const refuse = useCallback(
    (id: string, code: string, message: string, busySessionId?: string) => {
      const sent = pending.current[id];
      if (!sent) return;
      delete pending.current[id];
      const conversation = latest.current[id];
      if (conversation) update(id, removeMessage(conversation, sent.temporaryId));
      setRefusals((current) => ({
        ...current,
        [id]: {
          code,
          message,
          content: sent.content,
          attachments: sent.attachments,
          busySessionId,
        },
      }));
    },
    [update],
  );

  /** The new conversation waiting to be created, if any. */
  const pendingNew = () => Object.keys(pending.current).find(isNew);

  const receive = useCallback(
    (message: ServerMessage) => {
      if (message.type === "protocol_error") {
        const error = message as Extract<ServerMessage, { type: "protocol_error" }>;
        const refusal = error.error_code === "turn_active" || error.error_code === "path_busy";
        if (error.turn_id && !refusal) {
          const lost = Object.values(latest.current).find(
            (item) => item.turn?.id === error.turn_id,
          );
          if (lost) {
            update(lost.id, { ...lost, turn: null });
            void load(lost.id);
          }
          return;
        }
        refuse(
          error.session_id || pendingNew() || NEW,
          error.error_code,
          error.message,
          error.busy_session_id,
        );
        // Another tab asked first: show what it is being answered.
        if (error.error_code === "turn_active" && error.session_id) void load(error.session_id);
        return;
      }
      if (message.type === "command_ack") {
        const ack = message as Extract<ServerMessage, { type: "command_ack" }>;
        if (ack.command_type !== "submit_reply" || ack.accepted) return;
        const asked = Object.values(latest.current).find((item) => item.turn?.id === ack.turn_id);
        if (asked?.turn?.reply === "sending") {
          update(asked.id, { ...asked, turn: { ...asked.turn, reply: "refused" } });
        }
        return;
      }
      if (!isTurnEvent(message)) return;
      const id = message.session_id;
      if (message.type === "session") {
        const fresh = pendingNew();
        const key = pending.current[id] ? id : fresh && !latest.current[id] ? fresh : id;
        const sent = pending.current[key];
        let conversation = latest.current[key];
        if (!conversation) return;
        if (sent && message.metadata.user_message_id) {
          delete pending.current[key];
          conversation = confirmQuestion(
            conversation,
            sent.temporaryId,
            message.metadata.user_message_id,
          );
        }
        if (conversation.turn?.id !== message.turn_id) {
          conversation = {
            ...conversation,
            turn: newTurn(message.turn_id, message.metadata.user_message_id ?? 0),
          };
        }
        conversation = applyEvent({ ...conversation, id }, message);
        if (isNew(key)) {
          // A note opened before the conversation existed stays with it.
          if (conversation.noteId) void rememberNote(id, conversation.noteId).catch(() => {});
          update(key, null);
          setLoads((current) => ({ ...current, [id]: "ready" }));
          setCreated((current) => ({ ...current, [key]: id }));
        }
        update(id, conversation);
        // A path's conversations are listed with the path, not in the history.
        if (!conversation.pathId) touch(id, { answering: true });
        return;
      }
      const conversation = latest.current[id];
      if (!conversation) return;
      const next = applyEvent(conversation, message);
      update(id, next);
      if (conversation.pathId) return;
      if (conversation.turn && !next.turn) touch(id, { answering: false });
      if (message.type === "session_meta" && message.metadata.title) {
        touch(id, { title: message.metadata.title });
      }
    },
    [load, refuse, touch, update],
  );

  const onState = useCallback(
    (state: ConnectionState) => {
      setConnection(state);
      if (state === "lost") {
        // Sent but never confirmed: the server may or may not have it.
        for (const id of Object.keys(pending.current)) {
          refuse(id, "connection_lost", "");
          if (id !== NEW) void load(id);
        }
      }
      if (state === "open") {
        for (const conversation of Object.values(latest.current)) {
          // A reply sent as the connection dropped may never have arrived.
          if (conversation.turn?.reply) {
            update(conversation.id, {
              ...conversation,
              turn: { ...conversation.turn, reply: undefined },
            });
          }
          follow(conversation);
        }
        void refresh();
      }
    },
    [follow, load, refresh, refuse, update],
  );

  useEffect(() => {
    const created = new ChatSocket({ onMessage: receive, onState });
    socket.current = created;
    created.connect();
    return () => {
      created.close();
      socket.current = null;
    };
  }, [receive, onState]);

  const dismissRefusal = useCallback((id: string) => {
    setRefusals((current) => {
      const rest = { ...current };
      delete rest[id];
      return rest;
    });
  }, []);

  // What of the open note each conversation sends: kept out of state, read as it asks.
  const notes = useRef<Record<string, { note: NoteRef; shown?: NoteSelectionShown } | null>>({});
  const attachNote = useCallback(
    (id: string, note: NoteRef | null, shown?: NoteSelectionShown) => {
      notes.current[id] = note ? { note, shown } : null;
    },
    [],
  );

  const ask = useCallback(
    (
      id: string,
      content: string,
      attachments: Attachment[],
      editing?: ChatMessage,
      card?: CardMessage,
    ) => {
      const conversation = latest.current[id] ?? { ...EMPTY, id, pathId: pathOf(id) };
      if (conversation.turn || pending.current[id]) return false;
      // One new conversation at a time: the server's answer names no key.
      if (isNew(id) && pendingNew()) return false;
      const path = visiblePath(conversation);
      const parentId = editing ? editing.parentId : (path.at(-1)?.id ?? null);
      const onPath = pathOf(id);
      const sent = socket.current?.send({
        type: "start_turn",
        content,
        attachments: attachments.map((attachment) => attachment.id),
        model: conversation.model,
        ...chosenKnowledge(conversation),
        ...(notes.current[id] ? { note: notes.current[id].note } : {}),
        ...(card?.answer !== undefined
          ? { mastery_answer: { question_id: card.questionId, text: card.answer } }
          : card
            ? { mastery_skip: { question_id: card.questionId } }
            : {}),
        ...(isNew(id)
          ? onPath
            ? {
                path_id: onPath,
                ...(conversation.learningMode ? { learning_mode: conversation.learningMode } : {}),
              }
            : {}
          : { session_id: id, parent_message_id: parentId }),
      });
      if (!sent) return false;
      const temporaryId = -Date.now();
      pending.current[id] = { temporaryId, content, attachments };
      dismissRefusal(id);
      const asked = { ...conversation, modelReset: false };
      update(
        id,
        addQuestion(asked, content, parentId, temporaryId, attachments, card, notes.current[id]?.shown),
      );
      return true;
    },
    [dismissRefusal, update],
  );

  const regenerate = useCallback((id: string) => {
    const conversation = latest.current[id];
    if (!conversation || conversation.turn || pending.current[id]) return false;
    const { model } = conversation;
    return (
      socket.current?.send({
        type: "regenerate",
        session_id: id,
        model,
        ...chosenKnowledge(conversation),
        ...(notes.current[id] ? { note: notes.current[id].note } : {}),
      }) ?? false
    );
  }, []);

  const setKnowledge = useCallback(
    (id: string, knowledgeBases: string[]) => {
      const conversation = latest.current[id] ?? { ...EMPTY, id, pathId: pathOf(id) };
      update(id, { ...conversation, knowledgeBases });
    },
    [update],
  );

  const setModel = useCallback(
    (id: string, model: ModelChoice | null) => {
      const conversation = latest.current[id] ?? { ...EMPTY, id, pathId: pathOf(id) };
      update(id, { ...conversation, model, modelReset: false });
    },
    [update],
  );

  const setLearningMode = useCallback(
    (id: string, learningMode: string) => {
      const conversation = latest.current[id] ?? { ...EMPTY, id, pathId: pathOf(id) };
      if (conversation.learningMode === learningMode) return;
      update(id, { ...conversation, learningMode });
    },
    [update],
  );

  const setNote = useCallback(
    (id: string, noteId: string | null) => {
      const conversation = latest.current[id] ?? { ...EMPTY, id, pathId: pathOf(id) };
      if ((conversation.noteId ?? null) === noteId) return;
      update(id, { ...conversation, noteId });
      if (!isNew(id)) void rememberNote(id, noteId).catch(() => {});
    },
    [update],
  );

  const stop = useCallback(
    (id: string) => {
      const conversation = latest.current[id];
      if (!conversation?.turn) return;
      const sent = socket.current?.send({
        type: "cancel_turn",
        turn_id: conversation.turn.id,
        command_id: randomUuid(),
      });
      if (sent) update(id, { ...conversation, turn: { ...conversation.turn, stopping: true } });
    },
    [update],
  );

  const reply = useCallback(
    (id: string, { answers, text }: CardReply) => {
      const conversation = latest.current[id];
      const turn = conversation?.turn;
      if (!turn || turn.reply === "sending" || !openCard(turn.steps)) return false;
      const sent = socket.current?.send({
        type: "submit_reply",
        turn_id: turn.id,
        command_id: randomUuid(),
        text,
        answers: answers.map((answer) => ({ question_id: answer.questionId, text: answer.text })),
      });
      if (!sent) return false;
      update(id, { ...conversation, turn: { ...turn, reply: "sending" } });
      return true;
    },
    [update],
  );

  const select = useCallback(
    (id: string, message: ChatMessage) => {
      const conversation = latest.current[id];
      if (conversation) update(id, selectSibling(conversation, message));
    },
    [update],
  );

  const open = useCallback(
    (id: string) => {
      if (!latest.current[id]) void load(id);
    },
    [load],
  );

  const mark = useCallback(
    (id: string, archived: boolean) => {
      const conversation = latest.current[id];
      if (conversation) update(id, { ...conversation, archived });
    },
    [update],
  );

  const archive = useCallback(
    async (id: string) => {
      await setArchived(id, true);
      mark(id, true);
      remove(id);
    },
    [mark, remove],
  );

  const restore = useCallback(
    async (id: string) => {
      await setArchived(id, false);
      mark(id, false);
      await refresh();
    },
    [mark, refresh],
  );

  const rename = useCallback(
    async (id: string, title: string) => {
      const saved = await renameConversation(id, title);
      const conversation = latest.current[id];
      if (conversation) update(id, { ...conversation, title: saved });
      touch(id, { title: saved });
    },
    [touch, update],
  );

  const deleteForever = useCallback(
    async (id: string) => {
      await deleteConversation(id);
      update(id, null);
      remove(id);
    },
    [remove, update],
  );

  const startNew = useCallback((key: string = NEW) => {
    setCreated((current) => {
      if (!(key in current)) return current;
      const rest = { ...current };
      delete rest[key];
      return rest;
    });
  }, []);

  const value = useMemo<ChatContextValue>(
    () => ({
      connection,
      conversations,
      loads,
      refusals,
      created,
      open,
      reload: (id: string) => void load(id),
      startNew,
      ask,
      regenerate,
      setModel,
      setKnowledge,
      setLearningMode,
      setNote,
      attachNote,
      stop,
      reply,
      select,
      dismissRefusal,
      archive,
      restore,
      rename,
      deleteForever,
    }),
    [
      connection,
      conversations,
      loads,
      refusals,
      created,
      open,
      load,
      startNew,
      ask,
      regenerate,
      setModel,
      setKnowledge,
      setLearningMode,
      setNote,
      attachNote,
      stop,
      reply,
      select,
      dismissRefusal,
      archive,
      restore,
      rename,
      deleteForever,
    ],
  );
  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}

export function useChat(): ChatContextValue {
  const value = useContext(ChatContext);
  if (!value) throw new Error("useChat must be used inside ChatProvider");
  return value;
}
