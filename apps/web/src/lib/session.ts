export const SESSION_COOKIE = "ledgerlane_session";

/** Where the FastAPI backend lives. Set API_URL in .env.local to change it. */
export const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

export const API_PREFIX = "/api/v1";

/** Matches the API's 60-minute access token. */
export const SESSION_MAX_AGE_SECONDS = 60 * 60;

/**
 * Secure cookies are only sent over HTTPS. Set COOKIE_SECURE=true when the app is
 * served over HTTPS, and COOKIE_SECURE=false to run the production build on plain
 * http://localhost. Without a setting, production mode means secure.
 */
function cookieSecure(): boolean {
  const override = process.env.COOKIE_SECURE;
  if (override === "true") return true;
  if (override === "false") return false;
  return process.env.NODE_ENV === "production";
}

export function sessionCookieOptions() {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: cookieSecure(),
    path: "/",
    maxAge: SESSION_MAX_AGE_SECONDS,
  };
}

/**
 * Browsers send an Origin header on cross-site writes. Accept the request only if
 * that origin is the host the browser itself was talking to. The Host header is set
 * by the browser and cannot be forged by a page on another site.
 */
export function isSameOrigin(request: Request): boolean {
  const origin = request.headers.get("origin");
  if (origin === null) return true;

  const forwarded = request.headers.get("x-forwarded-host");
  const host = (forwarded ?? request.headers.get("host") ?? "")
    .split(",")[0]
    .trim();
  if (host === "") return false;

  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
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