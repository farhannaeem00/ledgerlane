import { cookies } from "next/headers";
import {
  API_PREFIX,
  API_URL,
  SESSION_COOKIE,
  isSameOrigin,
} from "@/lib/session";

type Context = { params: Promise<{ path: string[] }> };

const FORWARDED_REQUEST_HEADERS = ["content-type", "accept"];
const FORWARDED_RESPONSE_HEADERS = ["content-type", "content-disposition"];

async function handle(request: Request, context: Context): Promise<Response> {
  const isRead = request.method === "GET" || request.method === "HEAD";
  if (!isRead && !isSameOrigin(request)) {
    return Response.json({ detail: "Forbidden" }, { status: 403 });
  }

  const { path } = await context.params;
  if (path.some((segment) => segment === "." || segment === "..")) {
    return Response.json({ detail: "Invalid path" }, { status: 400 });
  }

  const jar = await cookies();
  const token = jar.get(SESSION_COOKIE)?.value;
  if (!token) {
    return Response.json({ detail: "Not authenticated" }, { status: 401 });
  }

  const { search } = new URL(request.url);
  const target = `${API_URL}${API_PREFIX}/${path.map(encodeURIComponent).join("/")}${search}`;

  const headers = new Headers({ Authorization: `Bearer ${token}` });
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body: isRead ? undefined : await request.arrayBuffer(),
      redirect: "manual",
      cache: "no-store",
    });
  } catch {
    return Response.json({ detail: "Could not reach the API" }, { status: 502 });
  }

  // The token has expired or is no longer valid, so forget it.
  if (upstream.status === 401) jar.delete(SESSION_COOKIE);

  const responseHeaders = new Headers();
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  return new Response(upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}

export {
  handle as GET,
  handle as POST,
  handle as PUT,
  handle as PATCH,
  handle as DELETE,
};