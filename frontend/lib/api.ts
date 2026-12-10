import { SseParser } from "./sse";

export type Conversation = { id: string; title: string; mode: string; created_at: string; updated_at: string };
export type ToolTrace = { tool: string; arguments: Record<string, unknown>; result: string; is_error: boolean };
export type ApiMessage = {
  id: string; role: "user" | "assistant"; content: string; mode?: string | null;
  tool_trace?: ToolTrace[]; input_tokens?: number; output_tokens?: number; created_at: string;
};
export type ModeInfo = { id: string; label: string };

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

const BASE = "/api/backend";

async function toError(res: Response): Promise<ApiError> {
  let code = "http_error";
  let message = `Request failed (${res.status}).`;
  try {
    const body = await res.json();
    if (body?.error) { code = body.error.code ?? code; message = body.error.message ?? message; }
  } catch { /* non-JSON body */ }
  return new ApiError(res.status, code, message);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { ...(init?.body ? { "Content-Type": "application/json" } : {}), ...init?.headers },
    });
  } catch {
    throw new ApiError(0, "network", "Network error. Check your connection and try again.");
  }
  if (!res.ok) {
    const e = await toError(res);
    if (e.status === 401 && typeof window !== "undefined") window.location.href = "/login";
    throw e;
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

export const api = {
  modes: () => request<ModeInfo[]>("/modes"),
  listConversations: () => request<Conversation[]>("/conversations"),
  createConversation: (mode: string) => request<Conversation>("/conversations", { method: "POST", body: JSON.stringify({ mode }) }),
  getConversation: (id: string) => request<Conversation & { messages: ApiMessage[] }>(`/conversations/${id}`),
  updateConversation: (id: string, patch: { title?: string; mode?: string }) =>
    request<Conversation>(`/conversations/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteConversation: (id: string) => request<void>(`/conversations/${id}`, { method: "DELETE" }),
};

export type StreamHandlers = {
  onStart?: (userMessage: ApiMessage) => void;
  onText?: (delta: string) => void;
  onToolStart?: (name: string) => void;
  onTool?: (name: string, isError: boolean) => void;
  onDone?: (assistant: ApiMessage, meta: { provider: string; model: string }) => void;
};

/** Streams a reply. Resolves when the stream finishes; throws ApiError on failure (including in-stream errors). */
export async function streamMessage(cid: string, content: string, mode: string, h: StreamHandlers, signal?: AbortSignal): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${BASE}/conversations/${cid}/messages/stream`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content, mode }), signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "network", "Network error. Check your connection and try again.");
  }
  if (!res.ok) {
    const e = await toError(res);
    if (e.status === 401 && typeof window !== "undefined") window.location.href = "/login";
    throw e;
  }
  if (!res.body) throw new ApiError(0, "no_stream", "The server did not return a stream.");
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  const parser = new SseParser();
  let finished = false;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      for (const ev of parser.feed(dec.decode(value, { stream: true }))) {
        if (ev.event === "start") h.onStart?.(ev.data.user_message);
        else if (ev.event === "text") h.onText?.(ev.data.delta);
        else if (ev.event === "tool_start") h.onToolStart?.(ev.data.name);
        else if (ev.event === "tool") h.onTool?.(ev.data.name, !!ev.data.is_error);
        else if (ev.event === "done") { finished = true; h.onDone?.(ev.data.assistant_message, { provider: ev.data.provider, model: ev.data.model }); }
        else if (ev.event === "error") throw new ApiError(502, ev.data.code ?? "stream_error", ev.data.message ?? "The response failed.");
      }
    }
  } catch (e) {
    if (e instanceof ApiError || (e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "network", "The connection was interrupted.");
  }
  if (!finished) throw new ApiError(0, "interrupted", "The response was interrupted before it finished.");
}
