/* End-to-end check: real FastAPI backend (test-double AI provider) + production Next.js build + real Chromium. */
const { chromium, devices } = require("playwright");
const fs = require("fs");

const APP = process.env.APP_URL || "http://127.0.0.1:3100";
const BACKEND = process.env.BACKEND_URL || "http://127.0.0.1:8000";
const PASSWORD = process.env.APP_PASSWORD, API_TOKEN = process.env.APP_API_TOKEN;
const SHOTS = process.env.SHOTS_DIR || "/tmp/claude-0/shots";
fs.mkdirSync(SHOTS, { recursive: true });

const ALERT = '[role="alert"]:not(#__next-route-announcer__)';
const results = [];
async function check(name, fn) {
  try { await fn(); results.push([name, true]); console.log("PASS", name); }
  catch (e) { results.push([name, false, e.message.split("\n")[0]]); console.log("FAIL", name, "-", e.message.split("\n")[0]); }
}
const assert = (c, m) => { if (!c) throw new Error(m || "assertion failed"); };
const backend = (p) => fetch(`${BACKEND}/api/v1${p}`, { headers: { Authorization: `Bearer ${API_TOKEN}` } }).then((r) => r.json());

// Runs fetch inside the real page so the browser's own (Secure, HttpOnly) cookie is sent.
const pageFetch = (page, url) => page.evaluate(async (u) => { const r = await fetch(u); return [r.status, (await r.text()).slice(0, 200)]; }, url);

