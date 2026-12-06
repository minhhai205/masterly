"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronRight } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Emblem } from "@/components/learning/emblems";
import {
  announcePathsChanged,
  listPaths,
  listPathSessions,
  pathRoute,
  PATHS_CHANGED,
  sessionRoute,
  type LearningPath,
  type PathSession,
} from "@/features/learning/api";
import { ConversationMenu, TitleInput, useConversationActions } from "./ConversationMenu";

/** Groups folded shut, kept across visits. */
const FOLDED_KEY = "masterly.sidebar-folded-paths";
/** Conversations a group shows before "Show more". */
const SHOWN = 5;

interface Group {
  path: LearningPath;
  sessions: PathSession[];
}

function readFolded(): Set<string> {
  try {
    const stored: unknown = JSON.parse(
      window.localStorage.getItem(FOLDED_KEY) ?? "[]",
    );
    return new Set(Array.isArray(stored) ? stored.map(String) : []);
  } catch {
    return new Set();
  }
}

/**
 * The conversations of each learning path, grouped under its name at the top of
 * the conversation list; the ordinary ones follow. A path with no conversation
 * yet has no group.
 */
export function PathGroups({
  onNavigate,
  onProblem,
}: {
  onNavigate?: () => void;
  onProblem: (message: string) => void;
}) {
  const { t } = useTranslation();
  const pathname = usePathname();
  const [groups, setGroups] = useState<Group[]>([]);
  const [folded, setFolded] = useState<Set<string>>(new Set());
  const [opened, setOpened] = useState<Set<string>>(new Set());

  const load = useCallback(async () => {
    try {
      const paths = await listPaths();
      const loaded = await Promise.all(
        paths.map(async (path) => ({
          path,
          sessions: path.session_count ? await listPathSessions(path.id) : [],
        })),
      );
      setGroups(loaded.filter((group) => group.sessions.length > 0));
    } catch {
      // The groups stay as they were; the paths page says what went wrong.
    }
  }, []);

  useEffect(() => {
    // Loading on mount; the state is set when it returns.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setFolded(readFolded());
    void load();
    const onChange = () => void load();
    window.addEventListener(PATHS_CHANGED, onChange);
    return () => window.removeEventListener(PATHS_CHANGED, onChange);
  }, [load]);

  const toggle = (id: string) =>
    setFolded((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      window.localStorage.setItem(FOLDED_KEY, JSON.stringify([...next]));
      return next;
    });

  if (groups.length === 0) return null;
  return (
    <ul className="space-y-0.5 pb-1">
      {groups.map(({ path, sessions }) => {
        const shut = folded.has(path.id);
        const href = pathRoute(path.id);
        const shown = opened.has(path.id) ? sessions : sessions.slice(0, SHOWN);
        return (
          <li key={path.id}>
            <div
              className={`flex items-center rounded-md transition-colors ${
                pathname === href
                  ? "bg-[var(--accent)]"
                  : "hover:bg-background/60"
              }`}
            >
              <button
                type="button"
                onClick={() => toggle(path.id)}
                aria-expanded={!shut}
                aria-label={t(
                  shut
                    ? "Show conversations of {{name}}"
                    : "Hide conversations of {{name}}",
                  {
                    name: path.name,
                  },
                )}
                className="shrink-0 rounded p-1.5 pl-2 text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              >
                <ChevronRight
                  size={13}
                  className={`transition-transform ${shut ? "" : "rotate-90"}`}
                />
              </button>
              <Link
                href={href}
                prefetch={false}
                onClick={onNavigate}
                title={path.name}
                aria-current={pathname === href ? "page" : undefined}
                className="flex min-h-8 min-w-0 flex-1 items-center gap-2 py-1.5 pr-2 text-[13.5px] font-medium text-foreground/90"
              >
                <Emblem
                  value={path.emoji}
                  done={path.map.complete}
                  size={14}
                  className="shrink-0 text-[var(--muted-foreground)]"
                />
                <span className="truncate">{path.name}</span>
              </Link>
            </div>
            {!shut && (
              <ul className="ml-[18px] space-y-0.5 border-l border-[var(--border)] pl-1.5">
                {shown.map((session) => (
                  <SessionRow
                    key={session.id}
                    pathId={path.id}
                    session={session}
                    active={pathname === sessionRoute(path.id, session.id)}
                    onNavigate={onNavigate}
                    onProblem={onProblem}
                  />
                ))}
                {sessions.length > SHOWN && (
                  <li>
                    <button
                      type="button"
                      onClick={() =>
                        setOpened((previous) => {
                          const next = new Set(previous);
                          if (next.has(path.id)) next.delete(path.id);
                          else next.add(path.id);
                          return next;
                        })
                      }
                      className="w-full rounded-md px-2 py-1 text-left text-xs text-[var(--muted-foreground)] hover:bg-background/60 hover:text-[var(--foreground)]"
                    >
                      {opened.has(path.id) ? t("Show less") : t("Show more")}
                    </button>
                  </li>
                )}
              </ul>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** A conversation of a path: renamed or deleted here, archived never. */
function SessionRow({
  pathId,
  session,
  active,
  onNavigate,
  onProblem,
}: {
  pathId: string;
  session: PathSession;
  active: boolean;
  onNavigate?: () => void;
  onProblem: (message: string) => void;
}) {
  const { t } = useTranslation();
  const actions = useConversationActions({
    id: session.id,
    active,
    leaveTo: pathRoute(pathId),
    onProblem,
    onChanged: announcePathsChanged,
  });
  const title = session.title === "New conversation" ? t("New conversation") : session.title;
  return (
    <li
      className={`group flex items-center rounded-md transition-colors ${
        active ? "bg-[var(--accent)]" : "hover:bg-background/60"
      } ${actions.busy ? "opacity-60" : ""}`}
    >
      {actions.editing ? (
        <TitleInput initial={title} onSave={actions.saveTitle} onCancel={actions.cancelRename} />
      ) : (
        <Link
          href={sessionRoute(pathId, session.id)}
          prefetch={false}
          onClick={onNavigate}
          title={title}
          aria-current={active ? "page" : undefined}
          className={`flex min-h-8 min-w-0 flex-1 items-center gap-2 py-1.5 pl-2 pr-1 text-[13px] ${
            active ? "font-medium text-[var(--foreground)]" : "text-foreground/85"
          }`}
        >
          <span className="truncate">{title}</span>
          {session.answering && (
            <span
              role="img"
              aria-label={t("Answering")}
              className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-[var(--primary)]"
            />
          )}
        </Link>
      )}
      {!actions.editing && (
        <ConversationMenu onRename={actions.startRename} onDelete={() => void actions.remove()} />
      )}
    </li>
  );
}
