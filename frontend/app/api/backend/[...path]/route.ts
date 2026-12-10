import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE, verifySession } from "@/lib/session";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const ALLOWED_METHODS = new Set(["GET", "POST", "PATCH", "DELETE"]);

function err(status: number, code: string, message: string) {
  return NextResponse.json({ error: { code, message } }, { status });
}

async function handler(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  // Defence in depth: the middleware already checks the session.
  if (!(await verifySession(process.env.SESSION_SECRET, req.cookies.get(SESSION_COOKIE)?.value))) {
    return err(401, "unauthorized", "Please sign in.");
  }
  if (!ALLOWED_METHODS.has(req.method)) return err(405, "method_not_allowed", "Method not allowed.");
  const origin = req.headers.get("origin");
  if (req.method !== "GET" && origin && new URL(origin).host !== req.headers.get("host")) {
    return err(403, "forbidden_origin", "Cross-origin request blocked.");
  }
  const backend = process.env.BACKEND_URL;
  const token = process.env.APP_API_TOKEN;
  if (!backend || !token) return err(503, "not_configured", "Backend connection is not configured.");

  const { path } = await ctx.params;
  if (path.some((seg) => !/^[A-Za-z0-9_-]+$/.test(seg))) return err(400, "bad_path", "Invalid path.");
  const url = `${backend.replace(/\/$/, "")}/api/v1/${path.join("/")}${req.nextUrl.search}`;

  const hasBody = req.method === "POST" || req.method === "PATCH";
  let upstream: Response;
  try {
    upstream = await fetch(url, {
      method: req.method,
      headers: { Authorization: `Bearer ${token}`, ...(hasBody ? { "Content-Type": "application/json" } : {}) },
      body: hasBody ? await req.arrayBuffer() : undefined,
      cache: "no-store",
      signal: req.signal,
    });
  } catch {
    return err(502, "backend_unreachable", "Could not reach the tutor backend.");
  }
  const headers = new Headers({ "Cache-Control": "no-store", "X-Accel-Buffering": "no" });
  const ct = upstream.headers.get("content-type");
  if (ct) headers.set("Content-Type", ct);
  return new NextResponse(upstream.status === 204 ? null : upstream.body, { status: upstream.status, headers });
}

export { handler as GET, handler as POST, handler as PATCH, handler as DELETE };
