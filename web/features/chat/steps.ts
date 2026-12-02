import type { AskCard, Source, TurnEvent } from "./protocol";

/** A tool the answer used, shown where in the answer it was called. */
export interface ToolStep {
  id: string;
  tool: string;
  /** The call, as the model names it. */
  callId: string;
  /** What was searched for, or the page that was read. */
  input: string;
  offset: number;
  state: "running" | "done" | "failed" | "stopped";
  sources: Source[];
  /** The first-choice search service, when another had to stand in for it. */
  unavailable?: string;
  /** On `read_attachment`: what was read. */
  attachment?: string;
  /** On `ask_user`. The card is being written while the step runs. */
  card?: AskCard;
  reply?: CardReply;
}

/** What the learner answered: each question, or everything in one text. */
export interface CardReply {
  answers: { questionId: string; text: string }[];
  text: string;
}

const ASK = "ask_user";
const INPUT_OF: Record<string, string> = {
  web_search: "query",
  web_fetch: "url",
  read_attachment: "source",
  [ASK]: "intro",
  // The tutor's tools on a learning path; what they read or change is the path.
  mastery_status: "",
  mastery_profile: "",
  mastery_build: "",
  mastery_revise: "",
};

/** The tutor's own tools, shown as what they did to the path. */
export const TUTOR_TOOLS = new Set(["mastery_status", "mastery_profile", "mastery_build", "mastery_revise"]);

/** A draft knows only the first part of the id its call is dispatched under. */
function callKey(id: string): string {
  return id.split("|", 1)[0];
}

/**
 * Apply an event to the steps; anything but a shown tool changes nothing.
 * `written` is how much of the answer there is so far.
 */
export function applyStep(steps: ToolStep[], event: TurnEvent, written = 0): ToolStep[] {
  const { metadata } = event;
  if (metadata.ask_user_resolved) {
    const reply = { answers: metadata.answers ?? [], text: metadata.reply_preview ?? "" };
    return steps.map((step) =>
      step.tool === ASK && step.callId === metadata.ask_user_tool_call_id
        ? { ...step, reply }
        : step,
    );
  }
  if (metadata.ask_user_draft) {
    const id = `draft:${metadata.draft_call_id ?? ""}`;
    const card = metadata.ask_user_draft;
    if (steps.some((step) => step.id === id)) {
      return steps.map((step) => (step.id === id ? { ...step, card } : step));
    }
    return [
      ...steps,
      {
        id,
        tool: ASK,
        callId: metadata.draft_call_id ?? "",
        input: "",
        offset: written,
        state: "running",
        sources: [],
        card,
      },
    ];
  }
  const id = metadata.call_id;
  const tool = metadata.tool_name ?? "";
  const argument = INPUT_OF[tool];
  if (!id || argument === undefined) return steps;
  if (event.type === "tool_call") {
    if (steps.some((step) => step.id === id)) return steps;
    const callId = metadata.tool_call_id ?? "";
    const isDraft = (step: ToolStep) => step.id.startsWith("draft:");
    const draft = steps.find((step) => isDraft(step) && step.callId === callKey(callId));
    return [
      // One card at a time: a draft of any other never becomes a question.
      ...(tool === ASK ? steps.filter((step) => !isDraft(step)) : steps),
      {
        id,
        tool,
        callId,
        input: argument ? String(metadata.args?.[argument] ?? "") : "",
        offset: metadata.assistant_content_offset ?? 0,
        state: "running",
        sources: [],
        card: draft?.card,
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
            attachment: metadata.tool_metadata?.attachment,
            card: metadata.tool_metadata?.ask_user,
          }
        : step,
    );
  }
  return steps;
}

/** The steps of a turn that is over: nothing is still running. */
export function settle(steps: ToolStep[]): ToolStep[] {
  return steps
    .filter((step) => !step.id.startsWith("draft:"))
    .map((step) => (step.state === "running" ? { ...step, state: "stopped" } : step));
}

/** The card a running turn waits on. */
export function openCard(steps: ToolStep[]): ToolStep | undefined {
  return steps.findLast((step) => step.card && step.state === "done" && !step.reply);
}

export type AnswerPart =
  | { kind: "text"; text: string }
  | { kind: "steps"; steps: ToolStep[] }
  | { kind: "card"; step: ToolStep; card: AskCard };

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
    if (step.tool === ASK) {
      // Without a card the questions were malformed and nobody was asked.
      if (step.card) parts.push({ kind: "card", step, card: step.card });
      continue;
    }
    const last = parts.at(-1);
    if (last?.kind === "steps") last.steps.push(step);
    else parts.push({ kind: "steps", steps: [step] });
  }
  pushText(characters.length);
  return parts;
}
