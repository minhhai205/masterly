import { apiFetch, apiUrl } from "@/lib/api";

/** A model of the group, by its place in the catalog. */
export interface ModelChoice {
  profile_id: string;
  model_id: string;
}

export interface ChatModel extends ModelChoice {
  model_name: string;
  /** The id the provider knows it by. */
  model: string;
  /** Which provider, for its icon. */
  provider: string;
  provider_label: string;
  context_window?: number;
  /** Used when the conversation has none of its own. */
  default: boolean;
}

export async function listModels(): Promise<ChatModel[]> {
  const response = await apiFetch(apiUrl("/api/v1/models"));
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return ((await response.json()) as { models: ChatModel[] }).models;
}

export function sameModel(a: ModelChoice | null, b: ModelChoice | null): boolean {
  return a?.profile_id === b?.profile_id && a?.model_id === b?.model_id;
}
