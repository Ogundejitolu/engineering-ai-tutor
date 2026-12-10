import { createHash, timingSafeEqual } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE, SESSION_TTL_S, createSession } from "@/lib/session";

export const runtime = "nodejs";
const attempts = new Map<string, number[]>();

function limited(key: string): boolean {
  const now = Date.now();
  const recent = (attempts.get(key) ?? []).filter((t) => now - t < 60_000);
  recent.push(now);
  attempts.set(key, recent);
  return recent.length > 5;
}

const digest = (s: string) => createHash("sha256").update(s).digest();

export async function POST(req: NextRequest) {
  const password = process.env.APP_PASSWORD;
  const secret = process.env.SESSION_SECRET;
  if (!password || !secret || secret.length < 32) {
    return NextResponse.json({ error: { code: "not_configured", message: "Login is not configured on the server." } }, { status: 503 });
  }
  const ip = req.headers.get("x-forwarded-for")?.split(",")[0]?.trim() ?? "local";
  if (limited(ip)) {
    return NextResponse.json({ error: { code: "rate_limited", message: "Too many attempts. Wait a minute." } }, { status: 429 });
  }
  let supplied = "";
  try {
    const body = await req.json();
    supplied = typeof body?.password === "string" ? body.password.slice(0, 200) : "";
  } catch { /* fall through to invalid */ }
  if (!supplied || !timingSafeEqual(digest(supplied), digest(password))) {
    return NextResponse.json({ error: { code: "invalid_credentials", message: "Incorrect password." } }, { status: 401 });
  }
  const res = NextResponse.json({ ok: true });
  res.cookies.set(SESSION_COOKIE, await createSession(secret), {
    httpOnly: true, sameSite: "strict", secure: process.env.NODE_ENV === "production", path: "/", maxAge: SESSION_TTL_S,
  });
  return res;
}
