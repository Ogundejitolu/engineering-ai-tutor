"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, ApiMessage, Conversation, ModeInfo, ToolTrace, api, streamMessage } from "./api";

export type UiMessage = {
  id: string; role: "user" | "assistant"; content: string; tool_trace?: ToolTrace[];
  pending?: boolean; toolStatus?: string; usage?: { input: number; output: number };
};
export type UiError = { message: string; code?: string; retryText?: string };

const friendly = (name: string) => name.replace(/^(math|circuit|opamp)_/, "").replace(/_/g, " ");
const fromApi = (m: ApiMessage): UiMessage => ({
  id: m.id, role: m.role, content: m.content, tool_trace: m.tool_trace,
  usage: m.output_tokens ? { input: m.input_tokens ?? 0, output: m.output_tokens } : undefined,
});
const DEFAULT_MODES: ModeInfo[] = [{ id: "general", label: "General" }];

export function useChat() {
  const [modes, setModes] = useState<ModeInfo[]>(DEFAULT_MODES);
  const [mode, setModeState] = useState("general");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<UiError | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const activeRef = useRef<string | null>(null);
  activeRef.current = activeId;

  const refreshList = useCallback(async () => {
    try { setConversations(await api.listConversations()); } catch { /* keep the existing list */ }
  }, []);

  const init = useCallback(async () => {
    setListLoading(true);
    try {
      const [m, c] = await Promise.all([api.modes(), api.listConversations()]);
      setModes(m); setConversations(c); setError(null);
    } catch (e) {
      setError({ message: (e as ApiError).message ?? "Could not load your conversations.", code: "init" });
    } finally {
      setListLoading(false);
    }
  }, []);
  useEffect(() => { void init(); }, [init]);

  const selectConversation = useCallback(async (id: string) => {
    abortRef.current?.abort();
    setStreaming(false); setError(null); setActiveId(id); setLoadingMessages(true); setMessages([]);
    try {
      const conv = await api.getConversation(id);
      if (activeRef.current !== id) return;
      setMessages(conv.messages.map(fromApi));
      setModeState(conv.mode);
    } catch (e) {
      setError({ message: (e as ApiError).message, code: "load" });
    } finally {
      setLoadingMessages(false);
    }
  }, []);

  const newChat = useCallback(() => {
    abortRef.current?.abort();
    setStreaming(false); setActiveId(null); setMessages([]); setError(null);
  }, []);

  const setMode = useCallback(async (m: string) => {
    setModeState(m);
    if (activeRef.current) {
      try { await api.updateConversation(activeRef.current, { mode: m }); } catch { /* mode still applies per message */ }
    }
  }, []);

  const send = useCallback(async (content: string) => {
    const text = content.trim();
    if (!text || streaming) return;
    setError(null);
    const tmpUser = `tmp-u-${Date.now()}`;
    const tmpAsst = `tmp-a-${Date.now()}`;
    let cid = activeRef.current;
    let created = false;
    const controller = new AbortController();
    abortRef.current = controller;
    setStreaming(true);
    setMessages((p) => [...p, { id: tmpUser, role: "user", content: text }, { id: tmpAsst, role: "assistant", content: "", pending: true }]);
    let asstId = tmpAsst;
    let userId = tmpUser;
    const patchAsst = (fn: (m: UiMessage) => UiMessage) => {
      const target = asstId;
      setMessages((p) => p.map((m) => (m.id === target ? fn(m) : m)));
    };
    try {
      if (!cid) {
        const c = await api.createConversation(mode);
        cid = c.id; created = true;
        setActiveId(c.id); activeRef.current = c.id;
        setConversations((p) => [c, ...p]);
      }
      await streamMessage(cid, text, mode, {
        onStart: (u) => { const old = userId; userId = u.id; setMessages((p) => p.map((m) => (m.id === old ? { ...m, id: u.id } : m))); },
        onText: (d) => patchAsst((m) => ({ ...m, content: m.content + d, toolStatus: undefined })),
        onToolStart: (n) => patchAsst((m) => ({ ...m, toolStatus: `Running ${friendly(n)}…` })),
        onTool: () => patchAsst((m) => ({ ...m, toolStatus: undefined })),
        onDone: (a) => { const old = asstId; asstId = a.id; setMessages((p) => p.map((m) => (m.id === old ? fromApi(a) : m))); },
      }, controller.signal);
      void refreshList();
    } catch (e) {
      const aborted = (e as Error).name === "AbortError";
      setMessages((p) => p.filter((m) => m.id !== userId && m.id !== asstId && m.id !== tmpUser && m.id !== tmpAsst));
      if (created && cid) { void api.deleteConversation(cid).catch(() => {}); setConversations((p) => p.filter((c) => c.id !== cid)); setActiveId(null); activeRef.current = null; }
      if (!aborted) {
        const ae = e as ApiError;
        setError({ message: ae.message || "Something went wrong.", code: ae.code, retryText: text });
      }
    } finally {
      setStreaming(false);
      if (abortRef.current === controller) abortRef.current = null;
    }
  }, [mode, streaming, refreshList]);

  /** Aborts the current response and returns the text so the caller can restore it to the input. */
  const stop = useCallback(() => { abortRef.current?.abort(); }, []);

  const retry = useCallback(() => { if (error?.retryText) void send(error.retryText); else if (error?.code === "init") void init(); else if (error?.code === "load" && activeRef.current) void selectConversation(activeRef.current); }, [error, send, init, selectConversation]);

  const removeConversation = useCallback(async (id: string) => {
    try {
      await api.deleteConversation(id);
      setConversations((p) => p.filter((c) => c.id !== id));
      if (activeRef.current === id) newChat();
    } catch (e) { setError({ message: (e as ApiError).message }); }
  }, [newChat]);

  const renameConversation = useCallback(async (id: string, title: string) => {
    const t = title.trim();
    if (!t) return;
    try {
      const c = await api.updateConversation(id, { title: t });
      setConversations((p) => p.map((x) => (x.id === id ? c : x)));
    } catch (e) { setError({ message: (e as ApiError).message }); }
  }, []);

  const dismissError = useCallback(() => setError(null), []);
  return { modes, mode, setMode, conversations, listLoading, activeId, messages, loadingMessages, streaming, error,
    send, stop, retry, newChat, selectConversation, removeConversation, renameConversation, dismissError };
}
