"use client";
import { useState } from "react";
import type { Conversation } from "@/lib/api";

type Props = {
  conversations: Conversation[]; activeId: string | null; loading: boolean;
  onNew: () => void; onSelect: (id: string) => void; onDelete: (id: string) => void; onRename: (id: string, t: string) => void;
  onLogout: () => void;
};

export default function Sidebar({ conversations, activeId, loading, onNew, onSelect, onDelete, onRename, onLogout }: Props) {
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);

  return (
    <div className="flex h-full flex-col bg-panel">
      <div className="safe-t p-3">
        <button type="button" onClick={onNew} className="w-full rounded-xl border border-line bg-bg px-3 py-2.5 text-left text-sm font-medium hover:bg-sunken">+ New chat</button>
      </div>
      <nav aria-label="Conversations" className="flex-1 overflow-y-auto px-2 pb-2">
        {loading && <p className="px-3 py-2 text-sm text-mute" role="status">Loading…</p>}
        {!loading && conversations.length === 0 && <p className="px-3 py-2 text-sm text-mute">No conversations yet. Start a new chat.</p>}
        <ul className="space-y-0.5">
          {conversations.map((c) => (
            <li key={c.id}>
              {editing === c.id ? (
                <form onSubmit={(e) => { e.preventDefault(); onRename(c.id, draft); setEditing(null); }} className="px-1 py-1">
                  <input autoFocus aria-label="Conversation title" value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={120}
                    onBlur={() => setEditing(null)} onKeyDown={(e) => e.key === "Escape" && setEditing(null)}
                    className="w-full rounded-lg border border-accent bg-bg px-2 py-1.5 text-sm" />
                </form>
              ) : confirming === c.id ? (
                <div className="rounded-lg bg-sunken p-2 text-sm">
                  <p className="mb-2">Delete this conversation?</p>
                  <div className="flex gap-2">
                    <button type="button" onClick={() => { onDelete(c.id); setConfirming(null); }} className="rounded bg-danger px-3 py-1 text-white">Delete</button>
                    <button type="button" onClick={() => setConfirming(null)} className="rounded border border-line px-3 py-1">Cancel</button>
                  </div>
                </div>
              ) : (
                <div className={`group flex items-center rounded-lg ${c.id === activeId ? "bg-sunken" : "hover:bg-sunken/60"}`}>
                  <button type="button" onClick={() => onSelect(c.id)} aria-current={c.id === activeId ? "true" : undefined}
                    className="min-w-0 flex-1 truncate px-3 py-2.5 text-left text-sm">{c.title}</button>
                  <button type="button" aria-label={`Rename ${c.title}`} onClick={() => { setEditing(c.id); setDraft(c.title); }}
                    className="px-1.5 py-2 text-mute hover:text-ink sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100">✎</button>
                  <button type="button" aria-label={`Delete ${c.title}`} onClick={() => setConfirming(c.id)}
                    className="px-1.5 py-2 text-mute hover:text-danger sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100">🗑</button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </nav>
      <div className="border-t border-line p-3">
        <button type="button" onClick={onLogout} className="w-full rounded-lg px-3 py-2 text-left text-sm text-mute hover:bg-sunken">Sign out</button>
      </div>
    </div>
  );
}
