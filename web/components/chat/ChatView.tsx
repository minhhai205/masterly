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
import { ArrowDown } from "lucide-react";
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
import { QuestionCardsContext, type QuestionCards } from "@/features/chat/question-cards";
import { openCard, questionOutcomes, type CardReply } from "@/features/chat/steps";
import { useAttachments } from "@/features/chat/useAttachments";
import { sessionRoute } from "@/features/learning/api";
import { useAuthStatus } from "@/hooks/useAuthStatus";
import { Composer } from "./Composer";
import { Answer, LiveAnswer, Question } from "./MessageItem";
import { RestoreButton } from "./RestoreButton";

/** Closer to the bottom than this counts as at the bottom. */
const BOTTOM_PX = 80;
/** Left above a question brought to the top; the space over the first one. */
const TOP_GAP = 24;
/** The part of the view a long question may keep, so its answer is seen starting. */
const QUESTION_SHARE = 0.4;
/** The longest answer to a card the server takes. */
const MAX_REPLY = 4000;

const chatRoute = (id: string) => `/chat/${id}`;

interface ChatViewProps {
  sessionId?: string;
  /** Where a new conversation is kept until created: `NEW`, or one on a path. */
  newKey?: string;
  /** The page of a conversation, once it has an id. */
  routeFor?: (id: string) => string;
  /** Sent on its own as the first question of a new conversation. */
  opening?: string;
  /** In place of the greeting above an empty composer. */
  empty?: ReactNode;
  /** At the top of the conversation, above its messages. */
  lead?: ReactNode;
  /** Called each time an answer finishes. */
  onAnswered?: () => void;
}

