import type { Source, TurnEvent } from "./protocol";

/** A tool the answer used, shown where in the answer it was called. */
export interface ToolStep {
  id: string;
  tool: string;
  /** What was searched for, or the page that was read. */
  input: string;
  offset: number;
  state: "running" | "done" | "failed" | "stopped";
  sources: Source[];
  /** The first-choice search service, when another had to stand in for it. */
  unavailable?: string;
}

const INPUT_OF: Record<string, string> = { web_search: "query", web_fetch: "url" };

/** Apply an event to the steps; anything but a shown tool changes nothing. */
export function applyStep(steps: ToolStep[], event: TurnEvent): ToolStep[] {
  const { metadata } = event;
  const id = metadata.call_id;
  const tool = metadata.tool_name ?? "";
  const argument = INPUT_OF[tool];
  if (!id || !argument) return steps;
  if (event.type === "tool_call") {
    if (steps.some((step) => step.id === id)) return steps;
    return [
      ...steps,
      {
        id,
        tool,
        input: String(metadata.args?.[argument] ?? ""),
        offset: metadata.assistant_content_offset ?? 0,
        state: "running",
        sources: [],
      },
    ];
  }
  if (event.type === "tool_result") {
    return steps.map((step) =>
      step.id === id
        ? {
            ...step,
            state: metadata.success === false ? "failed" : "done",
            sources: metadata.tool_metadata?.sources ?? [],
            unavailable: metadata.tool_metadata?.unavailable,
          }
        : step,
    );
  }
  return steps;
}

/** The steps of a turn that is over: nothing is still running. */
export function settle(steps: ToolStep[]): ToolStep[] {
  return steps.map((step) => (step.state === "running" ? { ...step, state: "stopped" } : step));
}

export type AnswerPart =
  | { kind: "text"; text: string }
  | { kind: "steps"; steps: ToolStep[] };

/** The answer cut where its tools were called, in order. */
export function answerParts(text: string, steps: ToolStep[]): AnswerPart[] {
  // Offsets count characters, not the UTF-16 units of a JavaScript string.
  const characters = Array.from(text);
  const parts: AnswerPart[] = [];
  let from = 0;
  const pushText = (to: number) => {
    const piece = characters.slice(from, to).join("");
    if (piece.trim()) parts.push({ kind: "text", text: piece });
    from = Math.max(from, to);
  };
  for (const step of steps) {
    if (step.offset > from) pushText(Math.min(step.offset, characters.length));
    const last = parts.at(-1);
    if (last?.kind === "steps") last.steps.push(step);
    else parts.push({ kind: "steps", steps: [step] });
  }
  pushText(characters.length);
  return parts;
}
