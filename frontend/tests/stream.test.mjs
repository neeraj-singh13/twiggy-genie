import test from "node:test";
import assert from "node:assert/strict";
import { parseFrames, readEvents } from "../lib/stream.ts";

test("SSE frames survive split chunks and comments", () => {
  const first = parseFrames(': keep-alive\n\nevent: tool\ndata: {"name":"view_');
  assert.deepEqual(first.events, []);
  const second = parseFrames(first.rest + 'cart","status":"done"}\n\nevent: delta\ndata: {"text":"Hi"}\n\n');
  assert.deepEqual(second.events.map(e => e.event), ["tool", "delta"]);
  assert.equal(second.events[0].data.name, "view_cart");
  assert.equal(second.rest, "");
});

test("reader decodes unicode split across byte boundaries", async () => {
  const bytes = new TextEncoder().encode('event: delta\r\ndata: {"text":"₹343"}\r\n\r\n');
  const response = new Response(new ReadableStream({
    start(controller) {
      for (const byte of bytes) controller.enqueue(Uint8Array.of(byte));
      controller.close();
    }
  }));
  const events = [];
  await readEvents(response, event => events.push(event));
  assert.equal(events[0].data.text, "₹343");
});
