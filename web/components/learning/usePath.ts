"use client";

import { useCallback, useEffect, useState } from "react";

import {
  getPath,
  listPathSessions,
  PathNotFound,
  PATHS_CHANGED,
  type LearningPath,
  type PathSession,
} from "@/features/learning/api";

type LoadState = "loading" | "ready" | "not_found" | "error";

/** One path, loaded again whenever paths are announced to have changed. */
export function usePath(pathId: string) {
  const [path, setPath] = useState<LearningPath | null>(null);
  const [state, setState] = useState<LoadState>("loading");

  const reload = useCallback(async () => {
    try {
      setPath(await getPath(pathId));
      setState("ready");
    } catch (error) {
      setState((current) =>
        error instanceof PathNotFound ? "not_found" : current === "ready" ? current : "error",
      );
    }
  }, [pathId]);

  useEffect(() => {
    // Loading on mount; the state is set when it returns.
    void reload();
    const onChange = () => void reload();
    window.addEventListener(PATHS_CHANGED, onChange);
    return () => window.removeEventListener(PATHS_CHANGED, onChange);
  }, [reload]);

  return { path, state, reload, setPath };
}

/** The conversations of a path, newest first. */
export function usePathSessions(pathId: string) {
  const [sessions, setSessions] = useState<PathSession[] | null>(null);
  const [failed, setFailed] = useState(false);

  const reload = useCallback(async () => {
    try {
      setSessions(await listPathSessions(pathId));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [pathId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void reload();
    const onChange = () => void reload();
    window.addEventListener(PATHS_CHANGED, onChange);
    return () => window.removeEventListener(PATHS_CHANGED, onChange);
  }, [reload]);

  return { sessions, failed, reload };
}
