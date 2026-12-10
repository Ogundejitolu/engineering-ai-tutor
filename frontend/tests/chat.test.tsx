import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ChatApp from "@/components/ChatApp";

const MODES = ["general", "simple", "lecture", "step_by_step", "exam_prep", "revision", "socratic", "practical", "quick"].map((id) => ({ id, label: id }));
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const conv = (id: string, title = "New conversation", mode = "general") => ({ id, title, mode, created_at: "t", updated_at: "t" });
const sse = (events: [string, unknown][]) =>
  new Response(new ReadableStream({ start(c) { const e = new TextEncoder(); for (const [n, d] of events) c.enqueue(e.encode(`event: ${n}\ndata: ${JSON.stringify(d)}\n\n`)); c.close(); } }), { headers: { "content-type": "text/event-stream" } });

type Route = (url: string, init?: RequestInit) => Response | Promise<Response> | undefined;
function mockNetwork(routes: Route[]) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    for (const r of routes) { const out = r(url, init); if (out) return out; }
    return json({ error: { code: "x", message: `unmocked ${url}` } }, 500);
  }));
  return calls;
}
const base = (convs = [] as ReturnType<typeof conv>[]): Route[] => [
  (u, i) => (u.endsWith("/modes") ? json(MODES) : undefined),
  (u, i) => (u.endsWith("/conversations") && (!i || !i.method) ? json(convs) : undefined),
];
afterEach(() => vi.unstubAllGlobals());

test("empty state, all nine modes available, suggestion fills the input", async () => {
  mockNetwork(base());
  render(<ChatApp />);
  expect(await screen.findByText("How can I help you today?")).toBeInTheDocument();
  expect(await screen.findByText(/No conversations yet/)).toBeInTheDocument();
  const select = screen.getByRole("combobox", { name: "Response mode" });
  await waitFor(() => expect(within(select).getAllByRole("option")).toHaveLength(9));
  await userEvent.click(screen.getByRole("button", { name: /Explain how vaccines/ }));
  expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue("Explain how vaccines train the immune system");
});

test("sends a message: creates conversation, streams markdown + LaTeX, sends selected mode", async () => {
  const calls = mockNetwork([
    (u, i) => (u.endsWith("/conversations") && i?.method === "POST" ? json(conv("c1"), 201) : undefined),
    (u) => (u.endsWith("/conversations/c1/messages/stream") ? sse([
      ["start", { user_message: { id: "u1", role: "user", content: "hello" } }],
      ["text", { delta: "**Bold** answer with $x^2$" }],
      ["done", { assistant_message: { id: "a1", role: "assistant", content: "**Bold** answer with $x^2$", output_tokens: 5, input_tokens: 7, created_at: "t" }, provider: "p", model: "m" }],
    ]) : undefined),
    ...base(),
  ]);
  render(<ChatApp />);
  await screen.findByText("How can I help you today?");
  await waitFor(() => expect(within(screen.getByRole("combobox", { name: "Response mode" })).getAllByRole("option")).toHaveLength(9));
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "Response mode" }), "socratic");
  await userEvent.type(screen.getByRole("textbox", { name: "Message" }), "hello{Enter}");
  const asst = await screen.findByTestId("msg-assistant");
  await waitFor(() => expect(within(asst).getByText("Bold").tagName).toBe("STRONG"));
  expect(asst.querySelector(".katex")).toBeInTheDocument();
  expect(screen.getByTestId("msg-user")).toHaveTextContent("hello");
  expect(screen.getByText("12 tokens")).toBeInTheDocument();
  const post = calls.find((c) => c.url.endsWith("/messages/stream"))!;
  expect(JSON.parse(post.init!.body as string)).toEqual({ content: "hello", mode: "socratic" });
  expect(calls.find((c) => c.url.endsWith("/conversations") && c.init?.method === "POST")).toBeTruthy();
});

