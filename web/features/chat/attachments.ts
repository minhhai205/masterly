import { apiFetch, apiUrl } from "@/lib/api";

/** Something sent with a question, as the server keeps it. */
export interface Attachment {
  id: string;
  kind: "image" | "document" | "conversation";
  name: string;
  size?: number;
  pages?: number;
  truncated?: boolean;
  session_id?: string;
}

export const MAX_ATTACHMENTS = 10;
/** Must match the server: it says so when a file is larger anyway. */
export const MAX_FILE_MB = 20;

/** Files with text to read: what a learning path can be built from. */
export const DOCUMENT_FILES =
  ".pdf,.docx,.pptx,.xlsx,.txt,.md,.markdown,.csv,.tsv,.json,.yaml,.yml,.xml,.html,.tex,.py,.ipynb,.js,.ts,.tsx,.jsx,.java,.kt,.c,.h,.cpp,.hpp,.cs,.go,.rs,.rb,.php,.swift,.r,.sql,.sh,.css,.log";
export const ACCEPTED_FILES = `image/png,image/jpeg,image/webp,image/gif,${DOCUMENT_FILES}`;

const BASE = "/api/v1/attachments";
const MAX_SIDE = 2048;
const SMALL_ENOUGH = 2 * 1024 * 1024;

/** Why something could not be attached; `code` is the server's. */
export class AttachmentRefused extends Error {
  constructor(readonly code: string) {
    super(code);
  }
}

export function attachmentUrl(id: string): string {
  return apiUrl(`${BASE}/${id}`);
}

async function readRecord(response: Response): Promise<Attachment> {
  if (response.ok) return (await response.json()) as Attachment;
  const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
  if (response.status === 413) {
    throw new AttachmentRefused(typeof body.detail === "string" ? body.detail : "too_large");
  }
  throw new AttachmentRefused(typeof body.detail === "string" ? body.detail : "failed");
}

/** A photo made small enough for a model; anything else as it is. */
async function prepared(file: File): Promise<File> {
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) return file;
  if (file.size <= SMALL_ENOUGH) return file;
  try {
    const image = await createImageBitmap(file);
    const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.width * scale));
    canvas.height = Math.max(1, Math.round(image.height * scale));
    const context = canvas.getContext("2d");
    if (!context) return file;
    // JPEG has no transparency.
    context.fillStyle = "#fff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    image.close();
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.88));
    if (!blob || blob.size >= file.size) return file;
    return new File([blob], file.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" });
  } catch {
    return file;
  }
}

export async function uploadFile(file: File, signal: AbortSignal): Promise<Attachment> {
  if (!file.type.startsWith("image/") && file.size > MAX_FILE_MB * 1024 * 1024) {
    throw new AttachmentRefused("too_large");
  }
  const form = new FormData();
  form.append("file", await prepared(file));
  return readRecord(await apiFetch(apiUrl(BASE), { method: "POST", body: form, signal }));
}

export async function attachConversation(id: string, signal: AbortSignal): Promise<Attachment> {
  return readRecord(
    await apiFetch(apiUrl(`${BASE}/conversation`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: id }),
      signal,
    }),
  );
}

/** Drop what was never sent; the server keeps anything a question uses. */
export function discardAttachment(id: string): void {
  void apiFetch(attachmentUrl(id), { method: "DELETE" }).catch(() => undefined);
}
