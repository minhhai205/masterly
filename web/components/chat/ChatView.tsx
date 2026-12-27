"use client";

import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowDown, NotebookPen, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import { NEW, useChat } from "@/features/chat/ChatProvider";
import { NO_SOURCES, withSources } from "@/features/chat/citations";
import {
  liveText,
  siblings,
  sourcesAlong,
  visiblePath,
  type ChatMessage,
} from "@/features/chat/conversation";
import { QuestionCardsContext, readCards, type QuestionCards } from "@/features/chat/question-cards";
import type { StudyAction } from "@/features/chat/protocol";
import { openCard, type CardReply } from "@/features/chat/steps";
import { useAttachments } from "@/features/chat/useAttachments";
import { sessionRoute } from "@/features/learning/api";
import { useAuthStatus } from "@/hooks/useAuthStatus";
import { useChatAutoScroll } from "@/hooks/useChatAutoScroll";
import { ChatNotes, useNotesOpen, type NoteLines } from "@/components/notes/ChatNotes";
import { announceNoteEdited, announceNotesChanged } from "@/features/notes/api";
import { flushNote } from "@/features/notes/useNoteText";
import { Composer } from "./Composer";
import { Answer, LiveAnswer, NoteSelectionChip, Question, StudyMove } from "./MessageItem";
import { RestoreButton } from "./RestoreButton";

/** The longest answer to a card the server takes. */
const MAX_REPLY = 4000;

const chatRoute = (id: string) => `/chat/${id}`;

interface ChatViewProps {
  sessionId?: string;
  /** Where a new conversation is kept until created: `NEW`, or one on a path. */
  newKey?: string;
  /** The page of a conversation, once it has an id. */
  routeFor?: (id: string) => string;
  /** Sent on its own, once: what a button that led here asked for. */
  opening?: { study: StudyAction; content: string };
  /** On a learning path, under the last message while no question is open. */
  onward?: ReactNode;
  /** In place of the greeting above an empty composer. */
  empty?: ReactNode;
  /** At the top of the conversation, above its messages. */
  lead?: ReactNode;
  /** Called each time an answer finishes. */
  onAnswered?: () => void;
  /** Called once *opening* is on its way. */
  onOpened?: () => void;
}

