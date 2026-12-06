"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
} from "react";
import {
  Bold,
  Braces,
  ChevronLeft,
  ChevronRight,
  Code2,
  Download,
  Eraser,
  Heading1,
  Heading2,
  Heading3,
  Heading4,
  Heading5,
  Heading6,
  Image as ImageIcon,
  Italic,
  Link2,
  List,
  ListChecks,
  ListOrdered,
  Loader2,
  Minus,
  PenLine,
  Quote,
  Redo2,
  Sigma,
  Strikethrough,
  Table,
  Undo2,
  WandSparkles,
  type LucideIcon,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import { Markdown } from "@/components/chat/Markdown";
import { ConfirmDialog } from "@/components/learning/ConfirmDialog";
import { listBases, type KnowledgeBase } from "@/features/knowledge/api";
import { autoMark, editSelection, editWholeNote } from "@/features/notes/ai";
import {
  announceNotesChanged,
  downloadMarkdown,
  getNote,
  NoteRefused,
  updateNote,
  type Note,
} from "@/features/notes/api";
import {
  clampPanelRatio,
  countWords,
  interpolateScrollMarker,
  loadSplitRatio,
  loadSyncScroll,
  noteName,
  saveSplitRatio,
  saveSyncScroll,
} from "@/features/notes/editor-state";
import Tooltip from "@/shared/ui/Tooltip";
import { SelectionPopover, WholeNoteDialog, type EditTrace, type SelectionRequest } from "./NoteAi";

/** The text selected in the editor, and the note it was selected in. */
interface Selected {
  start: number;
  end: number;
  text: string;
  snapshot: string;
}

const POPOVER_WIDTH = 360;

const AUTOSAVE_MS = 1500;
const UNDO_GROUP_MS = 400;
const UNDO_LIMIT = 50;

type ToolbarItem =
  | { id: string; icon: LucideIcon; title: string; snippet?: string }
  | { id: string; separator: true };

/** The Markdown toolbar; "undo" and "redo" act, the others insert their snippet. */
const TOOLBAR: ToolbarItem[] = [
  { id: "undo", icon: Undo2, title: "Undo" },
  { id: "redo", icon: Redo2, title: "Redo" },
  { id: "sep-1", separator: true },
  { id: "h1", icon: Heading1, title: "Heading 1", snippet: "\n# " },
  { id: "h2", icon: Heading2, title: "Heading 2", snippet: "\n## " },
  { id: "h3", icon: Heading3, title: "Heading 3", snippet: "\n### " },
  { id: "h4", icon: Heading4, title: "Heading 4", snippet: "\n#### " },
  { id: "h5", icon: Heading5, title: "Heading 5", snippet: "\n##### " },
  { id: "h6", icon: Heading6, title: "Heading 6", snippet: "\n###### " },
  { id: "sep-2", separator: true },
  { id: "bold", icon: Bold, title: "Bold", snippet: "**bold**" },
  { id: "italic", icon: Italic, title: "Italic", snippet: "*italic*" },
  { id: "strike", icon: Strikethrough, title: "Strikethrough", snippet: "~~text~~" },
  { id: "code", icon: Braces, title: "Inline code", snippet: "`code`" },
  { id: "sep-3", separator: true },
  { id: "quote", icon: Quote, title: "Blockquote", snippet: "\n> " },
  { id: "ul", icon: List, title: "Bullet list", snippet: "\n- Item\n- Item\n" },
  { id: "ol", icon: ListOrdered, title: "Numbered list", snippet: "\n1. Item\n2. Item\n" },
  { id: "task", icon: ListChecks, title: "Task list", snippet: "\n- [ ] Task\n- [x] Done\n" },
  { id: "sep-4", separator: true },
  { id: "hr", icon: Minus, title: "Horizontal rule", snippet: "\n---\n" },
  { id: "table", icon: Table, title: "Table", snippet: "\n| Column | Column |\n| --- | --- |\n| Cell | Cell |\n" },
  { id: "link", icon: Link2, title: "Link", snippet: "[text](https://)" },
  { id: "image", icon: ImageIcon, title: "Image", snippet: "![alt](https://)" },
  { id: "sep-5", separator: true },
  { id: "codeblock", icon: Code2, title: "Code block", snippet: '\n```python\nprint("hello")\n```\n' },
  { id: "math", icon: Sigma, title: "Math block", snippet: "\n$$\na^2 + b^2 = c^2\n$$\n" },
];

interface NoteEditorProps {
  noteId: string;
  /** The note as saved, after each save or rename. */
  onSaved: (note: Note) => void;
  /** The note is gone: deleted elsewhere. */
  onGone: () => void;
}

/** One note: Markdown on the left, its preview on the right; saved as it is typed. */
export function NoteEditor({ noteId, onSaved, onGone }: NoteEditorProps) {
  const { t } = useTranslation();
  const [note, setNote] = useState<Note | null>(null);
  const [markdown, setMarkdown] = useState("");
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [savedText, setSavedText] = useState("");
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");
  const [confirmClear, setConfirmClear] = useState(false);
  const [undoStack, setUndoStack] = useState<string[]>([]);
  const [redoStack, setRedoStack] = useState<string[]>([]);
  const [editorCollapsed, setEditorCollapsed] = useState(false);
  const [previewCollapsed, setPreviewCollapsed] = useState(false);
  const [ratio, setRatio] = useState(0.5);
  const [resizing, setResizing] = useState(false);
  const [syncScroll, setSyncScroll] = useState(true);
  const [status, setStatus] = useState("");
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [selected, setSelected] = useState<Selected | null>(null);
  const [popover, setPopover] = useState<{ top: number; left: number } | null>(null);
  const [pinned, setPinned] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [trace, setTrace] = useState<EditTrace | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [marking, setMarking] = useState(false);
  const [wholeOpen, setWholeOpen] = useState(false);

  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const previewRef = useRef<HTMLDivElement>(null);
  const splitRef = useRef<HTMLDivElement>(null);
  const clearRef = useRef<HTMLButtonElement>(null);
  const wholeRef = useRef<HTMLButtonElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const dragRef = useRef<{ dx: number; dy: number } | null>(null);
  // Saving reads these: the latest typed text, what the server holds, its revision.
  const markdownRef = useRef("");
  const savedRef = useRef("");
  const revisionRef = useRef(0);
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const savingRef = useRef<Promise<void> | null>(null);
  const undoTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingUndoRef = useRef<string | null>(null);
  const scrollSourceRef = useRef<"editor" | "preview" | null>(null);
  const scrollReleaseRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const editorYCacheRef = useRef<{ signature: string; ys: Map<number, number> } | null>(null);
  const prefsLoadedRef = useRef(false);

  const showEditor = !editorCollapsed;
  const showPreview = !previewCollapsed;

  // --- loading and saving ---------------------------------------------------

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const loaded = await getNote(noteId);
        if (cancelled) return;
        const content = loaded.content ?? "";
        markdownRef.current = content;
        savedRef.current = content;
        revisionRef.current = loaded.revision;
        setSavedText(content);
        setNote(loaded);
        setMarkdown(content);
        setUndoStack([]);
        setRedoStack([]);
        setLoadError("");
      } catch (exc) {
        if (cancelled) return;
        if (exc instanceof NoteRefused && exc.code === "not_found") onGone();
        else setLoadError(t("Could not open this note."));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [noteId, onGone, t]);

  /** Send what is typed and not yet saved; *closing* lets it finish as the page goes. */
  const save = useCallback(
    async (closing = false) => {
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
        saveTimerRef.current = null;
      }
      await savingRef.current;
      const content = markdownRef.current;
      if (content === savedRef.current) return;
      const work = (async () => {
        if (!closing) setSaving(true);
        try {
          const saved = await updateNote(noteId, { content, revision: revisionRef.current }, closing);
          savedRef.current = content;
          revisionRef.current = saved.revision;
          if (closing) return;
          setSavedText(content);
          setNote(saved);
          setError("");
          onSaved(saved);
          announceNotesChanged();
        } catch (exc) {
          if (closing) return;
          if (exc instanceof NoteRefused && exc.code === "changed") {
            // Written elsewhere meanwhile: show that version rather than overwrite it.
            const fresh = await getNote(noteId).catch(() => null);
            if (fresh) {
              const text = fresh.content ?? "";
              markdownRef.current = text;
              savedRef.current = text;
              revisionRef.current = fresh.revision;
              setSavedText(text);
              setNote(fresh);
              setMarkdown(text);
              onSaved(fresh);
            }
            setError(t("This note was changed elsewhere; its latest version is shown."));
          } else if (exc instanceof NoteRefused && exc.code === "not_found") {
            onGone();
          } else {
            setError(
              exc instanceof NoteRefused && exc.code === "too_long"
                ? t("This note is too long to save.")
                : t("Could not save the note. It will be tried again as you type."),
            );
          }
        } finally {
          if (!closing) setSaving(false);
        }
      })();
      savingRef.current = work;
      await work;
      if (savingRef.current === work) savingRef.current = null;
    },
    [noteId, onGone, onSaved, t],
  );

  // Save a moment after typing stops.
  useEffect(() => {
    if (!note || markdown === savedRef.current) return;
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    saveTimerRef.current = setTimeout(() => void save(), AUTOSAVE_MS);
    return () => {
      if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    };
  }, [markdown, note, save]);

  // Leaving the note, or closing the page, saves what is left at once.
  useEffect(() => {
    const onHide = () => void save(true);
    window.addEventListener("pagehide", onHide);
    return () => {
      window.removeEventListener("pagehide", onHide);
      void save(true);
    };
  }, [save]);

  // --- title ------------------------------------------------------------------

  const commitTitle = async () => {
    setEditingTitle(false);
    const next = titleDraft.trim();
    if (!note || next === note.title) return;
    try {
      const saved = await updateNote(noteId, { title: next });
      revisionRef.current = saved.revision;
      setNote(saved);
      setError("");
      onSaved(saved);
      announceNotesChanged();
    } catch (exc) {
      setError(
        exc instanceof NoteRefused && exc.code === "title_too_long"
          ? t("The name is too long.")
          : t("Could not rename the note."),
      );
    }
  };

  // --- typing and undo --------------------------------------------------------

  const setContent = (value: string) => {
    markdownRef.current = value;
    setMarkdown(value);
  };

  const pushUndo = useCallback((previous: string) => {
    setUndoStack((stack) => [...stack.slice(-UNDO_LIMIT), previous]);
    setRedoStack([]);
  }, []);

  const commitPendingUndo = () => {
    if (undoTimerRef.current) clearTimeout(undoTimerRef.current);
    undoTimerRef.current = null;
    const snapshot = pendingUndoRef.current;
    pendingUndoRef.current = null;
    if (snapshot !== null && snapshot !== markdownRef.current) pushUndo(snapshot);
  };

  const onType = (value: string) => {
    if (undoTimerRef.current) clearTimeout(undoTimerRef.current);
    if (pendingUndoRef.current === null) pendingUndoRef.current = markdownRef.current;
    const snapshot = pendingUndoRef.current;
    undoTimerRef.current = setTimeout(() => {
      pendingUndoRef.current = null;
      undoTimerRef.current = null;
      if (snapshot !== value) pushUndo(snapshot);
    }, UNDO_GROUP_MS);
    setContent(value);
  };

  const undo = () => {
    if (undoTimerRef.current) clearTimeout(undoTimerRef.current);
    undoTimerRef.current = null;
    const pending = pendingUndoRef.current;
    pendingUndoRef.current = null;
    if (pending !== null && pending !== markdownRef.current) {
      setRedoStack((stack) => [...stack, markdownRef.current]);
      setContent(pending);
      return;
    }
    const previous = undoStack[undoStack.length - 1];
    if (previous === undefined) return;
    setRedoStack((stack) => [...stack, markdownRef.current]);
    setUndoStack((stack) => stack.slice(0, -1));
    setContent(previous);
  };

  const redo = () => {
    const next = redoStack[redoStack.length - 1];
    if (next === undefined) return;
    setUndoStack((stack) => [...stack, markdownRef.current]);
    setRedoStack((stack) => stack.slice(0, -1));
    setContent(next);
  };

  const onEditorKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (!(event.metaKey || event.ctrlKey) || event.altKey) return;
    const key = event.key.toLowerCase();
    if ((key === "z" && event.shiftKey) || key === "y") {
      event.preventDefault();
      redo();
    } else if (key === "z") {
      event.preventDefault();
      undo();
    }
  };

  const insertSnippet = (snippet: string) => {
    commitPendingUndo();
    const current = markdownRef.current;
    pushUndo(current);
    const textarea = textareaRef.current;
    if (!textarea) {
      setContent(`${current}\n${snippet}`);
      return;
    }
    const { selectionStart: start, selectionEnd: end } = textarea;
    setContent(`${current.slice(0, start)}${snippet}${current.slice(end)}`);
    requestAnimationFrame(() => {
      textarea.focus();
      textarea.setSelectionRange(start + snippet.length, start + snippet.length);
    });
  };

  const clear = () => {
    setConfirmClear(false);
    if (!markdownRef.current) return;
    commitPendingUndo();
    pushUndo(markdownRef.current);
    setContent("");
  };

  // --- split pane -------------------------------------------------------------

  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      setRatio(loadSplitRatio());
      setSyncScroll(loadSyncScroll());
      prefsLoadedRef.current = true;
    });
    return () => cancelAnimationFrame(frame);
  }, []);
  useEffect(() => {
    if (prefsLoadedRef.current) saveSplitRatio(ratio);
  }, [ratio]);
  useEffect(() => {
    if (prefsLoadedRef.current) saveSyncScroll(syncScroll);
  }, [syncScroll]);

  const onSplitterDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!showEditor || !showPreview) return;
    event.preventDefault();
    setResizing(true);
  };

  useEffect(() => {
    if (!resizing) return;
    const move = (event: PointerEvent) => {
      const rect = splitRef.current?.getBoundingClientRect();
      if (rect && rect.width > 0) setRatio(clampPanelRatio((event.clientX - rect.left) / rect.width));
    };
    const end = () => setResizing(false);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    window.addEventListener("pointercancel", end);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
      window.removeEventListener("pointercancel", end);
    };
  }, [resizing]);

  // --- synchronized scroll ----------------------------------------------------
  // Lines of the Markdown are matched with the preview elements they render to;
  // between two matched lines the position is interpolated.

  const editorLineYs = useCallback((): Map<number, number> => {
    const editor = textareaRef.current;
    if (!editor) return new Map();
    const signature = `${editor.clientWidth}|${editor.value}`;
    const cached = editorYCacheRef.current;
    if (cached?.signature === signature) return cached.ys;
    const computed = window.getComputedStyle(editor);
    const mirror = document.createElement("div");
    for (const property of [
      "box-sizing", "width", "padding-top", "padding-right", "padding-bottom", "padding-left",
      "border-top-width", "border-right-width", "border-bottom-width", "border-left-width",
      "font-family", "font-size", "font-weight", "font-style", "line-height", "letter-spacing",
      "tab-size", "text-indent", "text-transform",
    ]) {
      mirror.style.setProperty(property, computed.getPropertyValue(property));
    }
    Object.assign(mirror.style, {
      position: "fixed",
      top: "0",
      left: "0",
      height: "auto",
      whiteSpace: "pre-wrap",
      overflowWrap: "break-word",
      visibility: "hidden",
      pointerEvents: "none",
    });
    const spans = editor.value.split("\n").map((line, index) => {
      if (index > 0) mirror.appendChild(document.createTextNode("\n"));
      const span = document.createElement("span");
      span.textContent = line || "​";
      mirror.appendChild(span);
      return span;
    });
    document.body.appendChild(mirror);
    const ys = new Map(spans.map((span, index) => [index + 1, span.offsetTop]));
    document.body.removeChild(mirror);
    editorYCacheRef.current = { signature, ys };
    return ys;
  }, []);

  const markers = useCallback(() => {
    const editor = textareaRef.current;
    const preview = previewRef.current;
    if (!editor || !preview) return [];
    const editorYs = editorLineYs();
    const base = preview.getBoundingClientRect().top - preview.scrollTop;
    const joint: { editorY: number; previewY: number }[] = [];
    const seen = new Set<number>();
    for (const element of Array.from(preview.querySelectorAll<HTMLElement>("[data-source-line]"))) {
      const line = Number(element.dataset.sourceLine);
      if (!Number.isFinite(line) || seen.has(line) || !editorYs.has(line)) continue;
      seen.add(line);
      joint.push({ editorY: editorYs.get(line)!, previewY: element.getBoundingClientRect().top - base });
    }
    joint.sort((a, b) => a.editorY - b.editorY);
    if (joint.length === 0 || joint[0].editorY > 0 || joint[0].previewY > 0) {
      joint.unshift({ editorY: 0, previewY: 0 });
    }
    const last = joint[joint.length - 1];
    const editorMax = Math.max(0, editor.scrollHeight - editor.clientHeight);
    const previewMax = Math.max(0, preview.scrollHeight - preview.clientHeight);
    if (editorMax > last.editorY + 1 || previewMax > last.previewY + 1) {
      joint.push({ editorY: editorMax, previewY: previewMax });
    }
    return joint;
  }, [editorLineYs]);

  const follow = useCallback(
    (from: "editor" | "preview") => {
      if (!syncScroll || (scrollSourceRef.current && scrollSourceRef.current !== from)) return;
      const editor = textareaRef.current;
      const preview = previewRef.current;
      if (!editor || !preview) return;
      const joint = markers();
      if (joint.length === 0) return;
      const [source, target] = from === "editor" ? [editor, preview] : [preview, editor];
      const next = interpolateScrollMarker(
        joint.map((marker) =>
          from === "editor"
            ? { source: marker.editorY, target: marker.previewY }
            : { source: marker.previewY, target: marker.editorY },
        ),
        source.scrollTop,
      );
      const clamped = Math.max(0, Math.min(target.scrollHeight - target.clientHeight, next));
      if (Math.abs(clamped - target.scrollTop) < 0.5) return;
      scrollSourceRef.current = from;
      target.scrollTop = clamped;
      if (scrollReleaseRef.current) clearTimeout(scrollReleaseRef.current);
      scrollReleaseRef.current = setTimeout(() => {
        scrollSourceRef.current = null;
      }, 90);
    },
    [markers, syncScroll],
  );

  useEffect(() => {
    editorYCacheRef.current = null;
  }, [ratio, editorCollapsed, previewCollapsed]);

  // --- AI ---------------------------------------------------------------------

  useEffect(() => {
    let cancelled = false;
    listBases()
      .then((result) => {
        if (!cancelled) setBases(result.bases);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
      abortRef.current?.abort();
    };
  }, []);

  const aiProblem = (exc: unknown): string => {
    const code = exc instanceof NoteRefused ? exc.code : "";
    if (code === "no_instruction") return t("Enter an instruction or choose a mode.");
    if (code === "no_selection") return t("Select a passage first.");
    return t("The AI could not edit the note. Try again.");
  };

  const hidePopover = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setPopover(null);
    setSelected(null);
    setPinned(false);
    setTrace(null);
  }, []);

  /** Where the end of the selection is on screen, measured on a copy of the textarea. */
  const anchorOf = (textarea: HTMLTextAreaElement, index: number) => {
    const rect = textarea.getBoundingClientRect();
    const computed = window.getComputedStyle(textarea);
    const mirror = document.createElement("div");
    for (const property of [
      "box-sizing", "width", "padding-top", "padding-right", "padding-bottom", "padding-left",
      "border-top-width", "border-right-width", "border-bottom-width", "border-left-width",
      "font-family", "font-size", "font-weight", "font-style", "line-height", "letter-spacing",
      "tab-size", "text-indent", "text-transform",
    ]) {
      mirror.style.setProperty(property, computed.getPropertyValue(property));
    }
    Object.assign(mirror.style, {
      position: "fixed",
      top: `${rect.top}px`,
      left: `${rect.left}px`,
      whiteSpace: "pre-wrap",
      overflowWrap: "break-word",
      visibility: "hidden",
      pointerEvents: "none",
    });
    mirror.textContent = textarea.value.slice(0, index);
    const marker = document.createElement("span");
    marker.textContent = textarea.value.slice(index) || ".";
    mirror.appendChild(marker);
    document.body.appendChild(mirror);
    const anchor = {
      top: rect.top + marker.offsetTop - textarea.scrollTop,
      left: rect.left + marker.offsetLeft - textarea.scrollLeft,
    };
    document.body.removeChild(mirror);
    return anchor;
  };

  const updateSelection = () => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    const { selectionStart: start, selectionEnd: end } = textarea;
    const text = textarea.value.slice(start, end);
    if (start === end || !text.trim()) {
      if (!aiBusy) hidePopover();
      return;
    }
    const same = selected && selected.start === start && selected.end === end && selected.snapshot === textarea.value;
    if (!same) {
      setSelected({ start, end, text, snapshot: textarea.value });
      setPinned(false);
      if (!aiBusy) setTrace(null);
    }
    if (pinned && same) return;
    const anchor = anchorOf(textarea, end);
    setPopover({
      top: Math.max(anchor.top - 98, 12),
      left: Math.min(Math.max(anchor.left - POPOVER_WIDTH / 2, 12), window.innerWidth - POPOVER_WIDTH - 12),
    });
  };

  // A click outside the editor and the popover puts the popover away.
  useEffect(() => {
    if (!popover) return;
    const onDown = (event: MouseEvent) => {
      const target = event.target as Node;
      if (popoverRef.current?.contains(target) || textareaRef.current?.contains(target)) return;
      if (!aiBusy) hidePopover();
    };
    window.addEventListener("mousedown", onDown);
    return () => window.removeEventListener("mousedown", onDown);
  }, [aiBusy, hidePopover, popover]);

  const onPopoverDrag = (event: ReactMouseEvent<HTMLDivElement>) => {
    if ((event.target as HTMLElement).closest("input, textarea, button, select, option, a, details")) return;
    if (!popover) return;
    event.preventDefault();
    dragRef.current = { dx: event.clientX - popover.left, dy: event.clientY - popover.top };
    setPinned(true);
    setDragging(true);
  };

  useEffect(() => {
    if (!dragging) return;
    const move = (event: MouseEvent) => {
      const drag = dragRef.current;
      if (!drag) return;
      setPopover({
        left: Math.min(Math.max(event.clientX - drag.dx, 8), window.innerWidth - POPOVER_WIDTH - 8),
        top: Math.min(Math.max(event.clientY - drag.dy, 8), window.innerHeight - 80),
      });
    };
    const end = () => {
      dragRef.current = null;
      setDragging(false);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", end);
    return () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", end);
    };
  }, [dragging]);

  /** Put *replacement* where the AI read from, unless the note changed meanwhile. */
  const applyAi = (snapshot: string, next: string, done: string): boolean => {
    if (markdownRef.current !== snapshot) {
      setError(t("The note changed while the AI was editing. Select the text again and retry."));
      return false;
    }
    commitPendingUndo();
    pushUndo(snapshot);
    setContent(next);
    setError("");
    setStatus(done);
    return true;
  };

  const runSelection = async (request: SelectionRequest) => {
    if (!selected) return;
    if (request.mode === "none" && !request.instruction) {
      setError(t("Enter an instruction or choose a mode."));
      return;
    }
    const range = selected;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setAiBusy(true);
    setError("");
    setStatus("");
    setTrace({ steps: [], response: "" });
    try {
      const edited = await editSelection(
        {
          selected_text: range.text,
          instruction: request.instruction,
          mode: request.mode,
          tools: request.tools,
          knowledge_base_id: request.knowledgeBaseId,
        },
        (step) =>
          setTrace((current) => {
            const base = current ?? { steps: [], response: "" };
            return step.type === "content"
              ? { ...base, response: base.response + step.content }
              : { ...base, steps: [...base.steps, step] };
          }),
        controller.signal,
      );
      const next = `${range.snapshot.slice(0, range.start)}${edited}${range.snapshot.slice(range.end)}`;
      if (applyAi(range.snapshot, next, t("The AI edited the selection."))) {
        setSelected({ start: range.start, end: range.start + edited.length, text: edited, snapshot: next });
        requestAnimationFrame(() => {
          textareaRef.current?.focus();
          textareaRef.current?.setSelectionRange(range.start, range.start + edited.length);
        });
      }
    } catch (exc) {
      if (exc instanceof DOMException && exc.name === "AbortError") return;
      setError(aiProblem(exc));
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
      setAiBusy(false);
    }
  };

  const runWhole = async (request: {
    action: "rewrite" | "shorten" | "expand";
    instruction: string;
    source: "knowledge" | "web" | null;
    knowledgeBaseId: string | null;
  }) => {
    if (!request.instruction) {
      setError(t("Enter an instruction first."));
      return;
    }
    const snapshot = markdownRef.current;
    setAiBusy(true);
    setError("");
    setStatus("");
    try {
      const edited = await editWholeNote({
        text: snapshot,
        instruction: request.instruction,
        action: request.action,
        source: request.source,
        knowledge_base_id: request.knowledgeBaseId,
      });
      if (applyAi(snapshot, edited, t("The AI edited the whole note. Undo brings back the previous text."))) {
        setWholeOpen(false);
      }
    } catch (exc) {
      setError(aiProblem(exc));
    } finally {
      setAiBusy(false);
    }
  };

  const runMark = async () => {
    const snapshot = markdownRef.current;
    if (!snapshot.trim()) {
      setError(t("Write something before marking key ideas."));
      return;
    }
    setMarking(true);
    setError("");
    setStatus("");
    try {
      const marked = await autoMark(snapshot);
      if (applyAi(snapshot, marked, t("Key ideas are marked. Undo brings back the previous text."))) {
        setWholeOpen(false);
      }
    } catch (exc) {
      setError(aiProblem(exc));
    } finally {
      setMarking(false);
    }
  };

  // --- view -------------------------------------------------------------------

  if (loadError) {
    return (
      <div className="flex h-full items-center justify-center p-6 text-sm text-[var(--muted-foreground)]">
        {loadError}
      </div>
    );
  }
  if (!note) {
    return (
      <div className="flex h-full items-center justify-center text-[var(--muted-foreground)]">
        <Loader2 size={18} className="animate-spin" />
      </div>
    );
  }

  const untitled = t("Untitled note");
  const words = countWords(markdown);
  const iconButton = "rounded-lg p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]/60 hover:text-[var(--foreground)]";

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-4 py-2">
        <div className="flex min-w-0 items-center gap-2 text-[13px] text-[var(--muted-foreground)]">
          {editingTitle ? (
            <input
              autoFocus
              value={titleDraft}
              onChange={(event) => setTitleDraft(event.target.value)}
              onFocus={(event) => event.currentTarget.select()}
              onBlur={() => void commitTitle()}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  void commitTitle();
                } else if (event.key === "Escape") {
                  event.preventDefault();
                  setEditingTitle(false);
                }
              }}
              maxLength={200}
              spellCheck={false}
              placeholder={note.heading || untitled}
              aria-label={t("Note name")}
              className="min-w-0 max-w-[24rem] flex-1 rounded-md border border-[var(--primary)]/40 bg-[var(--background)] px-2 py-0.5 font-medium text-[var(--foreground)] outline-none focus:border-[var(--primary)] focus:ring-1 focus:ring-[var(--primary)]/30"
            />
          ) : (
            <>
              <span
                onDoubleClick={() => {
                  setTitleDraft(note.title);
                  setEditingTitle(true);
                }}
                className="min-w-0 cursor-text truncate rounded-md border border-transparent px-2 py-0.5 font-medium text-[var(--foreground)] transition-colors hover:bg-[var(--muted)]/60"
              >
                {noteName(note, untitled)}
              </span>
              <Tooltip label={t("Rename")}>
                <button
                  type="button"
                  onClick={() => {
                    setTitleDraft(note.title);
                    setEditingTitle(true);
                  }}
                  aria-label={t("Rename")}
                  className="shrink-0 rounded-md p-1 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]/60 hover:text-[var(--foreground)]"
                >
                  <PenLine size={12} strokeWidth={1.7} />
                </button>
              </Tooltip>
            </>
          )}
          <span className="hidden shrink-0 text-xs sm:inline">
            {t(words === 1 ? "{{count}} word" : "{{count}} words", { count: words })} ·{" "}
            {t(markdown.length === 1 ? "{{count}} character" : "{{count}} characters", { count: markdown.length })}
          </span>
          {saving ? (
            <span className="hidden shrink-0 items-center gap-1 text-[10px] text-[var(--muted-foreground)]/70 sm:inline-flex">
              <Loader2 size={10} className="animate-spin" />
              {t("Saving…")}
            </span>
          ) : markdown === savedText ? (
            <span className="hidden shrink-0 text-[10px] text-[var(--muted-foreground)]/60 sm:inline">{t("Saved")}</span>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <button
            ref={wholeRef}
            type="button"
            onClick={() => setWholeOpen(true)}
            className="mr-1 inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-[12.5px] font-medium text-[var(--primary-foreground)] transition hover:opacity-90 active:scale-[0.97]"
          >
            <WandSparkles size={13} />
            {t("Whole note")}
          </button>
          <Tooltip label={t("Clear")}>
            <button
              ref={clearRef}
              type="button"
              onClick={() => (markdown ? setConfirmClear(true) : undefined)}
              disabled={!markdown}
              aria-label={t("Clear")}
              className={`${iconButton} hover:text-red-600 disabled:opacity-40`}
            >
              <Eraser size={17} strokeWidth={1.7} />
            </button>
          </Tooltip>
          <Tooltip label={t("Download Markdown")}>
            <button
              type="button"
              onClick={() => downloadMarkdown(noteName(note, ""), markdown, "note")}
              aria-label={t("Download Markdown")}
              className={iconButton}
            >
              <Download size={17} strokeWidth={1.7} />
            </button>
          </Tooltip>
        </div>
      </header>

      <div className="flex shrink-0 items-center gap-0.5 overflow-x-auto border-b border-[var(--border)] px-3 py-1">
        {TOOLBAR.map((item) => {
          if ("separator" in item) {
            return <div key={item.id} className="mx-1 h-4 w-px shrink-0 bg-[var(--border)]" />;
          }
          const Icon = item.icon;
          return (
            <Tooltip key={item.id} label={t(item.title)}>
              <button
                type="button"
                aria-label={t(item.title)}
                onClick={() =>
                  item.id === "undo" ? undo() : item.id === "redo" ? redo() : insertSnippet(item.snippet ?? "")
                }
                className="shrink-0 rounded-md p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]/55 hover:text-[var(--foreground)] active:scale-[0.97]"
              >
                <Icon size={16} />
              </button>
            </Tooltip>
          );
        })}
        <div className="ml-auto flex shrink-0 items-center gap-1.5 pl-3 text-[10.5px] text-[var(--muted-foreground)]">
          <Tooltip
            label={syncScroll ? t("Scroll sync is on. Click to turn it off.") : t("Scroll sync is off. Click to turn it on.")}
          >
            <button
              type="button"
              onClick={() => setSyncScroll((value) => !value)}
              disabled={!showEditor || !showPreview}
              aria-pressed={syncScroll}
              className={`inline-flex items-center gap-1.5 rounded-lg px-2 py-1 font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
                syncScroll ? "bg-[var(--primary)]/10 text-[var(--primary)]" : "hover:bg-[var(--muted)]/55"
              }`}
            >
              <span
                aria-hidden="true"
                className={`inline-block h-1.5 w-1.5 rounded-full ${
                  syncScroll ? "bg-[var(--primary)]" : "bg-[var(--muted-foreground)]/60"
                }`}
              />
              {t("Sync scroll")}
            </button>
          </Tooltip>
          <span className="mx-0.5 h-3 w-px bg-[var(--border)]" aria-hidden="true" />
          <span className="rounded-md bg-[var(--muted)] px-1.5 py-0.5">GFM</span>
          <span className="rounded-md bg-[var(--muted)] px-1.5 py-0.5">KaTeX</span>
        </div>
      </div>

      <div ref={splitRef} className={`relative flex min-h-0 flex-1 ${resizing ? "select-none" : ""}`}>
        {showEditor && (
          <div className="flex min-h-0 flex-col" style={{ width: showPreview ? `${ratio * 100}%` : "100%" }}>
            <div className="flex shrink-0 items-center justify-between border-b border-[var(--border)] px-3 py-1">
              <span className="text-xs font-medium text-[var(--muted-foreground)]">{t("Editor")}</span>
              <Tooltip label={t("Collapse editor")}>
                <button
                  type="button"
                  aria-label={t("Collapse editor")}
                  onClick={() => setEditorCollapsed(true)}
                  className="rounded p-0.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
                >
                  <ChevronLeft size={14} />
                </button>
              </Tooltip>
            </div>
            <textarea
              ref={textareaRef}
              value={markdown}
              onChange={(event) => onType(event.target.value)}
              onKeyDown={onEditorKey}
              onSelect={updateSelection}
              onMouseUp={updateSelection}
              onKeyUp={updateSelection}
              onScroll={() => {
                follow("editor");
                if (selected) updateSelection();
              }}
              spellCheck={false}
              aria-label={t("Markdown")}
              placeholder={t("Start writing in Markdown...")}
              className="min-h-0 flex-1 resize-none bg-transparent p-4 font-mono text-[13px] leading-relaxed text-[var(--foreground)] outline-none placeholder:text-[var(--muted-foreground)]"
            />
          </div>
        )}

        {showEditor && showPreview && (
          <Tooltip label={t("Drag to resize, double-click to reset")}>
            <div
              role="separator"
              aria-orientation="vertical"
              aria-label={t("Resize editor and preview")}
              aria-valuemin={18}
              aria-valuemax={82}
              aria-valuenow={Math.round(ratio * 100)}
              tabIndex={0}
              onPointerDown={onSplitterDown}
              onDoubleClick={() => setRatio(0.5)}
              onKeyDown={(event) => {
                if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
                  event.preventDefault();
                  setRatio((value) => clampPanelRatio(value + (event.key === "ArrowLeft" ? -0.05 : 0.05)));
                } else if (event.key === "Home") {
                  event.preventDefault();
                  setRatio(0.5);
                }
              }}
              className={`group relative z-10 flex h-full w-1 shrink-0 cursor-col-resize items-stretch border-x border-[var(--border)] transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--primary)] ${
                resizing ? "bg-[var(--primary)]/40" : "bg-transparent hover:bg-[var(--primary)]/30"
              }`}
            >
              <div className="absolute inset-y-0 -left-1.5 -right-1.5" />
            </div>
          </Tooltip>
        )}

        {editorCollapsed && (
          <Tooltip label={t("Expand editor")}>
            <button
              type="button"
              onClick={() => setEditorCollapsed(false)}
              aria-label={t("Expand editor")}
              className="flex h-full w-7 shrink-0 items-center justify-center border-r border-[var(--border)] text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
            >
              <ChevronRight size={14} />
            </button>
          </Tooltip>
        )}
        {previewCollapsed && (
          <Tooltip label={t("Expand preview")}>
            <button
              type="button"
              onClick={() => setPreviewCollapsed(false)}
              aria-label={t("Expand preview")}
              className="flex h-full w-7 shrink-0 items-center justify-center border-l border-[var(--border)] text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
            >
              <ChevronLeft size={14} />
            </button>
          </Tooltip>
        )}

        {showPreview && (
          <div className="flex min-h-0 flex-col" style={{ width: showEditor ? `${(1 - ratio) * 100}%` : "100%" }}>
            <div className="flex shrink-0 items-center justify-between border-b border-[var(--border)] px-3 py-1">
              <span className="text-xs font-medium text-[var(--muted-foreground)]">{t("Preview")}</span>
              <Tooltip label={t("Collapse preview")}>
                <button
                  type="button"
                  aria-label={t("Collapse preview")}
                  onClick={() => setPreviewCollapsed(true)}
                  className="rounded p-0.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
                >
                  <ChevronRight size={14} />
                </button>
              </Tooltip>
            </div>
            <div ref={previewRef} onScroll={() => follow("preview")} className="min-h-0 flex-1 overflow-y-auto p-5">
              {markdown.trim() ? (
                <Markdown text={markdown} sourceLines />
              ) : (
                <p className="text-sm italic text-[var(--muted-foreground)]">{t("Nothing to preview yet.")}</p>
              )}
            </div>
          </div>
        )}
      </div>

      {(error || status) && (
        <div
          role={error ? "alert" : "status"}
          className={`flex shrink-0 items-center gap-2 border-t px-4 py-1.5 text-xs ${
            error
              ? "border-red-200 bg-red-50 text-red-600 dark:border-red-900 dark:bg-red-950/30 dark:text-red-400"
              : "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-400"
          }`}
        >
          <span className="min-w-0 flex-1">{error || status}</span>
          <button
            type="button"
            onClick={() => {
              setError("");
              setStatus("");
            }}
            aria-label={t("Close")}
            className="shrink-0 opacity-70 hover:opacity-100"
          >
            ×
          </button>
        </div>
      )}

      {popover && selected && (
        <SelectionPopover
          top={popover.top}
          left={popover.left}
          busy={aiBusy}
          trace={trace}
          bases={bases}
          popoverRef={popoverRef}
          onSubmit={(request) => void runSelection(request)}
          onDragStart={onPopoverDrag}
          dragging={dragging}
        />
      )}

      {wholeOpen && (
        <WholeNoteDialog
          bases={bases}
          busy={aiBusy}
          marking={marking}
          returnFocusRef={wholeRef}
          onApply={(request) => void runWhole(request)}
          onMark={() => void runMark()}
          onClose={() => setWholeOpen(false)}
        />
      )}

      {confirmClear && (
        <ConfirmDialog
          title={t("Clear this note?")}
          description={t("This empties the editor. Undo brings the text back until you leave the note.")}
          confirmLabel={t("Clear")}
          cancelLabel={t("Cancel")}
          destructive
          onConfirm={clear}
          onClose={() => setConfirmClear(false)}
          returnFocusRef={clearRef}
        />
      )}
    </div>
  );
}
