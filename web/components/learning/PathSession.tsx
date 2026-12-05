"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  ChevronsLeft,
  ChevronsRight,
  Compass,
  Flag,
  Sparkles,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import { ChatView } from "@/components/chat/ChatView";
import { newOnPath, useChat } from "@/features/chat/ChatProvider";
import {
  announcePathsChanged,
  asLearningMode,
  ModeRefused,
  pathRoute,
  sessionRoute,
  setSessionMode,
  type LearningMode,
  type LearningRequest,
} from "@/features/learning/api";
import { Emblem } from "./emblems";
import { ModeSwitch } from "./ModeSwitch";
import { ModuleOutline } from "./ModuleOutline";
import { usePath } from "./usePath";

/** What each mode says about itself, and the ways into an empty conversation. */
const MODE_PRESENTATION: Record<
  LearningMode,
  { note: string; title: string; body: string; starters: string[] }
> = {
  outline: {
    note: "Nothing is being taught yet — this mode agrees on what you will learn.",
    title: "Design your outline",
    body: "The tutor reads the materials you chose, asks what you already know, and proposes a route you can change.",
    starters: [
      "Draft an outline from the materials I chose",
      "Ask me a few things first, then propose an outline",
      "I want to talk about how far I need to get",
    ],
  },
  study: {
    note: "",
    // The heading is the knowledge point being learned.
    title: "",
    body: "Your tutor adapts to your answers. Begin with a quick check, an intuitive explanation, or a challenge.",
    starters: [
      "Start with a quick check of what I already know",
      "Teach me from intuition and one concrete example",
      "Give me a challenging question right away",
    ],
  },
};
const STARTER_ICONS = [Compass, Sparkles, Flag];

/** Whether the outline beside a path's conversations is open, for every path. */
const OUTLINE_OPEN_KEY = "masterly.path-outline-open";

/**
 * A conversation on a learning path: the outline on the left, kept current
 * after every answer, and the tutor beside it. On a narrow screen the outline
 * gives its room to the conversation; the path's page shows it there.
 */