/** One conversation, or the start of a new one when there is no id. */
export function ChatView({
  sessionId,
  newKey = NEW,
  routeFor = chatRoute,
  opening,
  onward,
  empty,
  lead,
  onAnswered,
  onOpened,
}: ChatViewProps) {
  const { t } = useTranslation();
  const router = useRouter();
  const { isOwner } = useAuthStatus();
  const chat = useChat();
  const { open, startNew, connection, dismissRefusal } = chat;
  const createdId = chat.created[newKey] ?? null;
  // Until its own page opens, a conversation just created stays on screen here.
  const id = sessionId ?? createdId ?? newKey;
  const conversation = chat.conversations[id];
  const load = sessionId ? (chat.loads[id] ?? "loading") : "ready";
  const refusal = chat.refusals[id];

  const [draft, setDraft] = useState("");
  const attachments = useAttachments();
  const [atBottom, setAtBottom] = useState(true);
  const content = useRef<HTMLDivElement>(null);
  const [notesOpen, setNotesOpen] = useNotesOpen();
  const [noteLines, setNoteLines] = useState<NoteLines | null>(null);

  useEffect(() => {
    if (sessionId) open(sessionId);
  }, [sessionId, open]);

  // The first question of a new conversation gave it an id: show it there.
  useEffect(() => {
    if (!createdId) return;
    if (!sessionId) router.replace(routeFor(createdId));
    else if (sessionId === createdId) startNew(newKey);
  }, [sessionId, createdId, newKey, routeFor, router, startNew]);

  // A path's conversation opened as an ordinary one belongs on its path's page.
  const pathId = conversation?.pathId;
  const onChatPage = routeFor === chatRoute;
  useEffect(() => {
    if (sessionId && pathId && onChatPage) router.replace(sessionRoute(pathId, sessionId));
  }, [sessionId, pathId, onChatPage, router]);

  useEffect(() => {
    if (connection === "signed_out") router.replace("/login");
  }, [connection, router]);

  // A refused question goes back to the composer, unless something new is there.
  const [seenRefusal, setSeenRefusal] = useState(refusal);
  if (seenRefusal !== refusal) {
    setSeenRefusal(refusal);
    if (refusal && !draft) {
      setDraft(refusal.content);
      attachments.restore(refusal.attachments);
    }
  }

  const path = useMemo(() => (conversation ? visiblePath(conversation) : []), [conversation]);
  const turn = conversation?.turn ?? null;
  const text = turn ? liveText(turn) : "";
  const steps = turn?.steps;
  // Text arriving leaves both unchanged, so finished answers are not drawn again.
  const { messages, selected } = conversation ?? {};
  const sources = useMemo(
    () => sourcesAlong(path),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [messages, selected],
  );
  const waiting = path.some((message) => message.id < 0);
  const busy = Boolean(turn) || waiting;
  const offline = connection !== "open";
  const last = path.at(-1);
  const newestId = conversation ? Math.max(0, ...conversation.messages.map((m) => m.id)) : 0;

  // While an answer is being written it belongs under its question; versions
  // after that question are hidden until it is done.
  const questionIndex = turn ? path.findIndex((message) => message.id === turn.questionId) : -1;

  // A finished answer stays the live one until all of its text has been let out.
  const [seenTurn, setSeenTurn] = useState({ id, turn: turn?.id });
  const [settling, setSettling] = useState<{ turn: string; answer: number } | null>(null);
  if (seenTurn.id !== id || seenTurn.turn !== turn?.id) {
    const finished = seenTurn.id === id && !turn ? seenTurn.turn : undefined;
    setSeenTurn({ id, turn: turn?.id });
    setSettling(
      finished && last?.role === "assistant" && !last.stopped
        ? { turn: finished, answer: last.id }
        : null,
    );
  }
  const settled = useCallback(() => setSettling(null), []);
  const finishing =
    settling && !turn && !waiting && last?.id === settling.answer ? last : undefined;
  const shown =
    questionIndex >= 0
      ? path.slice(0, questionIndex + 1)
      : finishing
        ? path.slice(0, -1)
        : path;

  const hasLive = Boolean(turn || waiting || finishing);
  // The view follows the bottom while it grows, until the reader scrolls up.
  const {
    containerRef: scroller,
    follow,
    scrollToBottom,
    handleScroll,
  } = useChatAutoScroll({
    hasMessages: shown.length > 0 || hasLive,
    isStreaming: hasLive,
    messageCount: path.length,
    lastMessageContent: finishing ? finishing.content : text,
    lastEventCount: (finishing ? finishing.steps : steps)?.length,
  });

  const liveSources = useMemo(
    () =>
      withSources(
        (turn && sources.get(turn.questionId)) || NO_SOURCES,
        steps?.flatMap((step) => step.sources) ?? [],
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [sources, steps, turn?.questionId],
  );

  // A conversation opens at its latest message.
  const loaded = load === "ready" && Boolean(conversation);
  const opened = useRef<string>(undefined);
  useLayoutEffect(() => {
    if (!loaded || opened.current === id) return;
    opened.current = id;
    scrollToBottom();
  }, [id, loaded, scrollToBottom]);

  const measure = useCallback(() => setAtBottom(handleScroll()), [handleScroll]);

  // Text arriving moves the bottom away without any scrolling.
  const hasContent = path.length > 0;
  useEffect(() => {
    if (!content.current) return;
    const observer = new ResizeObserver(measure);
    observer.observe(content.current);
    return () => observer.disconnect();
  }, [hasContent, load, measure]);

  // On a learning path the reader starts at the verdict, or where the lesson begins,
  // not at its end.
  const followStep = useCallback(
    (study?: StudyAction) => {
      const card = study?.question_id && study.action !== "hint" ? study.question_id : "";
      follow(card ? `[data-question="${CSS.escape(card)}"]` : "[data-latest]");
    },
    [follow],
  );

  // What the conversation was opened to do, sent once.
  const openingSent = useRef(false);
  useEffect(() => {
    if (!opening || openingSent.current || connection !== "open" || load !== "ready") return;
    if (busy || (!sessionId && path.length > 0)) return;
    openingSent.current = chat.ask(id, opening.content, [], undefined, opening.study);
    if (openingSent.current) onOpened?.();
  }, [opening, sessionId, connection, load, busy, path.length, chat, id, onOpened]);

  // Going on with the path from outside a card: follow what comes from its start.
  const lastStudy = last?.id !== undefined && last.id < 0 ? last.study : undefined;
  useLayoutEffect(() => {
    if (lastStudy && !lastStudy.question_id) followStep();
  }, [lastStudy, followStep]);

  const turnId = turn?.id;
  const previousTurn = useRef(turnId);
  useEffect(() => {
    const before = previousTurn.current;
    previousTurn.current = turnId;
    if (before && !turnId) onAnswered?.();
  }, [turnId, onAnswered]);

  // The open note goes with each question, with the lines selected in it.
  const { attachNote } = chat;
  const noteId = notesOpen ? (conversation?.noteId ?? null) : null;
  const lines = noteLines && noteLines.noteId === noteId ? noteLines : null;
  useEffect(() => {
    attachNote(
      id,
      noteId
        ? {
            id: noteId,
            ...(lines
              ? { selection: { text: lines.text, first_line: lines.firstLine, last_line: lines.lastLine } }
              : {}),
          }
        : null,
      lines ? { name: lines.name, lines: lines.lastLine - lines.firstLine + 1 } : undefined,
    );
  }, [attachNote, id, noteId, lines]);
  useEffect(() => () => attachNote(id, null), [attachNote, id]);

  // What the tutor changed in a note reaches the editor showing it, once.
  const announced = useRef(new Set<string>());
  useEffect(() => {
    for (const step of steps ?? []) {
      if (step.tool !== "note_edit" || !step.note || step.state === "running") continue;
      const key = `${turnId}:${step.id}`;
      if (announced.current.has(key)) continue;
      announced.current.add(key);
      if (step.note.status === "edited") {
        announceNoteEdited(step.note);
        announceNotesChanged();
      }
    }
  }, [steps, turnId]);

  const asked = Boolean(turn && !turn.stopping && openCard(turn.steps));
  const cardActions =
    turn && asked
      ? {
          sending: turn.reply === "sending",
          refused: turn.reply === "refused",
          offline,
          onReply: (reply: CardReply) => {
            if (chat.reply(id, reply)) follow();
          },
        }
      : undefined;

  // Question cards: the verdict on each, and which one waits. An answer starts
  // the next turn, which brings its verdict.
  const cards = useMemo(() => readCards(path, steps), [path, steps]);
  const questionCards = useMemo<QuestionCards>(
    () => ({
      ...cards,
      canSend: !busy && !offline && !conversation?.archived,
      act: (study, text) => {
        if (!chat.ask(id, text, [], undefined, study)) return false;
        followStep(study);
        return true;
      },
    }),
    [cards, busy, offline, conversation?.archived, chat, id, followStep],
  );

  const send = async () => {
    const content = draft.trim();
    if (!content) return;
    // The tutor reads the note as saved: what was just typed in it goes first.
    if (noteId) await flushNote(noteId);
    if (asked) {
      if (chat.reply(id, { answers: [], text: content.slice(0, MAX_REPLY) })) {
        setDraft("");
        follow();
      }
      return;
    }
    const sent = attachments.items.flatMap((item) => item.attachment ?? []);
    if (chat.ask(id, content, sent)) {
      setDraft("");
      attachments.clear();
      setNoteLines(null);
      follow();
    }
  };
  const regenerate =
    !busy && !offline && !conversation?.archived && last && last.id === newestId
      ? () => {
          follow();
          chat.regenerate(id);
        }
      : undefined;

  const refusalText = refusal
    ? ({
        turn_active: t("The previous answer is still being written."),
        session_archived: t("This conversation is archived."),
        session_not_found: t("This conversation no longer exists."),
        connection_lost: t("The connection was lost before the question was confirmed."),
        server_shutdown: t("The server is restarting. Please try again."),
        attachment_not_found: t("An attachment no longer exists. Please attach it again."),
        path_busy: t("Another conversation of this learning path is still being answered."),
        path_not_found: t("This learning path no longer exists."),
      }[refusal.code] ?? t("The question could not be sent. Please try again."))
    : "";

  const composer = conversation?.archived ? (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--border)] bg-[var(--secondary)] px-4 py-3 text-sm">
      <span className="text-[var(--muted-foreground)]">
        {t("This conversation is archived. Restore it to keep asking.")}
      </span>
      <RestoreButton id={id} />
    </div>
  ) : (
    <div>
      {refusalText && (
        <div
          role="alert"
          className="mb-2 flex items-center justify-between gap-3 rounded-lg bg-[color-mix(in_srgb,var(--destructive)_8%,transparent)] px-3 py-2 text-[13px]"
        >
          <span>
            {refusalText}
            {refusal?.busySessionId && (
              <>
                {" "}
                <Link
                  href={routeFor(refusal.busySessionId)}
                  className="underline underline-offset-4"
                >
                  {t("Open that conversation")}
                </Link>
              </>
            )}
          </span>
          <button
            type="button"
            className="shrink-0 underline underline-offset-4"
            onClick={() => dismissRefusal(id)}
          >
            {t("Close")}
          </button>
        </div>
      )}
      {conversation?.modelReset && (
        <p role="status" className="mb-2 text-center text-xs text-[var(--muted-foreground)]">
          {t("The model you chose is no longer available. The default model is used instead.")}
        </p>
      )}
      {connection === "lost" && (
        <p role="status" className="mb-2 text-center text-xs text-[var(--muted-foreground)]">
          {t("Connection lost. Reconnecting…")}
        </p>
      )}
      {lines && (
        <div className="mb-2 flex items-center gap-1">
          <NoteSelectionChip
            selection={{ name: lines.name, lines: lines.lastLine - lines.firstLine + 1 }}
            className=""
          />
          <button
            type="button"
            onClick={() => setNoteLines(null)}
            aria-label={t("Do not send the selected lines")}
            className="rounded p-1 text-[var(--muted-foreground)] hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
          >
            <X size={13} />
          </button>
        </div>
      )}
      <Composer
        value={draft}
        onChange={setDraft}
        onSend={() => void send()}
        onStop={() => chat.stop(id)}
        model={conversation?.model ?? null}
        onModel={(model) => chat.setModel(id, model)}
        knowledge={conversation?.knowledgeBases}
        onKnowledge={
          pathId || id.startsWith(`${NEW}:`)
            ? undefined
            : (bases) => chat.setKnowledge(id, bases)
        }
        attachments={attachments}
        answering={Boolean(turn)}
        replying={asked}
        stopping={turn?.stopping ?? false}
        disabled={offline || (busy && !asked) || turn?.reply === "sending" || load !== "ready"}
      />
    </div>
  );

  // The note beside the conversation, and the button that opens it.
  const realId = sessionId ?? createdId;
  const withNotes = (screen: ReactNode) => (
    <div className="flex h-full min-h-0">
      <div className="relative min-w-0 flex-1">
        {screen}
        {!notesOpen && (
          <button
            type="button"
            onClick={() => setNotesOpen(true)}
            className="absolute right-3 top-3 z-10 inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2.5 text-[12.5px] font-medium text-[var(--muted-foreground)] shadow-sm transition-colors hover:text-[var(--foreground)]"
          >
            <NotebookPen size={14} strokeWidth={1.8} />
            {t("Note")}
          </button>
        )}
      </div>
      {notesOpen && (
        <ChatNotes
          sessionId={realId}
          // Unknown until the conversation is read: the panel waits rather than showing the list.
          noteId={load === "ready" ? (conversation?.noteId ?? null) : undefined}
          onOpen={(noteId) => chat.setNote(id, noteId)}
          onClose={() => setNotesOpen(false)}
          onSelection={setNoteLines}
        />
      )}
    </div>
  );

  if (load === "not_found" || load === "error") {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
        <p className="text-sm text-[var(--muted-foreground)]">
          {load === "not_found"
            ? t("This conversation does not exist.")
            : t("The conversation could not be loaded.")}
        </p>
        {load === "error" && sessionId ? (
          <button
            type="button"
            className="text-sm underline underline-offset-4"
            onClick={() => chat.reload(sessionId)}
          >
            {t("Try again")}
          </button>
        ) : (
          <Link href="/" className="text-sm underline underline-offset-4">
            {t("Start a new conversation")}
          </Link>
        )}
      </div>
    );
  }

  if (!sessionId && path.length === 0) {
    return withNotes(
      <div className="flex h-full flex-col items-center justify-center px-4 pb-[12vh] sm:px-6">
        <div className="w-full max-w-2xl">
          {empty ?? (
            <h1 className="mb-6 text-center font-serif text-2xl font-semibold tracking-tight">
              {t("What would you like to learn today?")}
            </h1>
          )}
          {composer}
        </div>
      </div>,
    );
  }

  const row = (message: ChatMessage) =>
    !conversation ? null : message.study ? (
      <StudyMove
        key={message.id}
        message={message}
        isOwner={isOwner}
        onRetry={message === last && message.failure?.retryable ? regenerate : undefined}
      />
    ) : message.role === "user" ? (
      <Question
        key={message.id}
        message={message}
        versions={siblings(conversation, message)}
        onSelect={(version) => chat.select(id, version)}
        isOwner={isOwner}
        busy={busy || offline || conversation.archived}
        onEdit={(content) => {
          follow();
          return chat.ask(id, content, message.attachments ?? [], message);
        }}
        onRetry={message === last && message.failure?.retryable ? regenerate : undefined}
      />
    ) : (
      <Answer
        key={message.id}
        message={message}
        versions={siblings(conversation, message)}
        onSelect={(version) => chat.select(id, version)}
        isOwner={isOwner}
        sources={sources.get(message.id)}
        onRegenerate={message === last ? regenerate : undefined}
      />
    );

  return withNotes(
    <QuestionCardsContext.Provider value={questionCards}>
      <div className="flex h-full flex-col">
        <div className="relative min-h-0 flex-1">
          <div
            ref={scroller}
            onScroll={measure}
            className="h-full overflow-y-auto [overflow-anchor:none]"
          >
            <div
              ref={content}
              className="mx-auto w-full max-w-3xl space-y-6 px-4 pb-8 pt-6 sm:px-6"
            >
              {load === "loading" && !conversation && (
                <p role="status" className="text-center text-sm text-[var(--muted-foreground)]">
                  {t("Loading…")}
                </p>
              )}
              {lead}
              {shown.map(row)}
              {!hasLive && !cards.open && !last?.failure && onward}
              {hasLive && (
                <div data-latest>
                  <LiveAnswer
                    key={turn?.id ?? (finishing ? settling?.turn : "waiting")}
                    text={finishing ? finishing.content : text}
                    steps={finishing ? finishing.steps : steps}
                    sources={finishing ? sources.get(finishing.id) : liveSources}
                    cardActions={cardActions}
                    onShown={finishing ? settled : undefined}
                  />
                </div>
              )}
            </div>
          </div>
          {!atBottom && (
            <button
              type="button"
              onClick={scrollToBottom}
              aria-label={t("Scroll to the latest")}
              className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full border border-[var(--border)] bg-[var(--card)] p-2 shadow-md"
            >
              <ArrowDown size={16} />
            </button>
          )}
        </div>
        <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pb-4 sm:px-6">{composer}</div>
      </div>
    </QuestionCardsContext.Provider>,
  );
}
