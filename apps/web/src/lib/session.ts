export const SESSION_COOKIE = "ledgerlane_session";

/** Where the FastAPI backend lives. Set API_URL in .env.local to change it. */
export const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

export const API_PREFIX = "/api/v1";

/** Matches the API's 60-minute access token. */
export const SESSION_MAX_AGE_SECONDS = 60 * 60;

export function sessionCookieOptions() {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: SESSION_MAX_AGE_SECONDS,
  };
}

/** Browsers send an Origin header on cross-site writes. Reject it if it is not ours. */
export function isSameOrigin(request: Request): boolean {
  const origin = request.headers.get("origin");
  if (origin === null) return true;
  return origin === new URL(request.url).origin;
}

/** Turn the API's error body into one readable message. */
export function messageFrom(payload: unknown, fallback: string): string {
  const detail = (payload as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const first = detail[0] as { msg?: unknown } | undefined;
    if (typeof first?.msg === "string") return first.msg;
  }
  return fallback;
}