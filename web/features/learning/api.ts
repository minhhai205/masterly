import type { DocumentStage, DocumentStatus } from "@/features/knowledge/api";
import type { StudyAction, StudyGrade, StudyQuestion } from "@/features/chat/protocol";
import { apiFetch, apiUrl } from "@/lib/api";

/** What building a path is doing, in this order; "" when it is not being built. */
export const BUILD_STAGES = [
  "searching",
  "documents",
  "concepts",
  "merging",
  "relating",
  "choosing",
  "arranging",
] as const;
export type BuildStage = (typeof BUILD_STAGES)[number];

/** A path without its outline, as lists show it. */
export interface LearningPath {
  id: string;
  name: string;
  goal: string;
  prior_knowledge: string;
  emoji: string;
  /** A draft waits for the learner to agree to its outline. */
  status: "draft" | "active";
  stage: BuildStage | "";
  /** How far the stage is, 0–100; 0 when the stage does not say. */
  progress: number;
  /** Why the last build stopped: a code the page translates. */
  error: string;
  /** Raised by every change; sent back so that an older page cannot undo a newer one. */
  revision: number;
  parts: number;
  concepts: number;
  session_count: number;
  created_at: number;
  updated_at: number;
}

/** A path in the list, with how far the learner is; null until the outline is approved. */
export interface ListedPath extends LearningPath {
  study: { total: number; passed: number; known: number; due: number } | null;
}

export type ConceptStatus =
  | "new"
  | "learning"
  | "passed"
  | "mastered"
  | "relearn"
  | "later"
  /** The learner says they know it: to be asked about. */
  | "claimed"
  | "known";
export type PartStatus = "new" | "learning" | "passed" | "later" | "known";

/** Where the learner stands on a concept. */
export interface ConceptProgress {
  status: ConceptStatus;
  /** The chance that they know it, 0–1. */
  mastery: number;
  /** The chance that they still remember it, 0–1; null until it is passed. */
  recall: number | null;
  next_review_at: number | null;
  due: boolean;
  /** Questions answered on it. */
  questions: number;
}

export interface StudyProgress {
  concepts: Record<string, ConceptProgress>;
  parts: Record<string, PartStatus>;
  current_part: string | null;
  /** Concepts to review today. */
  due: number;
  next_review_at: number | null;
  reminders: boolean;
  finished: boolean;
}

/** A question answered on a concept, as its card showed it. */
export interface AnsweredQuestion extends StudyGrade {
  purpose: StudyQuestion["purpose"];
  type: StudyQuestion["type"];
  prompt: string;
  options: string[];
  answered_at: number | null;
}

export interface PathDocument {
  id: string;
  library_id: string;
  library: string;
  name: string;
  status: DocumentStatus;
  stage: DocumentStage;
  progress: number;
  error: string;
  /** Where a page found on the web came from; "" for an upload. */
  source_url: string;
}

/** What to grasp of a concept, with the words of the document that say it. */
export interface PathIdea {
  text: string;
  quote: string;
  page: number | null;
  /** The quote is from what was read off a figure, not the document's own words. */
  figure?: boolean;
}

/** Where the documents teach a concept. */
export interface ConceptSource {
  document_id: string;
  library_id: string;
  document: string;
  source_url: string;
  section: string;
  page: number | null;
  quote: string;
}

/** A concept that must be known first, and why. */
export interface Requirement {
  id: string;
  name: string;
  reason: string;
  /** It was put before its place in the documents for this. */
  moved_up: boolean;
}

export interface PathConcept {
  id: string;
  name: string;
  ideas: PathIdea[];
  sources: ConceptSource[];
  requires: Requirement[];
}

export interface PathPart {
  id: string;
  name: string;
  /** What the learner can do after it. */
  objective: string;
  concepts: PathConcept[];
}

/** A concept of the documents left out of the outline; a draft can take it in. */
export interface Candidate {
  id: string;
  name: string;
  ideas: PathIdea[];
  sources: ConceptSource[];
  /** The learner said they know it already. */
  known: boolean;
  /** The names of the concepts in the outline that need it first. */
  needed_by: string[];
}

export interface PathDetail extends LearningPath {
  documents: PathDocument[];
  outline: { parts: PathPart[]; candidates: Candidate[] };
  /** Null until the outline is approved. */
  study: StudyProgress | null;
}

/** A conversation of a path, as the sidebar lists it. */
export interface PathSession {
  id: string;
  title: string;
  updatedAt: number;
  answering: boolean;
  messageCount: number;
  lastMessage: string;
}

export class PathNotFound extends Error {}

/** Refused by the server; `code` is the reason it gave. */
export class PathRefused extends Error {
  constructor(readonly code: string) {
    super(code);
  }
}

const BASE = "/api/v1/learning-paths";
const pathUrl = (id: string, rest = "") => apiUrl(`${BASE}/${encodeURIComponent(id)}${rest}`);

