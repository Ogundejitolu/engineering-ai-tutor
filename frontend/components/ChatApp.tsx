"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useChat } from "@/lib/useChat";
import Composer from "./Composer";
import MessageItem from "./MessageItem";
import ModeSelect from "./ModeSelect";
import Sidebar from "./Sidebar";

const SUGGESTIONS = [
  "Explain how vaccines train the immune system",
  "Help me write a polite email asking for an extension",
  "Write a Python function to merge two sorted lists",
  "Find the determinant of [[2,1],[5,3]] and show the steps",
];

export default function ChatApp() {
  const chat = useChat();
  const [draft, setDraft] = useState("");
  const [navOpen, setNavOpen] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);

  const onScroll = () => {
    const el = scroller.current;
    if (el) stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
  };
  useEffect(() => {
    const el = scroller.current;
    if (el && stick.current) el.scrollTo({ top: el.scrollHeight });
  }, [chat.messages]);
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && setNavOpen(false);
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);

  const submit = useCallback(() => {
    const text = draft.trim();
    if (!text) return;
    setDraft(""); stick.current = true;
    void chat.send(text);
  }, [draft, chat]);

  const stop = () => {
    const last = [...chat.messages].reverse().find((m) => m.role === "user");
    chat.stop();
    if (last) setDraft(last.content);
  };
  const logout = async () => { await fetch("/api/logout", { method: "POST" }); window.location.href = "/login"; };
  const empty = chat.messages.length === 0 && !chat.loadingMessages;

  return (
    <div className="flex h-[100dvh] overflow-hidden">
      {/* Sidebar: static on desktop, drawer on mobile */}
      <aside className="hidden w-72 shrink-0 border-r border-line md:block" aria-label="Sidebar">
        <Sidebar {...sidebarProps()} />
      </aside>
      {navOpen && (
        <div className="fixed inset-0 z-40 md:hidden" role="dialog" aria-modal="true" aria-label="Conversations">
          <button type="button" aria-label="Close menu" className="absolute inset-0 bg-black/40" onClick={() => setNavOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-[82%] max-w-xs border-r border-line shadow-xl"><Sidebar {...sidebarProps(true)} /></div>
        </div>
      )}

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="safe-t flex items-center gap-2 border-b border-line px-3 py-2">
          <button type="button" aria-label="Open menu" onClick={() => setNavOpen(true)} className="rounded-lg px-2.5 py-1.5 text-lg hover:bg-sunken md:hidden">☰</button>
          <h1 className="flex-1 truncate text-sm font-semibold">{chat.conversations.find((c) => c.id === chat.activeId)?.title ?? "New chat"}</h1>
          <ModeSelect modes={chat.modes} value={chat.mode} onChange={(m) => void chat.setMode(m)} />
        </header>

        <div ref={scroller} onScroll={onScroll} className="flex-1 overflow-y-auto" role="log" aria-live="polite" aria-label="Conversation">
          <div className="mx-auto w-full max-w-3xl space-y-6 px-4 py-6">
            {chat.loadingMessages && <p className="text-center text-sm text-mute" role="status">Loading conversation…</p>}
            {empty && (
              <div className="pt-[10vh] text-center">
                <h2 className="text-2xl font-semibold sm:text-3xl">How can I help you today?</h2>
                <p className="mt-2 text-mute">Ask about anything — science, code, writing, study help, everyday questions.</p>
                <div className="mx-auto mt-8 grid max-w-xl gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} type="button" onClick={() => setDraft(s)} className="rounded-xl border border-line px-4 py-3 text-left text-sm hover:bg-sunken">{s}</button>
                  ))}
                </div>
              </div>
            )}
            {chat.messages.map((m) => <MessageItem key={m.id} m={m} />)}
            {chat.error && (
              <div role="alert" className="flex items-start gap-3 rounded-xl border border-danger/40 bg-danger/10 p-3 text-sm">
                <div className="flex-1">{chat.error.message}</div>
                {(chat.error.retryText || chat.error.code === "init" || chat.error.code === "load") && (
                  <button type="button" onClick={chat.retry} className="rounded-lg border border-line bg-bg px-3 py-1">Retry</button>
                )}
                <button type="button" onClick={chat.dismissError} aria-label="Dismiss error" className="px-1 text-mute">✕</button>
              </div>
            )}
          </div>
        </div>

        <Composer value={draft} onChange={setDraft} onSend={submit} onStop={stop} streaming={chat.streaming} />
      </main>
    </div>
  );

  function sidebarProps(closeAfter = false) {
    const wrap = <A extends unknown[]>(fn: (...a: A) => void) => (...a: A) => { fn(...a); if (closeAfter) setNavOpen(false); };
    return {
      conversations: chat.conversations, activeId: chat.activeId, loading: chat.listLoading,
      onNew: wrap(() => { chat.newChat(); setDraft(""); }),
      onSelect: wrap((id: string) => void chat.selectConversation(id)),
      onDelete: (id: string) => void chat.removeConversation(id),
      onRename: (id: string, t: string) => void chat.renameConversation(id, t),
      onLogout: () => void logout(),
    };
  }
}
