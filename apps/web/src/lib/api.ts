import { messageFrom } from "@/lib/session";

export type CurrentUser = {
  id: string;
  organization_id: string;
  email: string;
  full_name: string;
  role: string;
};

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function readBody(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

/** Call the Ledgerlane API through the server-side proxy. Paths start with "/". */
export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`/api/proxy${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Could not reach the server. Check your connection.");
  }

  if (response.status === 401) {
      if (typeof window !== "undefined") window.location.href = "/login";
    throw new ApiError(401, "Please sign in again");
  }

  const payload = await readBody(response);
  if (!response.ok) {
    throw new ApiError(
      response.status,
      messageFrom(payload, "Something went wrong"),
    );
  }
  return payload as T;
}

/** Sign in or create an account. On success the server sets the session cookie. */
export async function authRequest(
  action: "login" | "register",
  body: object,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`/api/auth/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Could not reach the server. Check your connection.");
  }

  if (!response.ok) {
    const payload = await readBody(response);
    throw new ApiError(
      response.status,
      messageFrom(payload, "Something went wrong"),
    );
  }
}

export async function signOut(): Promise<void> {
  await fetch("/api/auth/logout", { method: "POST" }).catch(() => undefined);
}