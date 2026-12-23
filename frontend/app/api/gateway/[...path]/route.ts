import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const COOKIE = "twiggy_session";
const BACKEND = process.env.BACKEND_URL || "http://127.0.0.1:8000";

async function handle(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  if (request.method !== "GET" && request.method !== "HEAD") {
    const origin = request.headers.get("origin");
    const expectedOrigin = process.env.PUBLIC_ORIGIN || request.nextUrl.origin;
    if (origin && origin !== expectedOrigin) return NextResponse.json({ detail: "Invalid origin" }, { status: 403 });
  }
  if (path.join("/") === "session/logout" && request.method === "POST") {
    const response = NextResponse.json({ ok: true });
    response.cookies.delete(COOKIE);
    return response;
  }
  if (path[0] !== "api" || path.some(part => part === "." || part === "..")) {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }
  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  const token = request.cookies.get(COOKIE)?.value;
  if (token) headers.set("authorization", "Bearer " + token);
  try {
    const upstream = await fetch(BACKEND + "/" + path.map(encodeURIComponent).join("/") + request.nextUrl.search, {
      method: request.method, headers, cache: "no-store",
      body: request.method === "GET" || request.method === "HEAD" ? undefined : await request.arrayBuffer(),
      signal: request.signal,
    });
    const authPath = path.join("/") === "api/auth/login" || path.join("/") === "api/auth/signup";
    if (authPath && upstream.ok) {
      const data = await upstream.json();
      const response = NextResponse.json({ ok: true }, { status: upstream.status });
      response.cookies.set(COOKIE, data.access_token, {
        httpOnly: true, sameSite: "lax", secure: process.env.COOKIE_SECURE === "1" || request.nextUrl.protocol === "https:",
        path: "/", maxAge: data.expires_in || 86400,
      });
      return response;
    }
    const responseHeaders = new Headers({ "cache-control": "no-store, no-transform" });
    responseHeaders.set("content-type", upstream.headers.get("content-type") || "application/json");
    if (upstream.headers.get("content-type")?.includes("text/event-stream")) responseHeaders.set("x-accel-buffering", "no");
    return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
  } catch {
    return NextResponse.json({ detail: "The API is unavailable. Check the backend server." }, { status: 503 });
  }
}

export { handle as GET, handle as POST, handle as PUT, handle as PATCH, handle as DELETE };
