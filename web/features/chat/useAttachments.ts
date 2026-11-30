"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  AttachmentRefused,
  attachConversation,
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
}

export function useAttachments() {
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
    ) => {
      const key = `a${(count.current += 1)}`;
      const abort = new AbortController();
      aborts.current.set(key, abort);
      const patch = (change: Partial<PendingAttachment>) =>
        setItems((list) => list.map((item) => (item.key === key ? { ...item, ...change } : item)));
      setItems((list) => [...list, { key, name, kind, state: "uploading" }]);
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
      const room = Math.max(0, MAX_ATTACHMENTS - current.current.length);
      setFull(list.length > room);
      for (const file of list.slice(0, room)) {
        add(file.name, file.type.startsWith("image/") ? "image" : "document", (signal) =>
          uploadFile(file, signal),
        );
      }
    },
    [add],
  );

  const addConversation = useCallback(
    (id: string, title: string) => {
      setFull(current.current.length >= MAX_ATTACHMENTS);
      if (current.current.length >= MAX_ATTACHMENTS) return;
      add(title, "conversation", (signal) => attachConversation(id, signal));
    },
    [add],
  );

  const remove = useCallback((key: string) => {
    aborts.current.get(key)?.abort();
    const item = current.current.find((candidate) => candidate.key === key);
    if (item?.attachment) discardAttachment(item.attachment.id);
    setItems((list) => list.filter((candidate) => candidate.key !== key));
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

  return { items, full, addFiles, addConversation, remove, clear, restore };
}
