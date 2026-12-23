export type StreamEvent = { event: string; data: Record<string, unknown> };

/** Parse SSE frames across arbitrary network chunk boundaries. */
export function parseFrames(buffer: string): { events: StreamEvent[]; rest: string } {
  const normalized = buffer.replace(/\r\n/g, "\n");
  const frames = normalized.split("\n\n");
  const rest = frames.pop() || "";
  const events: StreamEvent[] = [];
  for (const frame of frames) {
    let event = "message";
    const data: string[] = [];
    for (const line of frame.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (data.length) events.push({ event, data: JSON.parse(data.join("\n")) });
  }
  return { events, rest };
}

export async function readEvents(response: Response, onEvent: (event: StreamEvent) => void) {
  if (!response.body) throw new Error("Empty stream");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const parsed = parseFrames(buffer);
      parsed.events.forEach(onEvent);
      buffer = parsed.rest;
      if (done) break;
    }
  } finally {
    reader.releaseLock();
  }
}
