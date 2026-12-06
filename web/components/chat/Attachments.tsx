"use client";

import { FileText, ImageIcon, Loader2, MessagesSquare, TriangleAlert, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import { attachmentUrl, MAX_FILE_MB, type Attachment } from "@/features/chat/attachments";
import type { PendingAttachment } from "@/features/chat/useAttachments";

const ICONS = { image: ImageIcon, document: FileText, conversation: MessagesSquare };
const CHIP =
  "flex min-w-0 max-w-full items-center gap-2 rounded-xl border border-[var(--border)] bg-[var(--card)] px-3 py-1.5 text-[13px]";

/** What a sent question came with. */
export function SentAttachments({ attachments }: { attachments: Attachment[] }) {
  const { t } = useTranslation();
  const images = attachments.filter((item) => item.kind === "image");
  const others = attachments.filter((item) => item.kind !== "image");
  return (
    <div className="mb-1.5 flex max-w-[85%] flex-col items-end gap-1.5">
      {images.length > 0 && (
        <div className="flex flex-wrap justify-end gap-1.5">
          {images.map((image) => (
            <a key={image.id} href={attachmentUrl(image.id)} target="_blank" rel="noopener noreferrer">
              {/* eslint-disable-next-line @next/next/no-img-element -- private, served by the API */}
              <img
                src={attachmentUrl(image.id)}
                alt={image.name}
                loading="lazy"
                className="max-h-48 max-w-full rounded-xl border border-[var(--border)] object-cover"
              />
            </a>
          ))}
        </div>
      )}
      {others.length > 0 && (
        <div className="flex max-w-full flex-wrap justify-end gap-1.5">
          {others.map((item) => {
            const Icon = ICONS[item.kind];
            const content = (
              <>
                <Icon size={14} className="shrink-0 text-[var(--muted-foreground)]" />
                <span className="truncate">{item.name}</span>
                {Boolean(item.pages) && (
                  <span className="shrink-0 text-xs text-[var(--muted-foreground)]">
                    {t("{{n}} pages", { n: item.pages })}
                  </span>
                )}
              </>
            );
            const style = `${CHIP} transition-colors hover:bg-[var(--accent)]`;
            // A copy of a conversation has no original to download.
            return item.kind === "conversation" ? (
              <span key={item.id} className={CHIP}>
                {content}
              </span>
            ) : (
              <a key={item.id} href={attachmentUrl(item.id)} className={style}>
                {content}
              </a>
            );
          })}
        </div>
      )}
    </div>
  );
}

/** What the question being written will come with. */
export function PendingAttachments({
  items,
  onRemove,
}: {
  items: PendingAttachment[];
  onRemove: (key: string) => void;
}) {
  const { t } = useTranslation();
  const problem = useAttachmentProblem();
  return (
    <ul className="flex flex-wrap gap-1.5">
      {items.map((item) => {
        const Icon =
          item.state === "uploading"
            ? Loader2
            : item.state === "failed"
              ? TriangleAlert
              : ICONS[item.kind];
        const failed = item.state === "failed";
        return (
          <li
            key={item.key}
            role={failed ? "alert" : undefined}
            className={`${CHIP} ${failed ? "border-[color-mix(in_srgb,var(--destructive)_45%,var(--border))]" : ""}`}
          >
            <Icon
              size={14}
              className={`shrink-0 ${failed ? "text-[var(--destructive)]" : "text-[var(--muted-foreground)]"} ${
                item.state === "uploading" ? "animate-spin" : ""
              }`}
            />
            <span className="min-w-0">
              <span className="block truncate">{item.name}</span>
              {failed && (
                <span className="block text-xs text-[var(--destructive)]">
                  {problem(item.error)}
                </span>
              )}
            </span>
            <button
              type="button"
              onClick={() => onRemove(item.key)}
              aria-label={t("Remove {{name}}", { name: item.name })}
              className="-mr-1 shrink-0 rounded-md p-0.5 text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
            >
              <X size={13} />
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** Why a file could not be attached, in words. */
export function useAttachmentProblem(): (code: string | undefined) => string {
  const { t } = useTranslation();
  const reasons: Record<string, string> = {
    empty: t("The file is empty."),
    note_empty: t("The note is empty."),
    note_gone: t("The note no longer exists."),
    too_large: t("Larger than {{n}} MB.", { n: MAX_FILE_MB }),
    image_too_large: t("The image is too large."),
    unsupported: t("This kind of file is not supported."),
    unreadable: t("The file could not be read."),
    protected: t("The file is password-protected."),
    no_text: t("No text found. If it is a scan, send it as images."),
  };
  return (code) => reasons[code ?? ""] ?? t("It could not be attached.");
}
