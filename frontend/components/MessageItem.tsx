"use client";
import { useState } from "react";
import type { UiMessage } from "@/lib/useChat";
import Markdown from "./Markdown";

function ToolDetails({ trace }: { trace: NonNullable<UiMessage["tool_trace"]> }) {
  return (
    <details className="mt-3 rounded-lg border border-line bg-panel text-sm">
      <summary className="cursor-pointer select-none px-3 py-2 text-mute">
        Used {trace.length} calculation tool{trace.length > 1 ? "s" : ""}
      </summary>
      <ul className="space-y-2 border-t border-line p-3">
        {trace.map((t, i) => (
          <li key={i}>
            <div className="font-medium">{t.tool}{t.is_error && <span className="ml-2 text-danger">error</span>}</div>
            <pre className="mt-1 overflow-x-auto rounded bg-sunken p-2 text-xs">{JSON.stringify(t.arguments)}{"\n→ "}{t.result}</pre>
          </li>
        ))}
      </ul>
    </details>
  );
}

export default function MessageItem({ m }: { m: UiMessage }) {
  const [copied, setCopied] = useState(false);
  if (m.role === "user") {
    return (
      <div className="flex justify-end" data-testid="msg-user">
        <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl bg-sunken px-4 py-2.5 text-[15.5px] leading-7">{m.content}</div>
      </div>
    );
  }
  async function copy() {
    try { await navigator.clipboard.writeText(m.content); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* blocked */ }
  }
  return (
    <div data-testid="msg-assistant" className="group">
      {m.content ? <Markdown text={m.content} /> : null}
      {m.pending && (
        <div className="mt-2 flex items-center gap-2 text-sm text-mute" role="status" aria-label="Assistant is responding">
          <span className="flex gap-1"><i className="dot" /><i className="dot" /><i className="dot" /></span>
          {m.toolStatus && <span>{m.toolStatus}</span>}
        </div>
      )}
      {m.tool_trace && m.tool_trace.length > 0 && <ToolDetails trace={m.tool_trace} />}
      {!m.pending && m.content && (
        <div className="mt-2 flex items-center gap-3 text-xs text-mute">
          <button type="button" onClick={copy} className="rounded px-2 py-1 hover:bg-sunken" aria-label="Copy response">{copied ? "Copied" : "Copy"}</button>
          {m.usage && <span title="Tokens used for this reply">{m.usage.input + m.usage.output} tokens</span>}
        </div>
      )}
    </div>
  );
}
