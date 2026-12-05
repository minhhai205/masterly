"use client";

import { useState } from "react";

import type { KnowledgeBase, KnowledgeDocument } from "@/features/knowledge/api";
import { DocumentPreview } from "./DocumentPreview";
import { DocumentTree } from "./DocumentTree";

interface FilesTabProps {
  base: KnowledgeBase;
  documents: KnowledgeDocument[];
  onChanged: () => Promise<void>;
  onAdd: () => void;
  /** Selected at first, shown at this page. */
  openDocument?: string;
  openPage?: number;
}

/** The documents on the left, the selected one on the right; on phones one at a time. */
export function FilesTab({
  base,
  documents,
  onChanged,
  onAdd,
  openDocument,
  openPage,
}: FilesTabProps) {
  const [selectedId, setSelectedId] = useState<string | null>(openDocument ?? null);
  const [listCollapsed, setListCollapsed] = useState(false);
  const selected = documents.find((document) => document.id === selectedId) ?? null;

  return (
    <div className="flex h-full min-h-0">
      <aside
        className={`h-full w-[300px] shrink-0 border-r border-[var(--border)] bg-[var(--card)]/40 max-md:w-full max-md:border-r-0 ${
          listCollapsed ? "md:hidden" : ""
        } ${selected ? "max-md:hidden" : ""}`}
      >
        <DocumentTree
          base={base}
          documents={documents}
          selectedId={selected?.id ?? null}
          onSelect={setSelectedId}
          onChanged={onChanged}
          onAdd={onAdd}
        />
      </aside>
      <section className={`min-h-0 min-w-0 flex-1 ${selected ? "" : "max-md:hidden"}`}>
        <DocumentPreview
          baseId={base.id}
          document={selected}
          page={selected && selected.id === openDocument ? openPage : undefined}
          listCollapsed={listCollapsed}
          onToggleList={() => setListCollapsed((value) => !value)}
          onBack={() => setSelectedId(null)}
        />
      </section>
    </div>
  );
}
