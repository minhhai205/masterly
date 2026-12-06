import type { TFunction } from "i18next";

import type { Source } from "./protocol";

/** The sources an answer can cite, by number. */
export type SourceMap = ReadonlyMap<number, Source>;

export const NO_SOURCES: SourceMap = new Map();

const MARK = /\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\]|【(\d{1,3})】/g;

function numbersOf(match: RegExpMatchArray): number[] {
  return (match[1] ?? match[2]).split(",").map(Number);
}

/** A web address, or a page of the app's documents. */
function linkable(url: string): boolean {
  return /^https?:\/\//i.test(url) || /^\/documents\/[\w-]+\?/.test(url);
}

/** Where a document's passage is ("p. 3–4", "slide 2"); "" for a web page. */
export function placeOf(source: Source, t: TFunction): string {
  if (source.page) {
    return source.page_end
      ? t("pp. {{from}}–{{to}}", { from: source.page, to: source.page_end })
      : t("p. {{page}}", { page: source.page });
  }
  if (source.slide) {
    return source.slide_end
      ? t("slides {{from}}–{{to}}", { from: source.slide, to: source.slide_end })
      : t("slide {{page}}", { page: source.slide });
  }
  return "";
}

export function isDocument(source: Source): boolean {
  return source.type === "document" || source.url.startsWith("/documents/");
}

/** `known` with more sources; unchanged when there are none. */
export function withSources(known: SourceMap, more: Source[]): SourceMap {
  const safe = more.filter((source) => linkable(source.url));
  if (!safe.length) return known;
  const next = new Map(known);
  for (const source of safe) next.set(source.number, source);
  return next;
}

/** The sources a text cites, in the order it first cites them. */
export function citedSources(text: string, sources: SourceMap): Source[] {
  const cited = new Map<number, Source>();
  for (const match of text.matchAll(MARK)) {
    for (const number of numbersOf(match)) {
      const source = sources.get(number);
      if (source) cited.set(number, source);
    }
  }
  return [...cited.values()];
}

export function siteOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

interface Node {
  type: string;
  value?: string;
  children?: Node[];
  [key: string]: unknown;
}

function cut(value: string, sources: SourceMap): Node[] {
  const nodes: Node[] = [];
  let from = 0;
  for (const match of value.matchAll(MARK)) {
    const numbers = numbersOf(match);
    // A number that names no source is the author's own bracket.
    if (!numbers.every((number) => sources.has(number))) continue;
    if (match.index > from) nodes.push({ type: "text", value: value.slice(from, match.index) });
    for (const number of numbers) {
      const source = sources.get(number) as Source;
      nodes.push({
        type: "link",
        url: source.url,
        title: source.title || source.url,
        data: { hProperties: { className: "citation" } },
        children: [{ type: "text", value: String(number) }],
      });
    }
    from = match.index + match[0].length;
  }
  if (!nodes.length) return [{ type: "text", value }];
  if (from < value.length) nodes.push({ type: "text", value: value.slice(from) });
  return nodes;
}

function walk(node: Node, sources: SourceMap): void {
  if (!node.children || node.type === "link") return;
  node.children = node.children.flatMap((child) => {
    if (child.type === "text") return cut(child.value ?? "", sources);
    walk(child, sources);
    return [child];
  });
}

/** Markdown plugin: `[3]` in the text becomes a link to source 3. Code is left alone. */
export function remarkCitations(sources: SourceMap) {
  return (tree: unknown) => {
    if (sources.size) walk(tree as Node, sources);
  };
}
