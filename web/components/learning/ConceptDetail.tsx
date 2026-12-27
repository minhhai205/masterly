"use client";

import Link from "next/link";
import { ExternalLink, FileText } from "lucide-react";
import { useTranslation } from "react-i18next";

import { baseRoute, extensionOf } from "@/features/knowledge/api";
import type { ConceptSource, PathIdea, Requirement } from "@/features/learning/api";

/** A concept opened: what to grasp of it, what it needs first, where it is taught. */
export function ConceptDetail({
  ideas,
  sources,
  requires = [],
}: {
  ideas: PathIdea[];
  sources: ConceptSource[];
  requires?: Requirement[];
}) {
  const { t } = useTranslation();
  const label = "text-[11px] font-medium text-[var(--muted-foreground)]";
  return (
    <div className="space-y-3 text-[12.5px] leading-5">
      <div>
        <div className={label}>{t("What to grasp")}</div>
        <ul className="mt-1 list-disc space-y-1 pl-4">
          {ideas.map((idea, index) => (
            <li key={index}>
              {idea.text}
              {idea.quote && (
                <span className="block text-[11.5px] italic text-[var(--muted-foreground)]">
                  {idea.figure ? t("From a figure: {{text}}", { text: idea.quote }) : `“${idea.quote}”`}
                </span>
              )}
            </li>
          ))}
        </ul>
      </div>
      {requires.length > 0 && (
        <div>
          <div className={label}>{t("Learn first")}</div>
          <ul className="mt-1 space-y-0.5">
            {requires.map((need) => (
              <li key={need.id}>
                <span className="font-medium">{need.name}</span>
                {need.reason && <span className="text-[var(--muted-foreground)]"> — {need.reason}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div>
        <div className={label}>{t("Taught in")}</div>
        {sources.length === 0 ? (
          <p className="mt-1 text-[var(--muted-foreground)]">
            {t("No document: the model wrote this concept from what it knows.")}
          </p>
        ) : (
          <ul className="mt-1 space-y-1">
            {sources.map((source, index) => (
              <li key={index} className="flex min-w-0 items-center gap-1.5">
                <FileText size={12} className="shrink-0 text-[var(--muted-foreground)]" />
                <Link
                  href={`${baseRoute(source.library_id)}?document=${source.document_id}${source.page ? `&page=${source.page}` : ""}`}
                  prefetch={false}
                  title={source.quote}
                  className="min-w-0 truncate underline-offset-2 hover:underline"
                >
                  {[
                    source.section,
                    source.page
                      ? t(extensionOf(source.document) === "pptx" ? "Slide {{n}}" : "Page {{n}}", { n: source.page })
                      : "",
                    source.document,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </Link>
                {source.source_url && (
                  <a
                    href={source.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={t("Open the web page")}
                    title={source.source_url}
                    className="shrink-0 text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                  >
                    <ExternalLink size={12} />
                  </a>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
