import { apiFetch, apiUrl } from "@/lib/api";

/** A knowledge base: documents a learner keeps to be searched. */
export interface KnowledgeBase {
  id: string;
  workspace_id: string;
  name: string;
  /** Every folder path, parents included, joined by "/". */
  folders: string[];
  /** The embedding model its chunks were made with, as "provider:model:dimension". */
  embedding_model: string | null;
  created_at: number;
  documents: number;
  ready: number;
  processing: number;
  failed: number;
  /** Its chunks are of another embedding model than the group's now. */
  needs_reprocess: boolean;
}

export type DocumentStatus = "processing" | "ready" | "failed";
/** `concepts` comes after a document is ready: it is being read for what it teaches. */
export type DocumentStage = "" | "reading" | "images" | "chunking" | "embedding" | "concepts";

export interface KnowledgeDocument {
  id: string;
  library_id: string;
  /** "" is the top of the base. */
  folder: string;
  name: string;
  size: number;
  status: DocumentStatus;
  stage: DocumentStage;
  progress: number;
  pages: number | null;
  /** Why it failed: a code the page translates. */
  error: string;
  /** What a ready document left out, by code, with how many. */
  notes: Record<string, number>;
  /** Where a page found on the web came from; "" for an upload. */
  source_url: string;
  /** The learning paths built from it, by name; only where a library lists its documents. */
  used_by?: string[];
  created_at: number;
  updated_at: number;
}

/** What to grasp of a concept, with the words of the document that say it. */
export interface ConceptIdea {
  text: string;
  quote: string;
  page: number | null;
  /** The quote is from what was read off a figure, not the document's own words. */
  figure?: boolean;
}

/** A concept a section teaches (`definition`) or only illustrates (`example`). */
export interface DocumentConcept {
  id: string;
  name: string;
  role: "definition" | "example";
  ideas: ConceptIdea[];
  page: number | null;
  quote: string;
}

export interface DocumentSection {
  id: string;
  title: string;
  page_from: number | null;
  page_to: number | null;
  /** Whether it was read for concepts yet. */
  status: "pending" | "ready" | "failed";
  concepts: DocumentConcept[];
}

export interface BaseDetail {
  base: KnowledgeBase;
  documents: KnowledgeDocument[];
  embedding_ready: boolean;
}

/** A file the server did not take, and why. */
export interface RefusedFile {
  name: string;
  code: string;
}

/** The types a knowledge base takes; must match the server. */
export const DOCUMENT_EXTENSIONS = ["pdf", "docx", "pptx", "txt", "md", "markdown", "png", "jpg", "jpeg"];
export const ACCEPTED_DOCUMENTS = DOCUMENT_EXTENSIONS.map((ext) => `.${ext}`).join(",");
/** Files per upload, as the server takes. */
export const MAX_UPLOAD_FILES = 20;
/** Must match the server: it says so when a file is larger anyway. */
export const MAX_DOCUMENT_MB = 20;
/** Opened in the page; the others are only downloaded. */
const PREVIEWABLE = new Set(["pdf", "txt", "md", "markdown", "png", "jpg", "jpeg"]);
export const IMAGE_EXTENSIONS = new Set(["png", "jpg", "jpeg"]);

const BASE = "/api/v1/knowledge-bases";

/** Refused by the server; `code` is the reason it gave. */
export class KnowledgeRefused extends Error {
  constructor(
    readonly code: string,
    readonly status = 0,
  ) {
    super(code);
  }
}

async function json<T>(response: Response): Promise<T> {
  if (response.ok) return (await response.json()) as T;
  const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
  const code =
    response.status === 404
      ? "not_found"
      : typeof body.detail === "string"
        ? body.detail
        : `http_${response.status}`;
  throw new KnowledgeRefused(code, response.status);
}

