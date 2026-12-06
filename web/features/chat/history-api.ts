import { apiFetch, apiUrl } from "@/lib/api";

/** A conversation as listed, without its messages. */
export interface ConversationSummary {
  id: string;
  title: string;
  updatedAt: number;
  answering: boolean;
}

interface StoredSummary {
  id: string;
  title: string;
  updated_at: number;
  active_turn_id: string;
}

export class ConversationBusy extends Error {}

const BASE = "/api/v1/sessions";

async function list(path: string, limit: number, offset: number): Promise<ConversationSummary[]> {
  const response = await apiFetch(apiUrl(`${path}?limit=${limit}&offset=${offset}`));
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const { sessions } = (await response.json()) as { sessions: StoredSummary[] };
  return sessions.map((session) => ({
    id: session.id,
    title: session.title,
    updatedAt: session.updated_at,
    answering: Boolean(session.active_turn_id),
  }));
}

export function listConversations(limit: number, offset = 0): Promise<ConversationSummary[]> {
  return list(BASE, limit, offset);
}

export function listArchived(limit: number, offset = 0): Promise<ConversationSummary[]> {
  return list(`${BASE}/archived`, limit, offset);
}

/** The title as saved. */
export async function renameConversation(id: string, title: string): Promise<string> {
  const response = await apiFetch(apiUrl(`${BASE}/${encodeURIComponent(id)}`), {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return ((await response.json()) as { title: string }).title;
}

/** Rejects with `ConversationBusy` while an answer is being written. */
export async function deleteConversation(id: string): Promise<void> {
  const response = await apiFetch(apiUrl(`${BASE}/${encodeURIComponent(id)}`), {
    method: "DELETE",
  });
  if (response.status === 409) throw new ConversationBusy();
  if (!response.ok && response.status !== 404) throw new Error(`HTTP ${response.status}`);
}

export async function setArchived(id: string, archived: boolean): Promise<void> {
  const action = archived ? "archive" : "restore";
  const response = await apiFetch(apiUrl(`${BASE}/${encodeURIComponent(id)}/${action}`), {
    method: "POST",
  });
  if (response.status === 409) throw new ConversationBusy();
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
}
