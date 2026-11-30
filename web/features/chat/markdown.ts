const INLINE = "$";
const BLOCK = "$$";

/**
 * Prepare model output for the Markdown renderer.
 *
 * Models write maths with either `$…$` or LaTeX's own `\(…\)` and `\[…\]`;
 * only the first is understood downstream. Code is left untouched.
 */
export function normalizeMath(text: string): string {
  return text
    .split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/g)
    .map((part, index) =>
      index % 2
        ? part
        : part
            .replace(/\\\[([\s\S]*?)\\\]/g, (_, body: string) => `\n\n${BLOCK}\n${body.trim()}\n${BLOCK}\n\n`)
            .replace(/\\\(([\s\S]*?)\\\)/g, (_, body: string) => `${INLINE}${body.trim()}${INLINE}`),
    )
    .join("");
}
