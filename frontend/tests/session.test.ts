import { createSession, verifySession } from "@/lib/session";

const SECRET = "x".repeat(40);

test("valid token verifies", async () => {
  expect(await verifySession(SECRET, await createSession(SECRET))).toBe(true);
});
test("tampered, wrong-secret, expired, malformed and missing tokens are rejected", async () => {
  const t = await createSession(SECRET);
  const [exp, sig] = t.split(".");
  expect(await verifySession(SECRET, `${Number(exp) + 1000}.${sig}`)).toBe(false);
  expect(await verifySession("y".repeat(40), t)).toBe(false);
  expect(await verifySession(SECRET, t, Date.now() + 8 * 24 * 3600 * 1000)).toBe(false);
  expect(await verifySession(SECRET, "garbage")).toBe(false);
  expect(await verifySession(SECRET, undefined)).toBe(false);
});
test("short or missing secret fails closed", async () => {
  expect(await verifySession("short", await createSession("short"))).toBe(false);
  expect(await verifySession(undefined, await createSession(SECRET))).toBe(false);
});