test("shows a loading indicator and tool status while waiting", async () => {
  let release!: () => void;
  const gate = new Promise<void>((r) => (release = r));
  mockNetwork([
    (u, i) => (u.endsWith("/conversations") && i?.method === "POST" ? json(conv("c1"), 201) : undefined),
    (u) => (u.endsWith("/messages/stream") ? new Response(new ReadableStream({ async start(c) {
      const e = new TextEncoder();
      c.enqueue(e.encode('event: start\ndata: {"user_message":{"id":"u1","role":"user","content":"q"}}\n\n'));
      c.enqueue(e.encode('event: tool_start\ndata: {"name":"math_determinant"}\n\n'));
      await gate;
      c.enqueue(e.encode('event: done\ndata: {"assistant_message":{"id":"a1","role":"assistant","content":"Done","created_at":"t"}}\n\n'));
      c.close();
    } })) : undefined),
    ...base(),
  ]);
  render(<ChatApp />);
  await userEvent.type(await screen.findByRole("textbox", { name: "Message" }), "q{Enter}");
  expect(await screen.findByRole("status", { name: "Assistant is responding" })).toHaveTextContent("Running determinant");
  expect(screen.getByRole("button", { name: "Stop generating" })).toBeInTheDocument();
  release();
  expect(await screen.findByText("Done")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Stop generating" })).toBeNull();
});

test("error shows a message and Retry resends the same text", async () => {
  let attempt = 0;
  const calls = mockNetwork([
    (u, i) => (u.endsWith("/conversations") && i?.method === "POST" ? json(conv("c" + ++attempt), 201) : undefined),
    (u) => (u.endsWith("/messages/stream") ? (attempt === 1
      ? json({ error: { code: "provider_quota_exhausted", message: "The AI provider account has no remaining credit." } }, 503)
      : sse([["start", { user_message: { id: "u2", role: "user", content: "try me" } }], ["done", { assistant_message: { id: "a2", role: "assistant", content: "Recovered", created_at: "t" } }]])) : undefined),
    (u, i) => (i?.method === "DELETE" ? new Response(null, { status: 204 }) : undefined),
    ...base(),
  ]);
  render(<ChatApp />);
  await userEvent.type(await screen.findByRole("textbox", { name: "Message" }), "try me{Enter}");
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("no remaining credit");
  expect(screen.queryByTestId("msg-user")).toBeNull();
  await userEvent.click(within(alert).getByRole("button", { name: "Retry" }));
  expect(await screen.findByText("Recovered")).toBeInTheDocument();
  const bodies = calls.filter((c) => c.url.endsWith("/messages/stream")).map((c) => JSON.parse(c.init!.body as string).content);
  expect(bodies).toEqual(["try me", "try me"]);
});

test("in-stream error event is surfaced", async () => {
  mockNetwork([
    (u, i) => (u.endsWith("/conversations") && i?.method === "POST" ? json(conv("c1"), 201) : undefined),
    (u) => (u.endsWith("/messages/stream") ? sse([["start", { user_message: { id: "u", role: "user", content: "x" } }], ["error", { code: "provider_rate_limited", message: "The AI provider is rate limiting requests. Try again shortly." }]]) : undefined),
    (u, i) => (i?.method === "DELETE" ? new Response(null, { status: 204 }) : undefined),
    ...base(),
  ]);
  render(<ChatApp />);
  await userEvent.type(await screen.findByRole("textbox", { name: "Message" }), "x{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("rate limiting");
});

test("history: lists, opens, renames and deletes conversations via the API", async () => {
  const calls = mockNetwork([
    (u, i) => (u.endsWith("/conversations/c1") && i?.method === "PATCH" ? json(conv("c1", "Ohm", "lecture")) : undefined),
    (u, i) => (i?.method === "DELETE" ? new Response(null, { status: 204 }) : undefined),
    (u) => (u.endsWith("/conversations/c1") ? json({ ...conv("c1", "Circuits", "lecture"), messages: [
      { id: "m1", role: "user", content: "What is Ohm's law?", created_at: "t" },
      { id: "m2", role: "assistant", content: "$V = IR$", created_at: "t" }] }) : undefined),
    ...base([conv("c1", "Circuits", "lecture")]),
  ]);
  render(<ChatApp />);
  const nav = within((await screen.findAllByRole("navigation", { name: "Conversations" }))[0]);
  await userEvent.click(await nav.findByRole("button", { name: "Circuits" }));
  expect(await screen.findByText("What is Ohm's law?")).toBeInTheDocument();
  expect(screen.getByRole("combobox", { name: "Response mode" })).toHaveValue("lecture");

  await userEvent.click(nav.getByRole("button", { name: "Rename Circuits" }));
  const input = screen.getByRole("textbox", { name: "Conversation title" });
  await userEvent.clear(input);
  await userEvent.type(input, "Ohm{Enter}");
  await waitFor(() => expect(nav.getByRole("button", { name: "Ohm" })).toBeInTheDocument());
  expect(calls.some((c) => c.init?.method === "PATCH" && JSON.parse(c.init.body as string).title === "Ohm")).toBe(true);

  await userEvent.click(nav.getByRole("button", { name: "Delete Ohm" }));
  await userEvent.click(nav.getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(nav.queryByRole("button", { name: "Ohm" })).toBeNull());
  expect(calls.some((c) => c.init?.method === "DELETE" && c.url.endsWith("/conversations/c1"))).toBe(true);
  expect(await screen.findByText("How can I help you today?")).toBeInTheDocument();
});

test("initial load failure shows an error with working Retry", async () => {
  let ok = false;
  mockNetwork([(u) => (u.endsWith("/modes") ? (ok ? json(MODES) : json({ error: { code: "backend_unreachable", message: "Could not reach the tutor backend." } }, 502)) : undefined),
    (u) => (u.endsWith("/conversations") ? (ok ? json([]) : json({ error: { code: "backend_unreachable", message: "Could not reach the tutor backend." } }, 502)) : undefined)]);
  render(<ChatApp />);
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Could not reach the tutor backend.");
  ok = true;
  await userEvent.click(within(alert).getByRole("button", { name: "Retry" }));
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
});

test("send is disabled for blank input and Shift+Enter inserts a newline", async () => {
  mockNetwork(base());
  render(<ChatApp />);
  const send = await screen.findByRole("button", { name: "Send message" });
  expect(send).toBeDisabled();
  const box = screen.getByRole("textbox", { name: "Message" });
  await userEvent.type(box, "a{Shift>}{Enter}{/Shift}b");
  expect(box).toHaveValue("a\nb");
  expect(send).toBeEnabled();
});
