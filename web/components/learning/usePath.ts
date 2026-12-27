"use client";

import { useCallback, useEffect, useState } from "react";

import {
  announcePathsChanged,
  getPath,
  PathNotFound,
  PATHS_CHANGED,
  type PathDetail,
} from "@/features/learning/api";

type LoadState = "loading" | "ready" | "not_found" | "error";

const POLL_MS = 1500;

/**
 * One path, loaded again whenever paths are announced to have changed and, while
 * it is being built, every moment until it is done.
 */
export function usePath(pathId: string) {
  const [path, setPath] = useState<PathDetail | null>(null);
  const [state, setState] = useState<LoadState>("loading");
  /** Raised after every load, so that a failed one is followed by another. */
  const [loads, setLoads] = useState(0);

  const reload = useCallback(async () => {
    try {
      setPath(await getPath(pathId));
      setState("ready");
    } catch (error) {
      setState((current) =>
        error instanceof PathNotFound ? "not_found" : current === "ready" ? current : "error",
      );
    } finally {
      setLoads((count) => count + 1);
    }
  }, [pathId]);

  useEffect(() => {
    // Loading on mount; the state is set when it returns.
    void reload();
    const onChange = () => void reload();
    window.addEventListener(PATHS_CHANGED, onChange);
    return () => window.removeEventListener(PATHS_CHANGED, onChange);
  }, [reload]);

  const building = Boolean(path?.stage);
  useEffect(() => {
    if (!building) return;
    const timer = window.setTimeout(() => void reload(), POLL_MS);
    return () => window.clearTimeout(timer);
  }, [building, loads, reload]);

  // The lists elsewhere on the page show whether it is being built.
  useEffect(() => {
    if (building) return () => announcePathsChanged();
  }, [building]);

  return { path, state, reload, setPath };
}