function send(path: string, method: string, body?: unknown): Promise<Response> {
  return apiFetch(apiUrl(path), {
    method,
    ...(body === undefined
      ? {}
      : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
}

const baseUrl = (id: string) => `${BASE}/${encodeURIComponent(id)}`;
const documentUrl = (baseId: string, documentId: string) =>
  `${baseUrl(baseId)}/documents/${encodeURIComponent(documentId)}`;

export async function listBases(): Promise<{ bases: KnowledgeBase[]; embedding_ready: boolean }> {
  return json(await apiFetch(apiUrl(BASE)));
}

export async function getBase(id: string): Promise<BaseDetail> {
  return json(await apiFetch(apiUrl(baseUrl(id))));
}

export async function createBase(name: string): Promise<KnowledgeBase> {
  return json(await send(BASE, "POST", { name }));
}

export async function deleteBase(id: string): Promise<void> {
  await json(await send(baseUrl(id), "DELETE"));
}

/** Process every document again with the group's embedding model now. */
export async function reprocessBase(id: string): Promise<void> {
  await json(await send(`${baseUrl(id)}/reprocess`, "POST"));
}

export async function addFolder(baseId: string, path: string): Promise<KnowledgeBase> {
  return json(await send(`${baseUrl(baseId)}/folders`, "POST", { path }));
}

/** Put folder *path*, with all it holds, inside *into* ("" = the top). */
export async function moveFolder(baseId: string, path: string, into: string): Promise<KnowledgeBase> {
  return json(await send(`${baseUrl(baseId)}/folders/move`, "POST", { path, into }));
}

/**
 * Upload files into *folder*. With *paths* (each file's place inside a picked
 * folder) the folder's structure is kept under *folder*.
 */
export async function uploadDocuments(
  baseId: string,
  files: File[],
  folder: string,
  paths?: string[],
): Promise<{ documents: KnowledgeDocument[]; refused: RefusedFile[] }> {
  const form = new FormData();
  files.forEach((file) => form.append("files", file));
  form.append("folder", folder);
  paths?.forEach((path) => form.append("paths", path));
  return json(await apiFetch(apiUrl(`${baseUrl(baseId)}/documents`), { method: "POST", body: form }));
}

export async function moveDocument(
  baseId: string,
  documentId: string,
  folder: string,
): Promise<KnowledgeDocument> {
  return json(await send(`${documentUrl(baseId, documentId)}/move`, "POST", { folder }));
}

export async function retryDocument(baseId: string, documentId: string): Promise<KnowledgeDocument> {
  return json(await send(`${documentUrl(baseId, documentId)}/retry`, "POST"));
}

export async function getConcepts(
  baseId: string,
  documentId: string,
): Promise<{ document: KnowledgeDocument; sections: DocumentSection[] }> {
  return json(await apiFetch(apiUrl(`${documentUrl(baseId, documentId)}/concepts`)));
}

/** Read the sections not read yet, or that failed, for the concepts they teach. */
export async function findConcepts(baseId: string, documentId: string): Promise<void> {
  await json(await send(`${documentUrl(baseId, documentId)}/concepts`, "POST"));
}

export async function deleteDocument(baseId: string, documentId: string): Promise<void> {
  await json(await send(documentUrl(baseId, documentId), "DELETE"));
}

export function documentFileUrl(baseId: string, documentId: string, preview = false): string {
  return apiUrl(`${documentUrl(baseId, documentId)}/file${preview ? "?preview=true" : ""}`);
}

export function extensionOf(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot === -1 ? "" : name.slice(dot + 1).toLowerCase();
}

export function canPreview(document: KnowledgeDocument): boolean {
  return PREVIEWABLE.has(extensionOf(document.name));
}

/** The model name inside an embedding key ("provider:model:dimension"). */
export function embeddingModelName(key: string | null): string {
  if (!key) return "";
  const parts = key.split(":");
  return parts.length >= 3 ? parts.slice(1, -1).join(":") : key;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export const documentsRoute = "/documents";
export const baseRoute = (id: string) => `/documents/${id}`;
