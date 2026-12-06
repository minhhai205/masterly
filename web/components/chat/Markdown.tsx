"use client";

import { cloneElement, isValidElement, memo, useState, type ReactElement, type ReactNode } from "react";
import { Check, Copy } from "lucide-react";
import { useTranslation } from "react-i18next";
import ReactMarkdown, { type Components, type Options } from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import "katex/dist/katex.min.css";

import { NO_SOURCES, remarkCitations, type SourceMap } from "@/features/chat/citations";
import { normalizeMath } from "@/features/chat/markdown";

export function CopyButton({ text, className = "" }: { text: string; className?: string }) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);
  const Icon = copied ? Check : Copy;
  return (
    <button
      type="button"
      aria-label={t("Copy")}
      title={t("Copy")}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
        } catch {
          return;
        }
        setCopied(true);
        setTimeout(() => setCopied(false), 1500);
      }}
      className={`rounded-md p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)] ${className}`}
    >
      <Icon size={14} />
    </button>
  );
}

function plainText(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(plainText).join("");
  if (node && typeof node === "object" && "props" in node) {
    return plainText((node.props as { children?: ReactNode }).children);
  }
  return "";
}

const COMPONENTS: Components = {
  a: ({ children, href, title, className }) => (
    <a
      href={href}
      title={title}
      target="_blank"
      rel="noopener noreferrer"
      className={
        className === "citation"
          ? "mx-0.5 inline-flex h-4 min-w-4 -translate-y-1 items-center justify-center rounded bg-[var(--muted)] px-1 text-[11px] font-medium leading-none text-[var(--muted-foreground)] no-underline transition-colors hover:bg-[var(--primary)] hover:text-[var(--primary-foreground)]"
          : "text-[var(--primary)] underline underline-offset-2"
      }
    >
      {children}
    </a>
  ),
  p: ({ children }) => <p className="my-3 first:mt-0 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="my-3 list-disc space-y-1 pl-6">{children}</ul>,
  ol: ({ children, start }) => (
    <ol start={start} className="my-3 list-decimal space-y-1 pl-6">
      {children}
    </ol>
  ),
  h1: ({ children }) => <h3 className="mb-2 mt-6 text-xl font-semibold first:mt-0">{children}</h3>,
  h2: ({ children }) => <h3 className="mb-2 mt-6 text-lg font-semibold first:mt-0">{children}</h3>,
  h3: ({ children }) => (
    <h4 className="mb-2 mt-5 text-base font-semibold first:mt-0">{children}</h4>
  ),
  h4: ({ children }) => <h5 className="mb-1.5 mt-4 font-semibold first:mt-0">{children}</h5>,
  blockquote: ({ children }) => (
    <blockquote className="my-3 border-l-2 border-[var(--border)] pl-4 text-[var(--muted-foreground)]">
      {children}
    </blockquote>
  ),
  hr: () => <hr className="my-5 border-[var(--border)]" />,
  table: ({ children }) => (
    <div className="my-4 overflow-x-auto">
      <table className="w-full border-collapse text-sm">{children}</table>
    </div>
  ),
  th: ({ children }) => (
    <th className="border border-[var(--border)] bg-[var(--muted)] px-3 py-1.5 text-left font-medium">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="border border-[var(--border)] px-3 py-1.5 align-top">{children}</td>
  ),
  pre: ({ children }) => (
    <div className="group/code relative my-4">
      <pre className="overflow-x-auto rounded-xl border border-[var(--border)] bg-[var(--secondary)] p-4 text-[13px] leading-relaxed">
        {children}
      </pre>
      <CopyButton
        text={plainText(children).replace(/\n$/, "")}
        className="absolute right-2 top-2 bg-[var(--secondary)] md:opacity-0 md:focus-visible:opacity-100 md:group-hover/code:opacity-100"
      />
    </div>
  ),
  code: ({ children, className }) =>
    className || plainText(children).includes("\n") ? (
      <code className={className}>{children}</code>
    ) : (
      <code className="rounded bg-[var(--muted)] px-1.5 py-0.5 text-[0.9em] [pre_&]:bg-transparent [pre_&]:p-0">
        {children}
      </code>
    ),
};

interface HastNode {
  type: string;
  tagName?: string;
  properties?: Record<string, unknown>;
  position?: { start: { line: number } };
  children?: HastNode[];
}

/** Marks each element with the source line it starts on, as `data-source-line`. */
function rehypeSourceLines() {
  const mark = (node: HastNode) => {
    if (node.type === "element" && node.position) {
      node.properties = { ...node.properties, dataSourceLine: node.position.start.line };
    }
    node.children?.forEach(mark);
  };
  return (tree: HastNode) => mark(tree);
}

/** The same components, keeping the source line on the element each renders. */
const LINE_COMPONENTS: Components = Object.fromEntries(
  Object.entries(COMPONENTS).map(([tag, render]) => {
    const Render = render as (props: Record<string, unknown>) => ReactNode;
    const WithLine = (props: Record<string, unknown>) => {
      const element = Render(props);
      const line = (props.node as HastNode | undefined)?.properties?.dataSourceLine;
      return isValidElement(element) && line !== undefined
        ? cloneElement(element as ReactElement<Record<string, unknown>>, {
            "data-source-line": line,
          })
        : element;
    };
    WithLine.displayName = `Line(${tag})`;
    return [tag, WithLine];
  }),
) as Components;

type Plugins = NonNullable<Options["rehypePlugins"]>;
const KATEX: Plugins = [[rehypeKatex, { throwOnError: false, strict: false }]];
const KATEX_LINES: Plugins = [...KATEX, rehypeSourceLines as Plugins[number]];

/** Model output or a learner's note. Raw HTML in it is shown as text, never rendered. */
export const Markdown = memo(function Markdown({
  text,
  sources = NO_SOURCES,
  sourceLines = false,
}: {
  text: string;
  /** Pages the text may cite as `[number]`. */
  sources?: SourceMap;
  /** Mark elements with their source line, for an editor to scroll alongside. */
  sourceLines?: boolean;
}) {
  return (
    <div className="min-w-0 break-words text-[15px] leading-7 [&_.katex-display]:overflow-x-auto [&_.katex-display]:overflow-y-hidden">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath, [remarkCitations, sources]]}
        rehypePlugins={sourceLines ? KATEX_LINES : KATEX}
        components={sourceLines ? LINE_COMPONENTS : COMPONENTS}
      >
        {normalizeMath(text)}
      </ReactMarkdown>
    </div>
  );
});

const WITHOUT_COPY: Components = {
  ...COMPONENTS,
  pre: ({ children }) => (
    <pre className="my-4 overflow-x-auto rounded-xl border border-[var(--border)] bg-[var(--secondary)] p-4 text-[13px] leading-relaxed">
      {children}
    </pre>
  ),
};

/**
 * Model text inside a control, such as an answer option: code blocks have no
 * copy button, since a button cannot sit inside another.
 */
export const ControlMarkdown = memo(function ControlMarkdown({ text }: { text: string }) {
  return (
    <div className="min-w-0 break-words text-[15px] leading-7 [&_.katex-display]:overflow-x-auto [&_.katex-display]:overflow-y-hidden">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: false }]]}
        components={WITHOUT_COPY}
      >
        {normalizeMath(text)}
      </ReactMarkdown>
    </div>
  );
});
