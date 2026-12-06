/** Pure helpers of the note editor: split ratio, scroll markers, counts. */

export interface ScrollMarker {
  source: number;
  target: number;
}

export function clampPanelRatio(ratio: number, min = 0.18, max = 0.82): number {
  if (!Number.isFinite(ratio)) return 0.5;
  return Math.min(Math.max(min, max), Math.max(Math.min(min, max), ratio));
}

/** The target position matching *sourcePosition*, between the two markers around it. */
export function interpolateScrollMarker(markers: readonly ScrollMarker[], sourcePosition: number): number {
  if (markers.length === 0 || !Number.isFinite(sourcePosition)) return 0;
  const sorted = [...markers].sort((a, b) => a.source - b.source);
  if (sourcePosition <= sorted[0].source) return sorted[0].target;
  const last = sorted[sorted.length - 1];
  if (sourcePosition >= last.source) return last.target;
  for (let index = 1; index < sorted.length; index += 1) {
    const right = sorted[index];
    const left = sorted[index - 1];
    if (sourcePosition > right.source) continue;
    const span = right.source - left.source;
    if (span <= 0) return right.target;
    return left.target + ((right.target - left.target) * (sourcePosition - left.source)) / span;
  }
  return last.target;
}

export function countWords(text: string): number {
  const trimmed = text.trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}

/** What a note is called: its title, else its first line, else *untitled*. */
export function noteName(note: { title: string; heading: string }, untitled: string): string {
  return note.title || note.heading || untitled;
}

const SPLIT_RATIO_KEY = "masterly.notes.split-ratio";
const SYNC_SCROLL_KEY = "masterly.notes.sync-scroll";

export function loadSplitRatio(): number {
  return clampPanelRatio(Number(window.localStorage.getItem(SPLIT_RATIO_KEY) ?? "0.5"));
}

export function saveSplitRatio(ratio: number): void {
  window.localStorage.setItem(SPLIT_RATIO_KEY, String(clampPanelRatio(ratio)));
}

export function loadSyncScroll(): boolean {
  return window.localStorage.getItem(SYNC_SCROLL_KEY) !== "off";
}

export function saveSyncScroll(enabled: boolean): void {
  window.localStorage.setItem(SYNC_SCROLL_KEY, enabled ? "on" : "off");
}
