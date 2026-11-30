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

import { listConversations, type ConversationSummary } from "./history-api";

const PAGE = 30;
const MAX_REFRESH = 200;

interface HistoryContextValue {
  items: ConversationSummary[];
  state: "loading" | "ready" | "error";
  hasMore: boolean;
  refresh: () => Promise<void>;
  loadMore: () => Promise<void>;
  /** A conversation just changed: update it and move it to the top. */
  touch: (id: string, change: { title?: string; answering?: boolean }) => void;
  remove: (id: string) => void;
}

const HistoryContext = createContext<HistoryContextValue | null>(null);

/** The conversations of the open learning space, newest activity first. */
export function HistoryProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ConversationSummary[]>([]);
  const [state, setState] = useState<HistoryContextValue["state"]>("loading");
  const [hasMore, setHasMore] = useState(false);
  const loaded = useRef(0);
  // Only the latest request may write, and a reply that a local change overtook
  // is asked for again: it would undo that change.
  const request = useRef(0);
  const changes = useRef(0);

  useEffect(() => {
    loaded.current = items.length;
  }, [items]);

  const refresh = useCallback(async () => {
    const mine = ++request.current;
    const limit = Math.min(MAX_REFRESH, Math.max(PAGE, loaded.current));
    try {
      let seen: number;
      let fresh: ConversationSummary[];
      do {
        seen = changes.current;
        fresh = await listConversations(limit);
        if (mine !== request.current) return;
      } while (seen !== changes.current);
      setItems(fresh);
      setHasMore(fresh.length === limit);
      setState("ready");
    } catch {
      if (mine === request.current) setState((current) => (current === "ready" ? current : "error"));
    }
  }, []);

  const loadMore = useCallback(async () => {
    const mine = ++request.current;
    try {
      const next = await listConversations(PAGE, loaded.current);
      if (mine !== request.current) return;
      setItems((current) => {
        const known = new Set(current.map((item) => item.id));
        return [...current, ...next.filter((item) => !known.has(item.id))];
      });
      setHasMore(next.length === PAGE);
    } catch {
      // The button stays; pressing it again retries.
    }
  }, []);

  const touch = useCallback<HistoryContextValue["touch"]>((id, change) => {
    changes.current += 1;
    setItems((current) => {
      const known = current.find((item) => item.id === id);
      if (!known && !change.answering) return current;
      const next = {
        id,
        title: change.title ?? known?.title ?? "New conversation",
        updatedAt: change.answering ? Date.now() / 1000 : (known?.updatedAt ?? Date.now() / 1000),
        answering: change.answering ?? known?.answering ?? false,
      };
      // Naming a conversation does not move it; asking in it does.
      if (!change.answering) return current.map((item) => (item.id === id ? next : item));
      return [next, ...current.filter((item) => item.id !== id)];
    });
  }, []);

  const remove = useCallback((id: string) => {
    changes.current += 1;
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);

  useEffect(() => {
    void refresh();
    // Another tab may have asked or archived meanwhile.
    const onVisible = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [refresh]);

  const value = useMemo(
    () => ({ items, state, hasMore, refresh, loadMore, touch, remove }),
    [items, state, hasMore, refresh, loadMore, touch, remove],
  );
  return <HistoryContext.Provider value={value}>{children}</HistoryContext.Provider>;
}

export function useHistory(): HistoryContextValue {
  const value = useContext(HistoryContext);
  if (!value) throw new Error("useHistory must be used inside HistoryProvider");
  return value;
}