/** One conversation, or the start of a new one when there is no id. */
export function ChatView({
  sessionId,
  newKey = NEW,
  routeFor = chatRoute,
  opening,
  empty,
  lead,
  onAnswered,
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
  const scroller = useRef<HTMLDivElement>(null);
  const exchange = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  /** The next question answered may move the view to it. */
  const following = useRef(true);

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

  useEffect(() => {
    if (!conversation?.title || conversation.title === "New conversation") return;
    const previous = document.title;
    document.title = `${conversation.title} · Masterly`;
    return () => {
      document.title = previous;
    };
  }, [conversation?.title]);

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
  const liveIndex = turn ? questionIndex : path.findIndex((message) => message.id < 0);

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

  // From the last question answered on this screen on, the messages fill at least
  // the view, so that question can stay at the top whatever its answer's length.
  const [exchangeStart, setExchangeStart] = useState({ id, index: -1 });
  if (exchangeStart.id !== id || (liveIndex >= 0 && exchangeStart.index !== liveIndex)) {
    setExchangeStart({ id, index: liveIndex });
  }
  const hasLive = Boolean(turn || waiting || finishing);
  const exchangeIndex = exchangeStart.id === id && exchangeStart.index >= 0 ? exchangeStart.index : shown.length;

  const liveSources = useMemo(
    () =>
      withSources(
        (turn && sources.get(turn.questionId)) || NO_SOURCES,
        steps?.flatMap((step) => step.sources) ?? [],
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [sources, steps, turn?.questionId],
  );

  const toBottom = useCallback((behavior: ScrollBehavior = "auto") => {
    const element = scroller.current;
    element?.scrollTo({ top: element.scrollHeight, behavior });
  }, []);

  const loaded = load === "ready" && Boolean(conversation);
  const live = liveIndex >= 0;
  const opened = useRef<string>(undefined);
  useLayoutEffect(() => {
    if (!loaded) return;
    if (opened.current !== id) {
      opened.current = id;
      following.current = true;
      if (!live) toBottom();
    }
    const element = scroller.current;
    const question = exchange.current?.firstElementChild;
    if (!live || !following.current || !element || !question) return;
    // The text then grows below the question: the view never moves on its own.
    const view = element.getBoundingClientRect();
    const box = question.getBoundingClientRect();
    const top = Math.max(
      box.top - view.top - TOP_GAP,
      box.bottom - view.top - view.height * QUESTION_SHARE,
    );
    element.scrollTop += top;
  }, [id, loaded, live, liveIndex, toBottom]);

  const measure = useCallback(() => {
    const element = scroller.current;
    if (!element) return;
    const near = element.scrollHeight - element.scrollTop - element.clientHeight < BOTTOM_PX;
    following.current = near;
    setAtBottom(near);
  }, []);

  // Text arriving moves the bottom away without any scrolling.
  const hasContent = path.length > 0;
  useEffect(() => {
    if (!content.current) return;
    const observer = new ResizeObserver(measure);
    observer.observe(content.current);
    return () => observer.disconnect();
  }, [hasContent, load, measure]);

  // The question a new conversation opens with, sent once.
  const openingSent = useRef(false);
  useEffect(() => {
    if (!opening || sessionId || openingSent.current || connection !== "open") return;
    if (path.length > 0) return;
    openingSent.current = chat.ask(newKey, opening, []);
  }, [opening, sessionId, connection, path.length, chat, newKey]);

  const turnId = turn?.id;
  const previousTurn = useRef(turnId);
  useEffect(() => {
    const before = previousTurn.current;
    previousTurn.current = turnId;
    if (before && !turnId) onAnswered?.();
  }, [turnId, onAnswered]);

  const asked = Boolean(turn && !turn.stopping && openCard(turn.steps));
  const cardActions =
    turn && asked
      ? {
          sending: turn.reply === "sending",
          refused: turn.reply === "refused",
          offline,
          onReply: (reply: CardReply) => {
            chat.reply(id, reply);
          },
        }
      : undefined;

  // Question cards: what became of each, and answering the newest one, which
  // starts the next turn. An answer arrives in a later turn than its card.
  const questionCards = useMemo<QuestionCards>(() => {
    const allSteps = [...path.flatMap((message) => message.steps ?? []), ...(steps ?? [])];
    const sent = new Map<string, { answer?: string }>();
    for (const message of path) {
      if (message.card) sent.set(message.card.questionId, { answer: message.card.answer });
    }
    const posed = allSteps.filter((step) => step.tool === "mastery_quiz" && step.question);
    const ask = (questionId: string, content: string, answer?: string) => {
      if (!chat.ask(id, content, [], undefined, { questionId, answer })) return false;
      following.current = true;
      return true;
    };
    return {
      outcomes: questionOutcomes(allSteps),
      sent,
      latest: posed.at(-1)?.question?.question_id,
      canSend: !busy && !offline && !conversation?.archived,
      answer: (questionId, text) => ask(questionId, text, text),
      skip: (questionId) => ask(questionId, t("Let's skip this question.")),
    };
  }, [path, steps, busy, offline, conversation?.archived, chat, id, t]);

  const send = () => {
    const content = draft.trim();
    if (!content) return;
    if (asked) {
      if (chat.reply(id, { answers: [], text: content.slice(0, MAX_REPLY) })) {
        setDraft("");
      }
      return;
    }
    const sent = attachments.items.flatMap((item) => item.attachment ?? []);
    if (chat.ask(id, content, sent)) {
      setDraft("");
      attachments.clear();
      following.current = true;
    }
  };
  const regenerate =
    !busy && !offline && !conversation?.archived && last && last.id === newestId
      ? () => {
          following.current = true;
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
      <Composer
        value={draft}
        onChange={setDraft}
        onSend={send}
        onStop={() => chat.stop(id)}
        conversationId={id}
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
    return (
      <div className="flex h-full flex-col items-center justify-center px-4 pb-[12vh] sm:px-6">
        <div className="w-full max-w-2xl">
          {empty ?? (
            <h1 className="mb-6 text-center font-serif text-2xl font-semibold tracking-tight">
              {t("What would you like to learn today?")}
            </h1>
          )}
          {composer}
        </div>
      </div>
    );
  }

  const row = (message: ChatMessage) =>
    !conversation ? null : message.role === "user" ? (
      <Question
        key={message.id}
        message={message}
        versions={siblings(conversation, message)}
        onSelect={(version) => chat.select(id, version)}
        isOwner={isOwner}
        busy={busy || offline || conversation.archived}
        onEdit={(content) => {
          following.current = true;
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

  return (
    <QuestionCardsContext.Provider value={questionCards}>
      <div className="flex h-full flex-col">
        <div className="relative min-h-0 flex-1">
          <div
            ref={scroller}
            data-chat-scroller
            onScroll={measure}
            className="h-full overflow-y-auto [container-type:size] [overflow-anchor:none]"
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
              {shown.slice(0, exchangeIndex).map(row)}
              {(exchangeIndex < shown.length || hasLive) && (
                <div
                  ref={exchange}
                  className={
                    exchangeIndex < shown.length ? "min-h-[calc(100cqh-3.5rem)] space-y-6" : "space-y-6"
                  }
                >
                  {shown.slice(exchangeIndex, exchangeIndex + 1).map(row)}
                  <div
                    className={exchangeIndex < shown.length ? "min-h-[60cqh] space-y-6" : "space-y-6"}
                  >
                    {shown.slice(exchangeIndex + 1).map(row)}
                    {hasLive && (
                      <LiveAnswer
                        key={turn?.id ?? (finishing ? settling?.turn : "waiting")}
                        text={finishing ? finishing.content : text}
                        steps={finishing ? finishing.steps : steps}
                        sources={finishing ? sources.get(finishing.id) : liveSources}
                        cardActions={cardActions}
                        onShown={finishing ? settled : undefined}
                      />
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
          {!atBottom && (
            <button
              type="button"
              onClick={() => toBottom("smooth")}
              aria-label={t("Scroll to the latest")}
              className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full border border-[var(--border)] bg-[var(--card)] p-2 shadow-md"
            >
              <ArrowDown size={16} />
            </button>
          )}
        </div>
        <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pb-4 sm:px-6">{composer}</div>
      </div>
    </QuestionCardsContext.Provider>
  );
}
