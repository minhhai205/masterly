"use client";

import { useEffect, useRef, useState } from "react";

/** Characters a second: the slowest, and the fastest while the model writes. */
const SLOWEST = 40;
const FASTEST = 500;
/** While the model writes, the text on screen trails it by about this long. */
const LAG_SECONDS = 0.8;
/** Once the answer is complete, what is left appears at this pace or within this time. */
const LAST_PACE = 400;
const LAST_SECONDS = 3;
/** Each reveal draws the whole answer again, so a long one is drawn less often. */
const DRAW_MS = 30;
const LONGEST_DRAW_MS = 120;

function pace(left: number, complete: boolean): number {
  return complete
    ? Math.max(LAST_PACE, left / LAST_SECONDS)
    : Math.min(FASTEST, Math.max(SLOWEST, left / LAG_SECONDS));
}

/** Up to `end`, without cutting a character in two. */
function upTo(text: string, end: number): string {
  const code = text.charCodeAt(end - 1);
  return text.slice(0, code >= 0xd800 && code <= 0xdbff ? end - 1 : end);
}

/**
 * The part of a growing answer to show now. Models send text in bursts; this
 * lets it out evenly. What is there at first is shown at once.
 */
export function useReveal(text: string, complete: boolean): string {
  const [length, setLength] = useState(text.length);
  const latest = useRef({ text, shown: text.length });
  const behind = length < text.length;

  useEffect(() => {
    // The model took back a part it had written.
    latest.current.shown = Math.min(latest.current.shown, text.length);
    latest.current.text = text;
  }, [text]);

  useEffect(() => {
    if (!behind) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    let then = performance.now();
    let finalPace = 0;
    const step = (now: number) => {
      const state = latest.current;
      const total = state.text.length;
      const gap = Math.min(LONGEST_DRAW_MS, Math.max(DRAW_MS, total / 100));
      if (now - then >= gap) {
        const left = total - state.shown;
        if (complete && !finalPace) finalPace = pace(left, true);
        const speed = complete ? finalPace : pace(left, false);
        const more = Math.max(1, Math.round((speed * (now - then)) / 1000));
        state.shown = still ? total : Math.min(total, state.shown + more);
        then = now;
        setLength(state.shown);
      }
      if (state.shown < total) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [behind, complete]);

  return behind ? upTo(text, length) : text;
}
