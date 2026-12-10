"use client";
import { KeyboardEvent, useEffect, useRef } from "react";

export default function Composer({ value, onChange, onSend, onStop, streaming }: {
  value: string; onChange: (v: string) => void; onSend: () => void; onStop: () => void; streaming: boolean;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [value]);

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (!streaming && value.trim()) onSend();
    }
  }
  const canSend = value.trim().length > 0 && !streaming;
  return (
    <div className="safe-b mx-auto w-full max-w-3xl px-3 pt-2">
      <div className="flex items-end gap-2 rounded-2xl border border-line bg-panel p-2 shadow-sm focus-within:border-accent">
        <textarea ref={ref} rows={1} value={value} onChange={(e) => onChange(e.target.value)} onKeyDown={onKey}
          placeholder="Message the assistant" aria-label="Message" maxLength={20000}
          className="max-h-[200px] flex-1 resize-none bg-transparent px-2 py-2 text-base outline-none focus-visible:outline-none placeholder:text-mute" />
        {streaming ? (
          <button type="button" onClick={onStop} aria-label="Stop generating" className="h-10 shrink-0 rounded-xl bg-ink px-4 text-sm font-medium text-bg">Stop</button>
        ) : (
          <button type="button" onClick={onSend} disabled={!canSend} aria-label="Send message"
            className="h-10 shrink-0 rounded-xl bg-accent px-4 text-sm font-medium text-accent-ink disabled:opacity-40">Send</button>
        )}
      </div>
      <p className="mt-1.5 text-center text-xs text-mute">AI can make mistakes. Check important information.</p>
    </div>
  );
}
