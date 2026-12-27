"use client";

import { useCallback, useEffect, useLayoutEffect, useRef } from "react";

/** Closer to the bottom than this counts as at the bottom. */
export const BOTTOM_PX = 80;
/** After an answer ends, late growth (images, a card) is followed this long. */
const AFTER_ANSWER_MS = 4000;
/** Kept free above what the view stops at. */
const CEILING_GAP = 20;

interface AutoScrollOptions {
  hasMessages: boolean;
  /** An answer is being written. */
  isStreaming: boolean;
  messageCount: number;
  lastMessageContent?: string;
  lastEventCount?: number;
}

/**
 * Keep a conversation pinned to its bottom while it grows.
 *
 * The pin holds while the reader is at the bottom and lets go the moment they
 * scroll up (a wheel or touch gesture, or the position falling below where the
 * pin last put it), so they can read back without being pulled down; coming
 * back near the bottom takes it up again. The container must opt out of the
 * browser's scroll anchoring (`overflow-anchor: none`), or the two fight.
 */
export function useChatAutoScroll({
  hasMessages,
  isStreaming,
  messageCount,
  lastMessageContent,
  lastEventCount,
}: AutoScrollOptions) {
  const containerRef = useRef<HTMLDivElement>(null);
  const shouldAutoScrollRef = useRef(true);
  // Selects what must not scroll out at the top while the view follows the growth.
  const ceilingRef = useRef("");

  /** How far down to go: the bottom, or less to keep the ceiling in view. */
  const target = useCallback((container: HTMLElement) => {
    const ceiling = ceilingRef.current ? container.querySelector(ceilingRef.current) : null;
    if (!ceiling) return container.scrollHeight;
    const top =
      ceiling.getBoundingClientRect().top - container.getBoundingClientRect().top + container.scrollTop;
    return Math.min(container.scrollHeight, Math.max(0, top - CEILING_GAP));
  }, []);

  const pinToBottom = useCallback(() => {
    const container = containerRef.current;
    if (!container) return;
    // Assigned, not animated: set in the same layout pass, so no frame shows
    // new content at the old position.
    container.scrollTop = target(container);
  }, [target]);

  // Every change the page itself sees: a message, text, a step.
  useLayoutEffect(() => {
    if (!hasMessages || !shouldAutoScrollRef.current) return;
    pinToBottom();
  }, [pinToBottom, hasMessages, isStreaming, messageCount, lastMessageContent, lastEventCount]);

  // Growth the page does not see while an answer is written: text let out
  // between deltas, formulas and code laid out, images loading. At most one
  // pin a frame.
  useEffect(() => {
    if (!isStreaming || !hasMessages) return;
    const container = containerRef.current;
    if (!container) return;
    let frame = 0;
    // Where the pin last put the view, and how tall it was. Growth never
    // lowers the position, so a position above it is the reader moving up by
    // scrollbar or keys, unless the content shrank (a card folding up once
    // answered) and the browser moved it.
    let lastPinned: number | null = null;
    let pinnedHeight = 0;
    const movedUp = () =>
      lastPinned !== null &&
      container.scrollTop < lastPinned - 4 &&
      container.scrollHeight >= pinnedHeight;
    const pin = () => {
      frame = 0;
      if (!shouldAutoScrollRef.current) return;
      if (movedUp()) {
        shouldAutoScrollRef.current = false;
        return;
      }
      container.scrollTop = target(container);
      lastPinned = container.scrollTop;
      pinnedHeight = container.scrollHeight;
    };
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(pin);
    };
    const onScroll = () => {
      if (movedUp()) shouldAutoScrollRef.current = false;
    };
    const observer = new MutationObserver(schedule);
    observer.observe(container, { childList: true, subtree: true, characterData: true });
    container.addEventListener("load", schedule, true);
    container.addEventListener("scroll", onScroll, { passive: true });
    schedule();
    return () => {
      observer.disconnect();
      container.removeEventListener("load", schedule, true);
      container.removeEventListener("scroll", onScroll);
      if (frame) cancelAnimationFrame(frame);
    };
  }, [isStreaming, hasMessages, target]);

  // Just after an answer ends, what mounts late (a card, an image) still
  // grows it; follow that briefly, but no longer, or opening a step or a
  // source afterwards would pull the reader down.
  useEffect(() => {
    if (isStreaming || !hasMessages) return;
    const container = containerRef.current;
    if (!container) return;
    let previous = container.scrollHeight;
    let frame = 0;
    const check = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const height = container.scrollHeight;
        if (height > previous && shouldAutoScrollRef.current) pinToBottom();
        previous = height;
      });
    };
    const observer = new MutationObserver(check);
    observer.observe(container, { childList: true, subtree: true });
    container.addEventListener("load", check, true);
    const stop = () => {
      observer.disconnect();
      container.removeEventListener("load", check, true);
      if (frame) cancelAnimationFrame(frame);
    };
    const timer = window.setTimeout(stop, AFTER_ANSWER_MS);
    return () => {
      window.clearTimeout(timer);
      stop();
    };
  }, [hasMessages, isStreaming, pinToBottom]);

  /** Whether the view is at the bottom; reaching it takes the pin up again. */
  const handleScroll = useCallback(() => {
    const container = containerRef.current;
    if (!container) return true;
    const near = container.scrollHeight - container.scrollTop - container.clientHeight < BOTTOM_PX;
    shouldAutoScrollRef.current = near;
    return near;
  }, []);

  // While text pours in, the pin puts the view back at the bottom before a
  // scroll event can tell anything, so an upward gesture lets go at once.
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const release = () => {
      shouldAutoScrollRef.current = false;
    };
    const onWheel = (event: WheelEvent) => {
      if (event.deltaY < 0) release();
    };
    let touchY = 0;
    const onTouchStart = (event: TouchEvent) => {
      touchY = event.touches[0]?.clientY ?? 0;
    };
    const onTouchMove = (event: TouchEvent) => {
      const y = event.touches[0]?.clientY ?? 0;
      if (y - touchY > 4) release();
      touchY = y;
    };
    container.addEventListener("wheel", onWheel, { passive: true });
    container.addEventListener("touchstart", onTouchStart, { passive: true });
    container.addEventListener("touchmove", onTouchMove, { passive: true });
    return () => {
      container.removeEventListener("wheel", onWheel);
      container.removeEventListener("touchstart", onTouchStart);
      container.removeEventListener("touchmove", onTouchMove);
    };
  }, [hasMessages]);

  /** Go to the latest and follow it again. */
  const scrollToBottom = useCallback(() => {
    ceilingRef.current = "";
    shouldAutoScrollRef.current = true;
    pinToBottom();
  }, [pinToBottom]);

  /**
   * Follow the bottom again, as when the reader sends something. With *ceiling*,
   * a selector, the view goes no further than that element: what comes is read from there on.
   */
  const follow = useCallback((ceiling = "") => {
    ceilingRef.current = ceiling;
    shouldAutoScrollRef.current = true;
  }, []);

  return { containerRef, follow, scrollToBottom, handleScroll };
}
