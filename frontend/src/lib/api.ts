/**
 * Browser client for the UniShield 360 API.
 *
 * - Sessions live in HttpOnly cookies set by the API at sign-in, so every request is
 *   sent with `credentials: "include"`.
 * - Requests that change state echo the readable `unishield_csrf` cookie in the
 *   `X-CSRF-Token` header (double-submit CSRF protection).
 * - When the short-lived access token expires (401), the client refreshes the session
 *   once and retries. If that fails too, `SESSION_EXPIRED_EVENT` is dispatched and the
 *   app returns to the sign-in page.
 * - Every request names the interface language in `Accept-Language`, so the API
 *   returns its error messages in English or Urdu to match.
 */

import { getLocale, tNow } from "@/i18n";
import type { Locale } from "@/i18n/config";

const CSRF_COOKIE = "unishield_csrf";
const CSRF_HEADER = "X-CSRF-Token";
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
const AUTH_PATHS = ["/api/v1/auth/login", "/api/v1/auth/refresh", "/api/v1/auth/logout"];

export type Role = "owner" | "admin" | "faculty" | "security" | "student";

export type CurrentUser = {
  id: number;
  name: string;
  role: Role;
  email: string | null;
  gender: "male" | "female" | null;
  student_roll_no: string | null;
  department: string | null;
  is_active: boolean;
  last_login_at: string | null;
  /** The interface language the user chose; applied whenever they sign in. */
  locale: Locale;
};

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : `Request failed with status ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

/**
 * Base URL of the API. `NEXT_PUBLIC_API_URL` wins when set (use an empty value when the
 * API is served from the same origin, e.g. behind a reverse proxy). Otherwise the API is
 * assumed on port 8000 of the host the page was loaded from: cookies are scoped to the
 * host name, so `localhost` must talk to `localhost` and `127.0.0.1` to `127.0.0.1`.
 */
export function apiBase(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL;
  if (configured !== undefined) return configured.replace(/\/+$/, "");
  if (typeof window === "undefined") return "http://localhost:8000";
  return `${window.location.protocol}//${window.location.hostname}:8000`;
}

/** Absolute URL for an API path such as `/api/v1/video_feed`. */
export function apiUrl(path: string): string {
  return `${apiBase()}${path}`;
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${name}=`;
  for (const part of document.cookie.split(";")) {
    const cookie = part.trim();
    if (cookie.startsWith(prefix)) return decodeURIComponent(cookie.slice(prefix.length));
  }
  return null;
}

/**
 * Whether the browser holds a session at all. The readable CSRF cookie is issued with
 * the refresh token, lives exactly as long and is deleted with it, so without it there
 * is nothing to refresh and no point asking the server.
 */
export function hasSession(): boolean {
  return readCookie(CSRF_COOKIE) !== null;
}

let refreshInFlight: Promise<boolean> | null = null;

/** Refreshes the session; concurrent callers share one request. */
export function refreshSession(): Promise<boolean> {
  refreshInFlight ??= fetch(apiUrl("/api/v1/auth/refresh"), {
    method: "POST",
    credentials: "include",
    headers: { "Accept-Language": getLocale() },
  })
    .then((response) => response.ok)
    .catch(() => false)
    .finally(() => {
      refreshInFlight = null;
    });
  return refreshInFlight;
}

/** Dispatched on `window` when the session has ended and could not be refreshed. */
export const SESSION_EXPIRED_EVENT = "unishield:session-expired";

/**
 * Tells the app the session is gone. The auth provider listens for this and the app
 * shell then navigates to the sign-in page with the client-side router.
 */
function notifySessionExpired(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
}

type ApiInit = RequestInit & {
  /** Do not end the session on a final 401 (used by the session check itself). */
  noRedirect?: boolean;
};

function send(path: string, init: ApiInit): Promise<Response> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (!headers.has("Accept-Language")) headers.set("Accept-Language", getLocale());
  if (!SAFE_METHODS.has(method)) {
    const csrf = readCookie(CSRF_COOKIE);
    if (csrf) headers.set(CSRF_HEADER, csrf);
  }
  if (init.body !== undefined && typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  return fetch(apiUrl(path), { ...init, method, headers, credentials: "include" });
}

/** `fetch` for API paths, with cookies, CSRF and transparent session refresh. */
export async function apiFetch(path: string, init: ApiInit = {}): Promise<Response> {
  const { noRedirect, ...requestInit } = init;
  let response = await send(path, requestInit);
  if (response.status !== 401 || AUTH_PATHS.includes(path)) return response;

  if (hasSession() && (await refreshSession())) {
    // The refresh also rotated the CSRF cookie, which `send` reads again.
    response = await send(path, requestInit);
  }
  if (response.status === 401 && !noRedirect) notifySessionExpired();
  return response;
}

async function errorFrom(response: Response): Promise<ApiError> {
  let detail: unknown = response.statusText;
  try {
    const body = await response.json();
    detail = body?.detail ?? body;
  } catch {
    // Not JSON: keep the status text.
  }
  return new ApiError(response.status, detail);
}

/** Calls the API and parses JSON; throws `ApiError` for any non-2xx response. */
export async function apiJson<T>(path: string, init: ApiInit = {}): Promise<T> {
  const response = await apiFetch(path, init);
  if (!response.ok) throw await errorFrom(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Human-readable message for an error thrown by `apiJson`. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (typeof error.detail === "string") return error.detail;
    if (Array.isArray(error.detail)) {
      return error.detail
        .map((item) => (typeof item === "object" && item && "msg" in item ? String(item.msg) : ""))
        .filter(Boolean)
        .join("; ");
    }
    return tNow("common.errors.requestFailed", { status: String(error.status) });
  }
  if (error instanceof TypeError) return tNow("common.errors.unreachable");
  return error instanceof Error && error.message ? error.message : tNow("common.errors.generic");
}

export async function signIn(email: string, password: string): Promise<CurrentUser> {
  const body = await apiJson<{ user: CurrentUser }>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  return body.user;
}

export async function signOut(): Promise<void> {
  try {
    await apiFetch("/api/v1/auth/logout", { method: "POST" });
  } catch {
    // Signing out locally still works if the server is unreachable.
  }
}

/** Saves the interface language to the signed-in user's account. */
export async function saveMyLocale(locale: Locale): Promise<CurrentUser> {
  return apiJson<CurrentUser>("/api/v1/auth/me", {
    method: "PATCH",
    body: JSON.stringify({ locale }),
  });
}

/** The signed-in user, or null when there is no valid session. */
export async function fetchCurrentUser(): Promise<CurrentUser | null> {
  if (!hasSession()) return null;
  const response = await apiFetch("/api/v1/auth/me", { noRedirect: true });
  if (response.status === 401) return null;
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as CurrentUser;
}