export function PathSession({
  pathId,
  sessionId,
  start = false,
  mode: openingMode = "outline",
  request = "",
  point = "",
}: {
  pathId: string;
  sessionId?: string;
  /** A new conversation that opens by asking for the outline. */
  start?: boolean;
  /** What a new conversation opens to do. */
  mode?: LearningMode;
  /** What a learning or review button asked for; it is sent once, in study. */
  request?: LearningRequest | "";
  /** With *request*: the knowledge point to review or to be taught. */
  point?: string;
}) {
  const { t } = useTranslation();
  const router = useRouter();
  const { path, state } = usePath(pathId);
  const chat = useChat();
  const newKey = newOnPath(pathId);
  const id = sessionId ?? chat.created[newKey] ?? newKey;
  const conversation = chat.conversations[id];
  const { setLearningMode } = chat;
  const counts = path?.map.counts;
  const hasOutline = Boolean(counts && counts.total > 0);
  // A new conversation can only open to study an outline that exists.
  const wanted: LearningMode = request ? "study" : openingMode;
  const opensIn: LearningMode = wanted === "study" && !hasOutline ? "outline" : wanted;
  useEffect(() => {
    if (!sessionId && path) setLearningMode(newKey, opensIn);
  }, [sessionId, path, newKey, opensIn, setLearningMode]);
  const mode = asLearningMode(conversation?.learningMode ?? (sessionId ? undefined : opensIn));
  const [modeBusy, setModeBusy] = useState(false);
  const [modeError, setModeError] = useState("");
  const changeMode = (next: LearningMode) => {
    setModeError("");
    if (!sessionId && !chat.created[newKey]) {
      // Nothing said yet: the first question carries it.
      setLearningMode(newKey, next);
      return;
    }
    setModeBusy(true);
    setSessionMode(pathId, id, next)
      .then(() => setLearningMode(id, next))
      .catch((reason: unknown) =>
        setModeError(
          reason instanceof ModeRefused && reason.message
            ? reason.message
            : t("The mode could not be changed"),
        ),
      )
      .finally(() => setModeBusy(false));
  };
  const presentation = MODE_PRESENTATION[mode];
  // What the button that brought the learner here asked for, in the learner's words.
  const asked = (() => {
    if (!path || !request) return undefined;
    const named = path.map.modules
      .flatMap((module) => module.knowledge_points)
      .filter((candidate) => candidate.id === point)
      .map((candidate) => candidate.name);
    if (request === "learn") {
      if (named.length)
        return t("Please tutor me on {{name}}. Teach it to me first, then check that I understood.", {
          name: named[0],
        });
      // Brought back to studying from designing the outline.
      return sessionId && conversation && asLearningMode(conversation.learningMode) === "outline"
        ? t("Let's start learning.")
        : undefined;
    }
    const names = point
      ? named
      : path.reviews
          .filter((review) => review.due)
          .slice(0, 5)
          .map((review) => review.knowledge_point_name);
    if (!names.length) return t("Let's review what I have already learned.");
    return point
      ? t("Let's go over {{items}} again.", { items: names.join(", ") })
      : t("Let's review what is due today: {{items}}.", { items: names.join(", ") });
  })();
  // A new conversation opens by making the request, once it is set to the mode it asks in.
  const opening =
    !path || sessionId || conversation?.learningMode !== opensIn
      ? undefined
      : request
        ? asked
        : start && opensIn === "outline"
          ? t("Use the materials I chose and design the outline for this goal with me.")
          : undefined;

  // In a conversation that exists, the request is sent into it, in study.
  const existingId = sessionId ?? chat.created[newKey];
  const sendInStudy = useCallback(
    async (message: string) => {
      const target = existingId;
      if (!target) return;
      if (asLearningMode(chat.conversations[target]?.learningMode) !== "study") {
        try {
          await setSessionMode(pathId, target, "study");
        } catch (reason) {
          setModeError(
            reason instanceof ModeRefused && reason.message
              ? reason.message
              : t("The mode could not be changed"),
          );
          return;
        }
        setLearningMode(target, "study");
      }
      chat.ask(target, message, []);
    },
    [chat, existingId, pathId, setLearningMode, t],
  );
  const requestSent = useRef(false);
  useEffect(() => {
    if (!sessionId || !request || requestSent.current || !path || !conversation) return;
    if (chat.loads[sessionId] !== "ready" || chat.connection !== "open") return;
    requestSent.current = true;
    // The address forgets the request, so a reload does not send it again.
    router.replace(sessionRoute(pathId, sessionId));
    // An answer being written, or a question waiting here: that comes first.
    if (conversation.turn) return;
    if (path.next.action === "answer_pending" && path.next.session_id === sessionId) return;
    // Sending is the effect: the question goes out over the socket once.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (asked) void sendInStudy(asked);
  }, [sessionId, request, path, conversation, chat.loads, chat.connection, router, pathId, asked, sendInStudy]);
  const answering = Boolean(conversation?.turn);
  const hasMessages = Boolean(conversation?.messages.length);
  const routeFor = useCallback(
    (id: string) => sessionRoute(pathId, id),
    [pathId],
  );
  const [outlineOpen, setOutlineOpen] = useState(true);
  useEffect(() => {
    // Read once on mount: the server has no storage to render from.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOutlineOpen(window.localStorage.getItem(OUTLINE_OPEN_KEY) !== "0");
  }, []);
  const toggleOutline = () =>
    setOutlineOpen((open) => {
      window.localStorage.setItem(OUTLINE_OPEN_KEY, open ? "0" : "1");
      return !open;
    });

  if (state === "not_found") {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
        <p className="text-sm text-[var(--muted-foreground)]">
          {t("This learning path no longer exists.")}
        </p>
        <Link href="/paths" className="text-sm underline underline-offset-4">
          {t("All learning paths")}
        </Link>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-12 shrink-0 items-center gap-3 border-b border-[var(--border)] px-4">
        <Link
          href={pathRoute(pathId)}
          prefetch={false}
          aria-label={t("Back to the learning path")}
          className="rounded-md p-1.5 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
        >
          <ArrowLeft size={16} />
        </Link>
        <Emblem
          value={path?.emoji ?? ""}
          size={16}
          className="shrink-0 text-[var(--primary)]"
        />
        <span className="min-w-0 truncate text-sm font-medium">
          {path?.name ?? ""}
        </span>
        {mode === "study" && path?.next.knowledge_point_name && (
          <>
            <span aria-hidden="true" className="hidden text-[var(--muted-foreground)] sm:inline">
              /
            </span>
            <span className="hidden min-w-0 truncate text-[12.5px] text-[var(--muted-foreground)] sm:inline">
              {path.next.knowledge_point_name}
            </span>
          </>
        )}
        <ModeSwitch
          mode={mode}
          // Designing the outline is offered only while it is being designed;
          // later the tutor changes it when the learner asks.
          modes={mode === "outline" ? ["outline", "study"] : ["study"]}
          onSelect={changeMode}
          disabled={answering || modeBusy}
          className="ml-auto hidden shrink-0 sm:flex"
        />
      </header>
      {(modeError || presentation.note || (mode === "outline" && hasOutline && hasMessages)) && (
        <div className="shrink-0 border-b border-[var(--border)] px-4 py-2 text-[12px] leading-5">
          {modeError ? (
            <p role="alert" className="text-[var(--destructive)]">
              {modeError}
            </p>
          ) : mode === "outline" && hasOutline && hasMessages ? (
            // The outline exists: this conversation has made what it was for.
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="min-w-0 text-[var(--muted-foreground)]">
                <span className="font-medium text-[var(--foreground)]">
                  {t("Your outline is ready — {{count}} knowledge points", {
                    count: counts?.total ?? 0,
                  })}
                </span>{" "}
                {t("Keep refining it here, or start learning when you are ready.")}
              </p>
              <button
                type="button"
                onClick={() => void sendInStudy(t("Let's start learning."))}
                disabled={answering || modeBusy || chat.connection !== "open"}
                className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 text-[12px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50"
              >
                {t("Start learning")}
                <ArrowRight size={13} />
              </button>
            </div>
          ) : (
            <p className="text-[var(--muted-foreground)]">{t(presentation.note)}</p>
          )}
        </div>
      )}
      <div className="flex min-h-0 flex-1">
        <aside
          aria-label={t("Outline")}
          className={`hidden shrink-0 overflow-y-auto border-r border-[var(--border)] transition-[width] duration-200 xl:block ${
            outlineOpen ? "w-[272px] px-5 py-5" : "w-9"
          }`}
        >
          {outlineOpen ? (
            <>
              <div className="mb-3 flex items-center justify-between gap-2">
                <h2 className="text-[12px] font-semibold">{t("Outline")}</h2>
                <div className="flex items-center gap-2">
                  {counts && counts.total > 0 && (
                    <span className="text-[11px] tabular-nums text-[var(--muted-foreground)]">
                      {t("{{mastered}}/{{total}} knowledge points", {
                        mastered: counts.mastered,
                        total: counts.total,
                      })}
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={toggleOutline}
                    aria-label={t("Hide outline")}
                    title={t("Hide outline")}
                    className="flex h-5 w-5 items-center justify-center rounded text-[var(--muted-foreground)] hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
                  >
                    <ChevronsLeft size={14} />
                  </button>
                </div>
              </div>
              {path && counts && counts.total > 0 ? (
                <>
                  <p className="mb-3 text-[11.5px] leading-4 text-[var(--muted-foreground)]">
                    {t("The outline is saved as soon as the tutor designs it.")}
                  </p>
                  <ModuleOutline
                    map={path.map}
                    nextId={path.next.knowledge_point_id}
                  />
                </>
              ) : (
                <p className="text-[12px] leading-5 text-[var(--muted-foreground)]">
                  {t(
                    "No outline yet. It appears here once the tutor designs it with you.",
                  )}
                </p>
              )}
            </>
          ) : (
            <button
              type="button"
              onClick={toggleOutline}
              aria-label={t("Show outline")}
              className="flex h-full w-full flex-col items-center gap-2.5 pt-4 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]/50 hover:text-[var(--foreground)]"
            >
              <ChevronsRight size={16} />
              <span
                className="text-[10px] font-medium uppercase tracking-[0.16em]"
                style={{ writingMode: "vertical-rl" }}
              >
                {t("Outline")}
              </span>
            </button>
          )}
        </aside>
        <div className="min-w-0 flex-1">
          <ChatView
            sessionId={sessionId}
            newKey={newOnPath(pathId)}
            routeFor={routeFor}
            opening={opening}
            empty={
              <div className="mb-6 text-center">
                <h1 className="font-serif text-2xl font-semibold tracking-tight">
                  {mode === "study"
                    ? path?.next.knowledge_point_name || t("Start learning")
                    : t(presentation.title)}
                </h1>
                <p className="mx-auto mt-2 max-w-lg text-sm text-[var(--muted-foreground)]">
                  {t(presentation.body)}
                </p>
                <div className="mx-auto mt-5 grid max-w-2xl gap-2 text-left sm:grid-cols-3">
                  {presentation.starters.map((starter, index) => {
                    const Icon = STARTER_ICONS[index];
                    return (
                      <button
                        key={starter}
                        type="button"
                        onClick={() => chat.ask(id, t(starter), [])}
                        disabled={chat.connection !== "open"}
                        className="rounded-xl border border-[var(--border)] bg-[var(--card)] p-3 text-left transition hover:border-[var(--primary)] disabled:opacity-50"
                      >
                        <Icon size={15} className="text-[var(--primary)]" />
                        <span className="mt-2 block text-xs font-medium leading-5">{t(starter)}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            }
            onAnswered={announcePathsChanged}
          />
        </div>
      </div>
    </div>
  );
}
