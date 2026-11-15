import { describeApiError } from "./errorMessages";
import { readTokens, saveTokens } from "./session";
import type { ApiEnvelope, ApiErrorEnvelope, TokenPair } from "./types";

/**
 * The only place that knows how to talk to the backend.
 *
 * Three rules live here so no screen has to repeat them:
 *
 * 1. **Callers pass a path under the API version, and it ends with a slash.**
 *    `API_PREFIX` supplies `/api/v1`, so a caller writes `/users/me/` and the
 *    version is not repeated in thirty places. Django's APPEND_SLASH can only
 *    redirect a GET, so a POST without the slash answers 500 rather than
 *    redirecting.
 * 2. **One response shape.** Success answers `{success, message, data}`; a
 *    refusal answers `{error: {code, message, details}}`. DRF's own auth errors
 *    are folded into the second server-side. A caller sees `data` or an
 *    `ApiError`.
 * 3. **A 401 refreshes once, then retries.** A second 401 means the session is
 *    genuinely gone, so it clears rather than looping.
 */

const BASE_URL = process.env.EXPO_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

/**
 * The API version, in one place.
 *
 * The backend serves `/api/v1/` and nothing else — there is no unversioned mount
 * to fall back on, so a mismatch here fails loudly at the first request rather
 * than quietly answering from an older contract. Bumping this is the whole
 * client-side change for a v2.
 */
const API_PREFIX = "/api/v1";

export class ApiError extends Error {
  readonly status: number;
  /**
   * The stable identifier for the refusal, from the backend's `ErrorCode`.
   *
   * Screens decide from this — never from `message`, which is English prose and
   * may be reworded without the API version changing.
   */
  readonly code?: string;
  /** Per-field problems, keyed by field name. */
  readonly details?: Record<string, string[]>;

  constructor(
    message: string,
    status: number,
    options: { code?: string; details?: Record<string, string[]> } = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = options.code;
    this.details = options.details;
  }

  /** True when the caller's credentials were rejected and a login is needed. */
  get isUnauthenticated(): boolean {
    return this.status === 401;
  }
}

/**
 * In-memory copy of the tokens.
 *
 * Kept alongside the keystore because every request would otherwise pay an
 * async keystore read, and a request that needs a token already has a session.
 */
let tokens: TokenPair | null = null;

export function setTokens(next: TokenPair | null): void {
  tokens = next;
}

export async function loadTokens(): Promise<TokenPair | null> {
  tokens = await readTokens();
  return tokens;
}

function withTrailingSlash(path: string): string {
  // The slash belongs to the path, not to the query: appending it blindly turns
  // `?scope=mine` into `?scope=mine/`, which the server reads as a value.
  const queryStart = path.indexOf("?");
  const base = queryStart === -1 ? path : path.slice(0, queryStart);
  const query = queryStart === -1 ? "" : path.slice(queryStart);

  return `${base.endsWith("/") ? base : `${base}/`}${query}`;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  /** Attach the access token, and refresh it on a 401. Default true. */
  authenticated?: boolean;
  signal?: AbortSignal;
}

async function send(
  path: string,
  options: RequestOptions,
  accessToken: string | null,
): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  return fetch(`${BASE_URL}${API_PREFIX}${withTrailingSlash(path)}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  });
}

/** A refresh already in flight, so concurrent 401s share one refresh. */
let refreshInFlight: Promise<TokenPair | null> | null = null;

async function refreshTokens(): Promise<TokenPair | null> {
  if (!tokens) {
    return null;
  }

  // The refresh endpoint is public and takes the token in the body; it is the
  // one call that must not try to refresh itself.
  const response = await fetch(`${BASE_URL}${API_PREFIX}/auth/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ refresh: tokens.refresh }),
  });

  if (!response.ok) {
    return null;
  }

  const payload = (await response.json()) as ApiEnvelope<{ access: string }>;
  // The backend does not rotate the refresh token, so only the access token
  // changes. Keeping the old refresh token is correct here.
  const next: TokenPair = { access: payload.data.access, refresh: tokens.refresh };
  await saveTokens(next);
  tokens = next;
  return next;
}

export async function request<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const authenticated = options.authenticated ?? true;
  const accessToken = authenticated ? tokens?.access ?? null : null;

  let response = await send(path, options, accessToken);

  if (response.status === 401 && authenticated) {
    refreshInFlight ??= refreshTokens().finally(() => {
      refreshInFlight = null;
    });
    const refreshed = await refreshInFlight;

    if (refreshed) {
      response = await send(path, options, refreshed.access);
    }
  }

  const raw = await response.text();
  const payload = raw ? (JSON.parse(raw) as unknown) : null;

  if (response.ok) {
    // The health probe answers {"status": "ok"} with no envelope, so an
    // endpoint without `data` is passed through rather than treated as empty.
    if (payload && typeof payload === "object" && "data" in payload) {
      return (payload as ApiEnvelope<T>).data;
    }
    return payload as T;
  }

  throw toApiError(payload, response.status);
}

function toApiError(payload: unknown, status: number): ApiError {
  if (payload && typeof payload === "object") {
    const envelope = payload as Partial<ApiErrorEnvelope>;
    const failure = envelope.error;
    if (failure && typeof failure.message === "string") {
      return new ApiError(failure.message, status, {
        code: failure.code,
        details: failure.details,
      });
    }
  }
  // Not the envelope at all: a proxy error page, or the host answered nothing
  // shaped. There is no code to branch on, so the status is all there is.
  return new ApiError("The server could not be reached.", status);
}

/**
 * Turn an unknown thrown value into a sentence worth showing a user.
 *
 * Screens render this directly, so it must never leak a stack trace or a JSON
 * blob — a network failure is the common case on a phone and needs plain words.
 */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    // Localised from `code`, never from `message` — see errorMessages.ts.
    return describeApiError(error);
  }
  if (error instanceof TypeError) {
    // fetch rejects with a TypeError when the host is unreachable, which is what
    // a wrong EXPO_PUBLIC_API_URL or a stopped dev server looks like.
    return `Cannot reach the server at ${BASE_URL}.`;
  }
  return "Something went wrong. Please try again.";
}

export const API_BASE_URL = BASE_URL;