async function login(page) {
  await page.goto(`${APP}/login`);
  await page.fill("#pw", PASSWORD);
  await Promise.all([page.waitForURL(`${APP}/`), page.click("button[type=submit]")]);
  await page.getByRole("textbox", { name: "Message" }).waitFor();
}
async function send(page, text) {
  await page.getByRole("textbox", { name: "Message" }).fill(text);
  await page.keyboard.press("Enter");
}

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();

  await check("unauthenticated page redirects to /login and API returns 401", async () => {
    const anon = await browser.newContext();
    const p = await anon.newPage();
    await p.goto(APP + "/");
    assert(p.url().endsWith("/login"), "no redirect: " + p.url());
    const r = await anon.request.get(APP + "/api/backend/conversations");
    assert(r.status() === 401, "status " + r.status());
    const r2 = await anon.request.get(APP + "/api/backend/modes", { headers: { Authorization: `Bearer ${API_TOKEN}` } });
    assert(r2.status() === 401, "bearer header must not bypass login: " + r2.status());
    await anon.close();
  });

  await check("wrong password rejected, correct password signs in", async () => {
    await page.goto(APP + "/login");
    await page.fill("#pw", "nope-nope");
    await page.click("button[type=submit]");
    await page.locator(ALERT).filter({ hasText: "Incorrect" }).waitFor();
    await login(page);
    assert(await page.getByText("How can I help you today?").isVisible());
  });

  await check("session cookie is HttpOnly + SameSite=Strict; API token never reaches the browser", async () => {
    const c = (await ctx.cookies()).find((x) => x.name === "eat_session");
    assert(c && c.httpOnly && c.sameSite === "Strict", JSON.stringify(c));
    const bodies = [];
    page.on("response", async (r) => { try { if (/\.(js|html)$|\/$/.test(r.url().split("?")[0])) bodies.push(await r.text()); } catch {} });
    await page.reload();
    await page.getByRole("textbox", { name: "Message" }).waitFor();
    assert(bodies.length > 0 && !bodies.some((b) => b.includes(API_TOKEN) || b.includes(PASSWORD)), "secret found in client assets");
  });

  await check("nine modes load from the backend", async () => {
    const sel = page.getByRole("combobox", { name: "Response mode" }).locator("option");
    await page.waitForFunction(() => document.querySelectorAll('select[aria-label="Response mode"] option').length === 9, null, { timeout: 10000 });
    assert((await sel.count()) === 9);
  });

  await check("general message streams; markdown table, code block and LaTeX render; history updates", async () => {
    await page.getByRole("combobox", { name: "Response mode" }).selectOption("socratic");
    await send(page, "tell me about whales");
    const a = page.getByTestId("msg-assistant").first();
    await a.locator(".katex-display").waitFor({ timeout: 10000 });
    assert((await a.textContent()).includes("You said: tell me about whales"));
    assert(await a.locator("table").count() === 1, "table");
    assert(await a.locator(".codeblock code.language-python").count() === 1, "code");
    await page.getByRole("button", { name: "Copy response" }).waitFor();
    await page.getByRole("navigation", { name: "Conversations" }).first().getByRole("button", { name: "tell me about whales", exact: true }).waitFor();
    await page.screenshot({ path: `${SHOTS}/desktop-chat.png` });
  });

  await check("math tool runs in the real engine and the trace is shown", async () => {
    await send(page, "what is the determinant of [[2,1],[5,3]]?");
    const a = page.getByTestId("msg-assistant").nth(1);
    await a.getByText("The determinant is").waitFor({ timeout: 10000 });
    await a.locator("summary").click();
    const trace = await a.locator("details").textContent();
    assert(trace.includes("math_determinant") && trace.includes('"answer": 1'), trace.slice(0, 200));
  });

  await check("provider error shows message, Retry works, nothing is left in history", async () => {
    await send(page, "please fail now");
    const alert = page.locator(ALERT).filter({ hasText: "local AI server returned an error" });
    await alert.waitFor();
    assert(await alert.getByRole("button", { name: "Retry" }).isVisible());
    const convs = await backend("/conversations");
    const full = await backend(`/conversations/${convs[0].id}`);
    assert(!full.messages.some((m) => m.content.includes("fail now")), "failed message persisted");
    await page.getByRole("button", { name: "Dismiss error" }).click();
  });

  await check("Stop aborts streaming, restores the draft, and the backend discards the turn", async () => {
    await send(page, "this is slow please");
    await page.getByText("word3").first().waitFor({ timeout: 10000 });
    await page.getByRole("button", { name: "Stop generating" }).click();
    await page.getByRole("button", { name: "Send message" }).waitFor();
    assert((await page.getByRole("textbox", { name: "Message" }).inputValue()) === "this is slow please");
    await page.waitForTimeout(800);
    const convs = await backend("/conversations");
    for (const c of convs) {
      const full = await backend(`/conversations/${c.id}`);
      assert(!full.messages.some((m) => m.content.includes("slow please")), "aborted turn persisted in " + c.title);
    }
  });

  await check("history persists across reload; mode is restored; messages reload", async () => {
    await page.reload();
    const nav = page.getByRole("navigation", { name: "Conversations" }).first();
    await nav.getByRole("button", { name: "tell me about whales", exact: true }).click();
    await page.getByText("You said: tell me about whales").waitFor();
    assert((await page.getByRole("combobox", { name: "Response mode" }).inputValue()) === "socratic");
    assert(await page.locator(".katex").count() >= 2 && await page.locator(".katex-display").count() >= 1, "math not re-rendered from history");
  });

  await check("rename and delete conversation hit the backend", async () => {
    const nav = page.getByRole("navigation", { name: "Conversations" }).first();
    await nav.getByRole("button", { name: "Rename tell me about whales" }).click();
    const input = page.getByRole("textbox", { name: "Conversation title" });
    await input.fill("Whales");
    await input.press("Enter");
    await nav.getByRole("button", { name: "Whales", exact: true }).waitFor();
    assert((await backend("/conversations")).some((c) => c.title === "Whales"));
    await nav.getByRole("button", { name: "Delete Whales" }).click();
    await nav.getByRole("button", { name: "Delete", exact: true }).click();
    await page.getByText("How can I help you today?").waitFor();
    assert(!(await backend("/conversations")).some((c) => c.title === "Whales"));
  });

  await check("unknown resources are 404 and path traversal is rejected (authenticated)", async () => {
    const [st404] = await pageFetch(page, "/api/backend/conversations/does-not-exist");
    assert(st404 === 404, "unknown conversation status " + st404);
    for (const u of ["/api/backend/..%2Fhealth", "/api/backend/%2e%2e/health", "/api/backend/a%2Fb"]) {
      const [st, body] = await pageFetch(page, u);
      assert(st >= 400 && st < 500 && !body.includes('"status":"ok"'), `${u} -> ${st} ${body}`);
    }
  });

  await check("iPhone viewport: drawer navigation, no horizontal overflow, usable composer", async () => {
    const m = await browser.newContext({ ...devices["iPhone 13"] });
    const mp = await m.newPage();
    await login(mp);
    assert(!(await mp.locator("aside").isVisible()), "desktop sidebar visible on phone");
    await send(mp, "mobile hello");
    await mp.getByTestId("msg-assistant").locator(".katex-display").waitFor({ timeout: 10000 });
    const overflow = await mp.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    assert(overflow <= 0, "horizontal overflow " + overflow);
    await mp.getByRole("button", { name: "Open menu" }).click();
    await mp.getByRole("dialog", { name: "Conversations" }).getByRole("button", { name: "mobile hello", exact: true }).waitFor();
    await mp.screenshot({ path: `${SHOTS}/iphone-drawer.png` });
    await mp.keyboard.press("Escape");
    await mp.getByRole("dialog").waitFor({ state: "detached" });
    await mp.screenshot({ path: `${SHOTS}/iphone-chat.png` });
    const fs16 = await mp.getByRole("textbox", { name: "Message" }).evaluate((e) => parseFloat(getComputedStyle(e).fontSize));
    assert(fs16 >= 16, "input font < 16px causes iOS zoom: " + fs16);
    await m.close();
  });

  await check("iPad viewport: persistent sidebar", async () => {
    const t = await browser.newContext({ ...devices["iPad (gen 7)"], viewport: { width: 1024, height: 768 } });
    const tp = await t.newPage();
    await login(tp);
    assert(await tp.locator("aside").isVisible(), "sidebar hidden at 1024px");
    await tp.screenshot({ path: `${SHOTS}/tablet.png` });
    await t.close();
  });

  await check("backend outage: UI shows a clear error with Retry and nothing is saved", async () => {
    process.kill(Number(process.env.BACKEND_PID), "SIGTERM");
    await new Promise((r) => setTimeout(r, 1000));
    await send(page, "hello after outage");
    const alert = page.locator(ALERT).filter({ hasText: "Could not reach the tutor backend" });
    await alert.waitFor({ timeout: 10000 });
    assert(await alert.getByRole("button", { name: "Retry" }).isVisible());
    assert(await page.getByTestId("msg-user").count() === 0, "optimistic message left behind");
    const [st, body] = await pageFetch(page, "/api/backend/modes");
    assert(st === 502 && !body.includes("127.0.0.1"), `status ${st} body ${body}`);
  });

  await check("sign out ends the session (authorised before, 401 after)", async () => {
    const [before] = await pageFetch(page, "/api/backend/modes");
    assert(before === 502, "expected authorised-but-backend-down 502 before logout, got " + before);
    await page.getByRole("button", { name: "Sign out" }).first().click();
    await page.waitForURL(/\/login$/);
    const [after] = await pageFetch(page, "/api/backend/modes");
    assert(after === 401, "still authorised after logout: " + after);
  });

  await browser.close();
  const failed = results.filter((r) => !r[1]);
  console.log(`\nE2E: ${results.length - failed.length}/${results.length} passed`);
  process.exit(failed.length ? 1 : 0);
})();
