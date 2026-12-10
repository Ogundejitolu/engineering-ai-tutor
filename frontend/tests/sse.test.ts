import { SseParser } from "@/lib/sse";

test("parses complete events", () => {
  const p = new SseParser();
  const out = p.feed('event: text\ndata: {"delta":"Hi"}\n\nevent: done\ndata: {"ok":true}\n\n');
  expect(out).toEqual([{ event: "text", data: { delta: "Hi" } }, { event: "done", data: { ok: true } }]);
});

test("handles events split across chunks and CRLF", () => {
  const p = new SseParser();
  expect(p.feed('event: text\r\ndata: {"delta":"a')).toEqual([]);
  expect(p.feed('b"}\r\n\r\n')).toEqual([{ event: "text", data: { delta: "ab" } }]);
});

test("ignores malformed JSON and keeps going", () => {
  const p = new SseParser();
  const out = p.feed('event: text\ndata: {oops\n\nevent: text\ndata: {"delta":"ok"}\n\n');
  expect(out).toEqual([{ event: "text", data: { delta: "ok" } }]);
});
