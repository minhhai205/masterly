import { apiFetch, apiUrl } from "@/lib/api";
import { NoteRefused } from "./api";

export type EditMode = "rewrite" | "shorten" | "expand" | "none";
export type EditAction = "rewrite" | "shorten" | "expand";
export type EditSource = "knowledge" | "web";

/** One step of a selection edit as it runs. */
export interface EditStep {
  type: "tool_call" | "tool_result" | "content";
  content: string;
  tool: string;
  query: string;
}

const BASE = "/api/v1/notes/ai";

async function refusal(response: Response): Promise<NoteRefused> {
  const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
  return new NoteRefused(typeof body.detail === "string" ? body.detail : `http_${response.status}`, response.status);
}

/**
 * Edit *selected*: *onStep* sees each step as it happens; resolves to the
 * edited text. Throws NoteRefused with the server's code.
 */
export async function editSelection(
  request: {
    selected_text: string;
    instruction: string;
    mode: EditMode;
    tools: EditSource[];
    knowledge_base_id: string | null;
  },
  onStep: (step: EditStep) => void,
  signal?: AbortSignal,
): Promise<string> {
  const response = await apiFetch(apiUrl(`${BASE}/edit-selection`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal,
  });
  if (!response.ok) throw await refusal(response);
  if (!response.body) throw new NoteRefused("failed");

  let result: string | null = null;
  const handle = (raw: string) => {
    let name = "message";
    const data: string[] = [];
    for (const line of raw.split(/\r?\n/)) {
      if (line.startsWith("event:")) name = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (data.length === 0) return;
    const payload = JSON.parse(data.join("\n")) as Record<string, unknown>;
    if (name === "stream") onStep(payload as unknown as EditStep);
    else if (name === "result") result = String(payload.edited_text ?? "");
    else if (name === "error") throw new NoteRefused(String(payload.detail ?? "failed"));
  };

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut = buffer.indexOf("\n\n");
    while (cut !== -1) {
      handle(buffer.slice(0, cut));
      buffer = buffer.slice(cut + 2);
      cut = buffer.indexOf("\n\n");
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) handle(buffer.trim());
  if (result === null) throw new NoteRefused("failed");
  return result;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await apiFetch(apiUrl(`${BASE}/${path}`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw await refusal(response);
  return (await response.json()) as T;
}

/** The whole note, edited as *instruction* asks. */
export async function editWholeNote(request: {
  text: string;
  instruction: string;
  action: EditAction;
  source: EditSource | null;
  knowledge_base_id: string | null;
}): Promise<string> {
  return (await post<{ edited_text: string }>("edit", request)).edited_text;
}

/** The note with its key terms and statements marked inline. */
export async function autoMark(text: string): Promise<string> {
  return (await post<{ marked_text: string }>("automark", { text })).marked_text;
}