async function json<T>(response: Response): Promise<T> {
  if (response.ok) return (await response.json()) as T;
  if (response.status === 404) throw new PathNotFound();
  const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
  throw new PathRefused(typeof body.detail === "string" ? body.detail : `http_${response.status}`);
}

async function send<T>(url: string, method: string, body?: unknown): Promise<T> {
  return json<T>(
    await apiFetch(url, {
      method,
      ...(body === undefined
        ? {}
        : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
    }),
  );
}

export async function listPaths(): Promise<ListedPath[]> {
  return (await json<{ paths: ListedPath[] }>(await apiFetch(apiUrl(BASE)))).paths;
}

export async function getPath(id: string): Promise<PathDetail> {
  return json(await apiFetch(pathUrl(id)));
}

export interface NewPath {
  goal: string;
  prior_knowledge: string;
  emoji: string;
  /** Documents of the learner's libraries, by id. */
  documents: string[];
  /** False when files are still to be uploaded to it. */
  build: boolean;
}

/** As many documents as a path is built from. */
export const MAX_PATH_DOCUMENTS = 50;

export function createPath(path: NewPath): Promise<PathDetail> {
  return send(apiUrl(BASE), "POST", path);
}

/** Keep one file for the path, in the library *libraryId* or a new one. */
export async function uploadToPath(
  id: string,
  file: File,
  libraryId: string,
): Promise<{ library_id: string; documents: string[]; refused: { name: string; code: string }[] }> {
  const form = new FormData();
  form.append("files", file);
  form.append("library_id", libraryId);
  return json(await apiFetch(pathUrl(id, "/documents"), { method: "POST", body: form }));
}

/** Build the path, or build it again with what the learner changed. */
export function buildPath(
  id: string,
  change: { goal?: string; prior_knowledge?: string; skip_failed?: boolean } = {},
): Promise<PathDetail> {
  return send(pathUrl(id, "/build"), "POST", change);
}

export function stopBuilding(id: string): Promise<PathDetail> {
  return send(pathUrl(id, "/stop"), "POST");
}

/** A part as the learner leaves it; a new one has no id. */
export interface ArrangedPart {
  id: string | null;
  name: string;
  objective: string;
  concepts: string[];
}

export function arrangeOutline(
  id: string,
  revision: number,
  parts: ArrangedPart[],
): Promise<PathDetail> {
  return send(pathUrl(id, "/outline"), "PUT", { revision, parts });
}

/** Take concepts that were left out into the outline, with what they need. */
export function addConcepts(id: string, revision: number, concepts: string[]): Promise<PathDetail> {
  return send(pathUrl(id, "/concepts"), "POST", { revision, concepts });
}

export function approvePath(id: string, revision: number): Promise<PathDetail> {
  return send(pathUrl(id, "/approve"), "POST", { revision });
}

export function renamePath(id: string, name: string): Promise<PathDetail> {
  return send(pathUrl(id), "PATCH", { name });
}

export async function deletePath(id: string): Promise<void> {
  await send(pathUrl(id), "DELETE");
}

export function setReminders(id: string, on: boolean): Promise<StudyProgress> {
  return send(pathUrl(id, "/reminders"), "PUT", { on });
}

/** Forget every answer and review; the outline and the conversations stay. */
export function startOver(id: string): Promise<PathDetail> {
  return send(pathUrl(id, "/start-over"), "POST");
}

export async function answeredQuestions(
  id: string,
  conceptId: string,
): Promise<AnsweredQuestion[]> {
  const url = pathUrl(id, `/concepts/${encodeURIComponent(conceptId)}/questions`);
  return (await json<{ questions: AnsweredQuestion[] }>(await apiFetch(url))).questions;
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
export const sessionRoute = (pathId: string, sessionId: string) =>
  `/paths/${pathId}/sessions/${sessionId}`;

/** What a button asks a conversation of the path to open with. */
export interface StudyRequest {
  action: "continue" | "learn" | "review";
  concept?: string;
  part?: string;
  scope?: StudyAction["scope"];
}

/** A conversation of the path, a new one by default, opened to do *request*. */
export function studyRoute(pathId: string, request: StudyRequest, sessionId = "new"): string {
  const query = new URLSearchParams({ do: request.action });
  if (request.concept) query.set("concept", request.concept);
  if (request.part) query.set("part", request.part);
  if (request.scope) query.set("scope", request.scope);
  return `${sessionRoute(pathId, sessionId)}?${query}`;
}

/** The request in the address of a conversation; undefined when there is none. */
export function readRequest(
  query: Record<string, string | string[] | undefined>,
): StudyRequest | undefined {
  const text = (name: string) => (typeof query[name] === "string" ? query[name] : undefined);
  const action = text("do");
  if (action !== "continue" && action !== "learn" && action !== "review") return undefined;
  return {
    action,
    concept: text("concept"),
    part: text("part"),
    scope: text("scope") === "all" ? "all" : undefined,
  };
}
