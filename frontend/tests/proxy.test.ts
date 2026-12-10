import { NextRequest } from "next/server";
import { GET, POST } from "@/app/api/backend/[...path]/route";
import { createSession, SESSION_COOKIE } from "@/lib/session";

const SECRET = "s".repeat(40);
const ctx = (path: string[]) => ({ params: Promise.resolve({ path }) });

async function req(url: string, init: RequestInit & { cookie?: boolean } = {}) {
  const headers = new Headers(init.headers);
  if (init.cookie !== false) headers.set("cookie", `${SESSION_COOKIE}=${await createSession(SECRET)}`);
  headers.set("host", "app.test");
  return new NextRequest(`http://app.test${url}`, { ...(init as object), headers } as ConstructorParameters<typeof NextRequest>[1]);
}

beforeEach(() => {
  process.env.SESSION_SECRET = SECRET;
  process.env.BACKEND_URL = "http://backend.test";
  process.env.APP_API_TOKEN = "server-secret-token";
});
afterEach(() => vi.restoreAllMocks());

test("rejects requests without a valid session and never calls the backend", async () => {
  const f = vi.spyOn(globalThis, "fetch");
  const res = await GET(await req("/api/backend/modes", { cookie: false }), ctx(["modes"]));
  expect(res.status).toBe(401);
  expect(f).not.toHaveBeenCalled();
});

test("forwards to the backend with the server-side bearer token only", async () => {
  const f = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify([{ id: "general" }]), { headers: { "content-type": "application/json" } }));
  const res = await GET(await req("/api/backend/modes?x=1", { headers: { authorization: "Bearer attacker", cookie: "" } }), ctx(["modes"]));
  expect(res.status).toBe(200);
  const [url, init] = f.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("http://backend.test/api/v1/modes?x=1");
  expect((init.headers as Record<string, string>).Authorization).toBe("Bearer server-secret-token");
  expect(JSON.stringify(await res.json())).not.toContain("server-secret-token");
});

test("blocks path traversal and cross-origin writes", async () => {
  const f = vi.spyOn(globalThis, "fetch");
  expect((await GET(await req("/api/backend/x"), ctx(["..", "health"]))).status).toBe(400);
  expect((await GET(await req("/api/backend/x"), ctx(["a%2f"]))).status).toBe(400);
  const cross = await POST(await req("/api/backend/conversations", { method: "POST", body: "{}", headers: { origin: "https://evil.test" } }), ctx(["conversations"]));
  expect(cross.status).toBe(403);
  expect(f).not.toHaveBeenCalled();
});

test("reports backend outage and missing configuration safely", async () => {
  vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("ECONNREFUSED 10.0.0.5"));
  const res = await GET(await req("/api/backend/modes"), ctx(["modes"]));
  expect(res.status).toBe(502);
  expect(JSON.stringify(await res.json())).not.toContain("10.0.0.5");
  delete process.env.APP_API_TOKEN;
  expect((await GET(await req("/api/backend/modes"), ctx(["modes"]))).status).toBe(503);
});
