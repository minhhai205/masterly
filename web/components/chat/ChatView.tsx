"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowDown } from "lucide-react";
import { useTranslation } from "react-i18next";

import { NEW, useChat } from "@/features/chat/ChatProvider";
import { NO_SOURCES, withSources } from "@/features/chat/citations";
import { liveText, siblings, sourcesAlong, visiblePath } from "@/features/chat/conversation";
import { openCard, type CardReply } from "@/features/chat/steps";
import { useAttachments } from "@/features/chat/useAttachments";
import { useAuthStatus } from "@/hooks/useAuthStatus";
import { Composer } from "./Composer";
import { Answer, LiveAnswer, Question } from "./MessageItem";
import { RestoreButton } from "./RestoreButton";

/** Closer to the bottom than this, new text keeps the view at the bottom. */
const FOLLOW_PX = 80;
/** The longest answer to a card the server takes. */
const MAX_REPLY = 4000;

/** One conversation, or the start of a new one when there is no id. */
export function ChatView({ sessionId }: { sessionId?: string }) {
  const { t } = useTranslation();
  const router = useRouter();
  const { isOwner } = useAuthStatus();
  const chat = useChat();
  const { open, startNew, createdId, connection, dismissRefusal } = chat;
  // Until its own page opens, a conversation just created stays on screen here.
  const id = sessionId ?? createdId ?? NEW;
  const conversation = chat.conversations[id];
  const load = sessionId ? (chat.loads[id] ?? "loading") : "ready";
  const refusal = chat.refusals[id];

  const [draft, setDraft] = useState("");
  const attachments = useAttachments();
  const [atBottom, setAtBottom] = useState(true);
  const scroller = useRef<HTMLDivElement>(null);
  const following = useRef(true);

  useEffect(() => {
    if (sessionId) open(sessionId);
  }, [sessionId, open]);

  // The first question of a new conversation gave it an id: show it there.
  useEffect(() => {
    if (!createdId) return;
    if (!sessionId) router.replace(`/chat/${createdId}`);
    else if (sessionId === createdId) startNew();
  }, [sessionId, createdId, router, startNew]);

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
  const shown = questionIndex >= 0 ? path.slice(0, questionIndex + 1) : path;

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

  useLayoutEffect(() => {
    if (following.current) toBottom();
  }, [text, conversation, load, toBottom]);

  const onScroll = () => {
    const element = scroller.current;
    if (!element) return;
    const near = element.scrollHeight - element.scrollTop - element.clientHeight < FOLLOW_PX;
    following.current = near;
    setAtBottom(near);
  };

  const asked = Boolean(turn && !turn.stopping && openCard(turn.steps));
  const cardActions =
    turn && asked
      ? {
          sending: turn.reply === "sending",
          refused: turn.reply === "refused",
          offline,
          onReply: (reply: CardReply) => {
            following.current = true;
            chat.reply(id, reply);
          },
        }
      : undefined;

  const send = () => {
    const content = draft.trim();
    if (!content) return;
    if (asked) {
      if (chat.reply(id, { answers: [], text: content.slice(0, MAX_REPLY) })) {
        setDraft("");
        following.current = true;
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
          <span>{refusalText}</span>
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
          <h1 className="mb-6 text-center font-serif text-2xl font-semibold tracking-tight">
            {t("What would you like to learn today?")}
          </h1>
          {composer}
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <div className="relative min-h-0 flex-1">
        <div ref={scroller} onScroll={onScroll} className="h-full overflow-y-auto">
          <div className="mx-auto w-full max-w-3xl space-y-6 px-4 pb-8 pt-6 sm:px-6">
            {load === "loading" && !conversation && (
              <p role="status" className="text-center text-sm text-[var(--muted-foreground)]">
                {t("Loading…")}
              </p>
            )}
            {conversation &&
              shown.map((message) =>
                message.role === "user" ? (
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
                ),
              )}
            {(turn || waiting) && (
              <LiveAnswer
                text={text}
                steps={steps}
                sources={liveSources}
                cardActions={cardActions}
              />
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
  );
}
