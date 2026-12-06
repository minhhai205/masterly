"use client";

import { useCallback, useEffect, useRef, useState, type FocusEvent } from "react";

/**
 * Expansion state for a collapse-to-icon toolbar button. Expands on hover,
 * keyboard focus or while its menu is open; on leave or close it lingers for
 * ~1.2s before collapsing, so the learner can read the label instead of
 * having it snap shut.
 */
export function useLingerExpand(open: boolean, lingerMs = 1200) {
  const [hovered, setHovered] = useState(false);
  const [keyboardFocused, setKeyboardFocused] = useState(false);
  const [lingering, setLingering] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearTimer = useCallback(() => {
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = null;
  }, []);

  /** Hold the expanded state for `lingerMs` before collapsing. */
  const linger = useCallback(() => {
    clearTimer();
    setLingering(true);
    timerRef.current = setTimeout(() => setLingering(false), lingerMs);
  }, [clearTimer, lingerMs]);

  useEffect(() => clearTimer, [clearTimer]);

  const onMouseEnter = useCallback(() => {
    clearTimer();
    setLingering(false);
    setHovered(true);
  }, [clearTimer]);

  const onMouseLeave = useCallback(() => {
    setHovered(false);
    linger();
  }, [linger]);

  return {
    expanded: hovered || keyboardFocused || open || lingering,
    linger,
    triggerProps: {
      onMouseEnter,
      onMouseLeave,
      onFocus: (event: FocusEvent<HTMLElement>) => {
        setKeyboardFocused(event.currentTarget.matches(":focus-visible"));
      },
      onBlur: () => {
        setKeyboardFocused(false);
        linger();
      },
    },
  };
}
