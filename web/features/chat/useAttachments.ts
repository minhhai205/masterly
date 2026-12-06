"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { flushNote } from "@/features/notes/useNoteText";
import {
  AttachmentRefused,
  attachNote,
  discardAttachment,
  MAX_ATTACHMENTS,
  uploadFile,
  type Attachment,
} from "./attachments";

/** Something being attached to the question in the composer. */
export interface PendingAttachment {
  key: string;
  name: string;
  kind: Attachment["kind"];
  state: "uploading" | "ready" | "failed";
  error?: string;
  attachment?: Attachment;
  /** The note it is a copy of, when it is one. */
  noteId?: string;
}

/** What is being attached, at most *limit* of them. */
export function useAttachments(limit = MAX_ATTACHMENTS) {
  const [items, setItems] = useState<PendingAttachment[]>([]);
  const [full, setFull] = useState(false);
  const aborts = useRef(new Map<string, AbortController>());
  const count = useRef(0);
  const current = useRef(items);
  useEffect(() => {
    current.current = items;
  }, [items]);
  useEffect(() => {
    const running = aborts.current;
    return () => running.forEach((abort) => abort.abort());
  }, []);

  const add = useCallback(
    (
      name: string,
      kind: Attachment["kind"],
      send: (signal: AbortSignal) => Promise<Attachment>,
      noteId?: string,
    ) => {
      const key = `a${(count.current += 1)}`;
      const abort = new AbortController();
      aborts.current.set(key, abort);
      const patch = (change: Partial<PendingAttachment>) =>
        setItems((list) => list.map((item) => (item.key === key ? { ...item, ...change } : item)));
      setItems((list) => [...list, { key, name, kind, state: "uploading", noteId }]);
      send(abort.signal)
        .then((attachment) => {
          // Removed while on its way: nobody will send it any more.
          if (abort.signal.aborted) discardAttachment(attachment.id);
          else patch({ state: "ready", attachment, name: attachment.name, kind: attachment.kind });
        })
        .catch((error: unknown) => {
          if (abort.signal.aborted) return;
          patch({
            state: "failed",
            error: error instanceof AttachmentRefused ? error.code : "failed",
          });
        })
        .finally(() => aborts.current.delete(key));
    },
    [],
  );

  const addFiles = useCallback(
    (files: Iterable<File>) => {
      const list = [...files];
      const room = Math.max(0, limit - current.current.length);
      setFull(list.length > room);
      for (const file of list.slice(0, room)) {
        add(file.name, file.type.startsWith("image/") ? "image" : "document", (signal) =>
          uploadFile(file, signal),
        );
      }
    },
    [add, limit],
  );

  /** A copy of note *id* as it is now, what is typed in it saved first. */
  const addNote = useCallback(
    (id: string, name: string) => {
      if (current.current.length >= limit) {
        setFull(true);
        return;
      }
      add(
        name,
        "document",
        async (signal) => {
          await flushNote(id);
          return attachNote(id, signal);
        },
        id,
      );
    },
    [add, limit],
  );

  const remove = useCallback((key: string) => {
    aborts.current.get(key)?.abort();
    const item = current.current.find((candidate) => candidate.key === key);
    if (item?.attachment) discardAttachment(item.attachment.id);
    setItems((list) => list.filter((candidate) => candidate.key !== key));
    setFull(false);
  }, []);

  /** Given up on: nothing will use them. */
  const discardAll = useCallback(() => {
    for (const item of current.current) {
      aborts.current.get(item.key)?.abort();
      if (item.attachment) discardAttachment(item.attachment.id);
    }
    setItems([]);
    setFull(false);
  }, []);

  /** Once sent: they belong to the question now. */
  const clear = useCallback(() => {
    setItems([]);
    setFull(false);
  }, []);

  /** Back into the composer, e.g. when the question was refused. */
  const restore = useCallback((attachments: Attachment[]) => {
    setItems(
      attachments.map((attachment) => ({
        key: `r${attachment.id}`,
        name: attachment.name,
        kind: attachment.kind,
        state: "ready",
        attachment,
      })),
    );
  }, []);

  return { items, full, addFiles, addNote, remove, discardAll, clear, restore };
}
