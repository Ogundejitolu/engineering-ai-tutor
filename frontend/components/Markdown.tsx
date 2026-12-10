"use client";
import { Children, ReactElement, ReactNode, isValidElement, memo, useState } from "react";
import ReactMarkdown, { Components } from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

/** Normalise the LaTeX delimiters models commonly emit, leaving fenced code untouched. */
export function normalizeMath(src: string): string {
  return src.split(/(```[\s\S]*?(?:```|$))/g).map((part, i) => {
    if (i % 2 === 1) return part;
    return part
      .replace(/\\\[([\s\S]+?)\\\]/g, (_, m) => `\n$$\n${m.trim()}\n$$\n`)
      .replace(/\\\(([\s\S]+?)\\\)/g, (_, m) => `$${m.trim()}$`)
      .replace(/^[ \t]*\$\$([^\n$]+?)\$\$[ \t]*$/gm, (_, m) => `$$\n${m.trim()}\n$$`);
  }).join("");
}

function textOf(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (isValidElement(node)) return textOf((node as ReactElement<{ children?: ReactNode }>).props.children);
  return "";
}

function CodeBlock({ children }: { children?: ReactNode }) {
  const [copied, setCopied] = useState(false);
  const code = Children.toArray(children)[0] as ReactElement<{ className?: string }> | undefined;
  const lang = /language-([\w-]+)/.exec(code?.props?.className ?? "")?.[1] ?? "text";
  async function copy() {
    try { await navigator.clipboard.writeText(textOf(children).replace(/\n$/, "")); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* clipboard blocked */ }
  }
  return (
    <div className="codeblock not-prose">
      <div className="flex items-center justify-between border-b border-line px-3 py-1.5 text-xs text-mute">
        <span>{lang}</span>
        <button type="button" onClick={copy} className="rounded px-2 py-1 hover:bg-line/50">{copied ? "Copied" : "Copy"}</button>
      </div>
      <pre>{children}</pre>
    </div>
  );
}

const components: Components = {
  a: ({ href, children }) => <a href={href} target="_blank" rel="noopener noreferrer nofollow">{children}</a>,
  // Remote images in model output are not loaded (privacy: no tracking pixels); show a link instead.
  img: ({ src, alt }) => <a href={typeof src === "string" ? src : undefined} target="_blank" rel="noopener noreferrer nofollow">[image: {alt || "link"}]</a>,
  table: ({ children }) => <div className="table-wrap"><table>{children}</table></div>,
  pre: ({ children }) => <CodeBlock>{children}</CodeBlock>,
};

function MarkdownImpl({ text }: { text: string }) {
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: false }], [rehypeHighlight, { detect: false, ignoreMissing: true }]]}
        components={components}
      >
        {normalizeMath(text)}
      </ReactMarkdown>
    </div>
  );
}
export default memo(MarkdownImpl);
