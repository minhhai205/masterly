import { apiFetch, apiUrl } from "@/lib/api";

export type KnowledgeType = "memory" | "procedure" | "concept" | "design";
export type PointStatus = "new" | "learning" | "mastered";

export interface MapPoint {
  id: string;
  name: string;
  type: KnowledgeType;
  status: PointStatus;
  mastery: number;
  prerequisite_ids: string[];
  topic_source_ids: string[];
}

export interface MapModule {
  id: string;
  name: string;
  /** What the learner can do after it. */
  objective: string;
  order: number;
  mastered: number;
  total: number;
  knowledge_points: MapPoint[];
}

export interface PathMap {
  name: string;
  counts: { mastered: number; learning: number; new: number; total: number };
  complete: boolean;
  modules: MapModule[];
}

export interface NextStep {
  action: "answer_pending" | "review" | "probe" | "teach" | "practice" | "assess" | "complete";
  module_name: string;
  knowledge_point_id: string;
  knowledge_point_name: string;
  reason: string;
  /** On `answer_pending`: the conversation the open question was posed in. */
  session_id?: string;
}

/** What a conversation of a path is doing: designing, learning or reviewing. */
export type LearningMode = "outline" | "study" | "review";
export const LEARNING_MODES: LearningMode[] = ["outline", "study", "review"];
/** Modes that cannot be entered yet: review comes with the review plan. */
export const UNAVAILABLE_MODES = new Set<LearningMode>(["review"]);

export function asLearningMode(value: unknown): LearningMode {
  return LEARNING_MODES.includes(value as LearningMode) ? (value as LearningMode) : "outline";
}

/** Why the mode was not changed, in the words the server gave. */
export class ModeRefused extends Error {}

/** Change what a conversation of the path is doing. */
export async function setSessionMode(
  pathId: string,
  sessionId: string,
  mode: LearningMode,
): Promise<void> {
  const response = await apiFetch(
    apiUrl(`${BASE}/${encodeURIComponent(pathId)}/sessions/${encodeURIComponent(sessionId)}/mode`),
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    },
  );
  if (response.status === 409) {
    const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
    throw new ModeRefused(typeof body.detail === "string" ? body.detail : "");
  }
  await json(response);
}

export interface LearnerProfile {
  prior_knowledge: string;
  target_level: string;
  time_budget: string;
  preferences: string;
  teaching_strategy: "probe_first" | "teach_first";
  notes: string;
}

export interface PathSource {
  id: string;
  kind: string;
  label: string;
  available: boolean;
}

export interface LearningPath {
  id: string;
  name: string;
  goal: string;
  emoji: string;
  revision: number;
  sources: PathSource[];
  map: PathMap;
  next: NextStep;
  learner_profile: LearnerProfile | null;
  session_count: number;
  updated_at: number;
}

/** A conversation of a path, as its page lists it. */
export interface PathSession {
  id: string;
  title: string;
  updatedAt: number;
  answering: boolean;
  messageCount: number;
  lastMessage: string;
}

export class PathNotFound extends Error {}

const BASE = "/api/v1/learning-paths";

async function json<T>(response: Response): Promise<T> {
  if (response.status === 404) throw new PathNotFound();
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return (await response.json()) as T;
}

export async function listPaths(): Promise<LearningPath[]> {
  return (await json<{ paths: LearningPath[] }>(await apiFetch(apiUrl(BASE)))).paths;
}

export async function getPath(id: string): Promise<LearningPath> {
  return json(await apiFetch(apiUrl(`${BASE}/${encodeURIComponent(id)}`)));
}

/** A file uploaded for the path, or a past conversation (copied as it reads now). */
export interface SourceChoice {
  kind: "file" | "chat";
  id: string;
}

/** As many as a path keeps. */
export const MAX_SOURCES = 16;

export async function createPath(
  goal: string,
  emoji: string,
  sources: SourceChoice[] = [],
): Promise<LearningPath> {
  return json(
    await apiFetch(apiUrl(BASE), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ goal, emoji, sources }),
    }),
  );
}

/** One module as edited by hand; a new module or point has no id. */
export interface ModuleEdit {
  id?: string;
  name: string;
  objective: string;
  knowledge_points: {
    id?: string;
    name: string;
    type: KnowledgeType;
    prerequisite_ids: string[];
    topic_source_ids: string[];
  }[];
}

/**
 * Why an edited outline was not saved: `stale` (it changed meanwhile), `path_busy`
 * (a conversation of the path is being answered) or `invalid` (with the reason).
 */
export class OutlineRefused extends Error {
  constructor(
    readonly code: "stale" | "path_busy" | "invalid",
    message: string = code,
  ) {
    super(message);
  }
}

/** The whole outline, saved only if the path is still at *revision*. */
export async function editOutline(
  id: string,
  revision: number,
  modules: ModuleEdit[],
): Promise<LearningPath> {
  const response = await apiFetch(apiUrl(`${BASE}/${encodeURIComponent(id)}/outline`), {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ revision, modules }),
  });
  if (response.status === 409 || response.status === 422) {
    const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
    const detail = typeof body.detail === "string" ? body.detail : "";
    if (response.status === 409) {
      throw new OutlineRefused(detail === "stale" ? "stale" : "path_busy");
    }
    throw new OutlineRefused("invalid", detail);
  }
  return json(response);
}

/** An empty name gives the path back its derived one. */
export async function renamePath(id: string, name: string): Promise<LearningPath> {
  return json(
    await apiFetch(apiUrl(`${BASE}/${encodeURIComponent(id)}`), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }),
  );
}

export async function deletePath(id: string): Promise<void> {
  await json(await apiFetch(apiUrl(`${BASE}/${encodeURIComponent(id)}`), { method: "DELETE" }));
}

interface StoredSession {
  id: string;
  title: string;
  updated_at: number;
  active_turn_id: string;
  message_count?: number;
  last_message?: string;
}

export async function listPathSessions(pathId: string): Promise<PathSession[]> {
  const url = apiUrl(`/api/v1/sessions?path_id=${encodeURIComponent(pathId)}&limit=200`);
  const { sessions } = await json<{ sessions: StoredSession[] }>(await apiFetch(url));
  return sessions.map((session) => ({
    id: session.id,
    title: session.title,
    updatedAt: session.updated_at,
    answering: Boolean(session.active_turn_id),
    messageCount: session.message_count ?? 0,
    lastMessage: session.last_message ?? "",
  }));
}

/** Pages that show paths listen for this to load them again. */
export const PATHS_CHANGED = "masterly:learning-paths-changed";

export function announcePathsChanged(): void {
  window.dispatchEvent(new Event(PATHS_CHANGED));
}

export const pathRoute = (id: string) => `/paths/${id}`;
/** A new conversation on the path; it opens to design the outline unless told otherwise. */
export const newSessionRoute = (pathId: string, mode: LearningMode = "outline") =>
  `/paths/${pathId}/sessions/new${mode === "outline" ? "" : `?mode=${mode}`}`;
export const sessionRoute = (pathId: string, sessionId: string) =>
  `/paths/${pathId}/sessions/${sessionId}`;
