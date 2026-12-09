import { cookies } from "next/headers";
import {
  API_PREFIX,
  API_URL,
  SESSION_COOKIE,
  isSameOrigin,
  messageFrom,
  sessionCookieOptions,
} from "@/lib/session";

type Context = { params: Promise<{ action: string }> };

const UPSTREAM_PATHS: Record<string, string> = {
  login: "/auth/login",
  register: "/auth/register",
};

function errorResponse(detail: string, status: number): Response {
  return Response.json({ detail }, { status });
}

export async function POST(
  request: Request,
  context: Context,
): Promise<Response> {
  if (!isSameOrigin(request)) return errorResponse("Forbidden", 403);
  const { action } = await context.params;

  if (action === "logout") {
    (await cookies()).delete(SESSION_COOKIE);
    return new Response(null, { status: 204 });
  }

  const upstreamPath = UPSTREAM_PATHS[action];
  if (!upstreamPath) return errorResponse("Not found", 404);

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return errorResponse("The request body must be JSON", 400);
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${API_URL}${API_PREFIX}${upstreamPath}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    return errorResponse("Could not reach the API", 502);
  }

  const payload: unknown = await upstream.json().catch(() => null);
  if (!upstream.ok) {
    return errorResponse(
      messageFrom(payload, "Something went wrong"),
      upstream.status,
    );
  }

  const token = (payload as { access_token?: unknown } | null)?.access_token;
  if (typeof token !== "string") {
    return errorResponse("The API sent an unexpected reply", 502);
  }

  (await cookies()).set(SESSION_COOKIE, token, sessionCookieOptions());
  return Response.json({ ok: true });
}