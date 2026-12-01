import {
  create,
  isAxiosError,
  isCancel,
  type AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from "axios";

import { describeApiError } from "./errorMessages";
import { readTokens, saveTokens } from "./session";
import type { TokenPair } from "./types";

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
 *    `ApiError` — never an `AxiosError`, a raw status number, or a JSON blob.
 * 3. **A 401 refreshes once, then retries.** A second 401 means the session is
 *    genuinely gone, so it clears rather than looping.
 *
 * Axios rather than `fetch`, matching the admin console: it carries a request
 * timeout (`fetch` has none, so a dead backend hangs a phone screen forever),
 * encodes `params`, and gives one error shape to normalise instead of the
 * `TypeError`-on-network-failure that `fetch` invents.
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

/** How long a request may take before it is treated as unreachable. */
const TIMEOUT_MS = 15_000;

/**
 * One field's problems, as DRF reports them.
 *
 * A leaf field is a list of sentences. A nested serializer is an object keyed by
 * its own fields — `location: { latitude: [...] }` — and a list serializer is an
 * array of those. The shape is recursive, so the type is too: assuming a flat
 * `Record<string, string[]>` is what makes `fieldError("location")` silently
 * return nothing when the error is really one level down.
 */
export type FieldErrors =
  | string[]
  | { [field: string]: FieldErrors }
  | FieldErrors[];

/** Every field-level problem on a refusal, keyed by field name. */
export type ErrorDetails = { [field: string]: FieldErrors };

/** A refusal, or a failure to reach the API at all. */
export class ApiError extends Error {
  /**
   * The HTTP status, or **0** when no response arrived — the host was
   * unreachable, or the request timed out. There is no status to report in that
   * case, and inventing a 500 would blame the server for a network fault.
   */
  readonly status: number;
  /**
   * The stable identifier for the refusal, from the backend's `ErrorCode`.
   *
   * Screens decide from this — never from `message`, which is English prose and
   * may be reworded without the API version changing.
   */
  readonly code?: string;
  /**
   * Per-field problems, keyed by field name. Always an object, never null, and
   * possibly nested — see `FieldErrors`.
   */
  readonly details: ErrorDetails;
  /**
   * The server's correlation id for this failure, from the error envelope.
   *
   * The id a person quotes to support: the same value is on the `X-Request-ID`
   * response header and on every log line the request wrote. Absent when no
   * response arrived at all — there is no server to have named it.
   */
  readonly requestId?: string;

  constructor(
    message: string,
    status: number,
    options: { code?: string; details?: ErrorDetails; requestId?: string } = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = options.code;
    this.details = options.details ?? {};
    this.requestId = options.requestId;
  }

  /** True when the caller's credentials were rejected and a login is needed. */
  get isUnauthenticated(): boolean {
    return this.status === 401;
  }

  /** True when nothing answered: the backend is down, or the URL is wrong. */
  get isUnreachable(): boolean {
    return this.status === 0;
  }

  /**
   * The first problem recorded against one field, if any.
   *
   * A dotted path reaches into a nested serializer: `fieldError("location.latitude")`.
   * Arrays along the way are entered at their first element, because that is the
   * one a form is showing.
   */
  fieldError(path: string): string | undefined {
    // Walked as `unknown` rather than as `FieldErrors`: each step has to narrow
    // (array? object? leaf?), and a union cannot express "the value one level
    // down" without a cast at every step.
    let node: unknown = this.details;
    for (const segment of path.split(".")) {
      // A list serializer reports per element; a form shows the first.
      if (Array.isArray(node)) {
        node = node[0];
      }
      if (typeof node !== "object" || node === null) {
        return undefined;
      }
      node = (node as Record<string, unknown>)[segment];
    }
    // The path landed on a leaf: its messages are the strings in the list.
    if (Array.isArray(node)) {
      return node.find((entry): entry is string => typeof entry === "string");
    }
    return undefined;
  }
}

interface SuccessEnvelope<T> {
  success: true;
  message: string;
  data: T;
}

interface FailureEnvelope {
  error: {
    code: string;
    message: string;
    details?: ErrorDetails;
    /** The same value as the response's `X-Request-ID` header. */
    request_id?: string;
  };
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

/**
 * Put the slash before the query, not after it.
 *
 * Appending blindly turns `?scope=mine` into `?scope=mine/`, which the server
 * reads as a value — a filter that silently matches nothing.
 */
function withTrailingSlash(path: string): string {
  const queryStart = path.indexOf("?");
  const base = queryStart === -1 ? path : path.slice(0, queryStart);
  const query = queryStart === -1 ? "" : path.slice(queryStart);
  return `${base.endsWith("/") ? base : `${base}/`}${query}`;
}

/** Turn anything axios can reject with into the one error class. */
function toApiError(error: AxiosError): ApiError {
  const response = error.response;

  if (response) {
    const failure = (response.data as Partial<FailureEnvelope> | null)?.error;
    if (failure) {
      return new ApiError(failure.message, response.status, {
        code: failure.code,
        details: failure.details,
        requestId: failure.request_id,
      });
    }
    // A status with no envelope: a proxy error page, or the host answered
    // nothing shaped. There is no code to branch on, so the status is all there is.
    return new ApiError(
      `The server answered ${response.status} without an error body.`,
      response.status,
    );
  }

  if (error.code === "ECONNABORTED" || error.code === "ETIMEDOUT") {
    return new ApiError(
      `The API did not answer within ${TIMEOUT_MS / 1000} seconds.`,
      0,
    );
  }

  return new ApiError("Cannot reach the API. Is the backend running?", 0);
}

/** Fields this client adds to a request config; axios ignores unknown keys. */
interface QuestlyRequestConfig extends AxiosRequestConfig {
  /** Attach the access token, and refresh it on a 401. Default true. */
  authenticated?: boolean;
  /** Set once a request has already been retried after a refresh. */
  retried?: boolean;
}

export const http = create({
  // Absolute, unlike the console: a phone has no origin to resolve a relative
  // path against, so the host comes from `EXPO_PUBLIC_API_URL` at build time.
  baseURL: `${BASE_URL}${API_PREFIX}`,
  timeout: TIMEOUT_MS,
  headers: { Accept: "application/json" },
});

http.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const request = config as QuestlyRequestConfig;
  if (request.authenticated === false) {
    return config;
  }
  if (tokens) {
    config.headers.Authorization = `Bearer ${tokens.access}`;
  }
  return config;
});

/** A refresh already in flight, so concurrent 401s share one refresh. */
let refreshInFlight: Promise<TokenPair | null> | null = null;

function refreshTokens(): Promise<TokenPair | null> {
  refreshInFlight ??= performRefresh().finally(() => {
    refreshInFlight = null;
  });
  return refreshInFlight;
}

async function performRefresh(): Promise<TokenPair | null> {
  if (!tokens) {
    return null;
  }

  try {
    // `authenticated: false` is what stops the interceptor from trying to
    // refresh the refresh: a 401 here becomes an `ApiError` like any other,
    // which the catch below reads as "this session is over".
    const publicCall: QuestlyRequestConfig = { authenticated: false };
    const response = await http.post<SuccessEnvelope<{ access: string }>>(
      "/auth/refresh/",
      { refresh: tokens.refresh },
      publicCall,
    );

    // The backend does not rotate the refresh token, so only the access token
    // changes. Keeping the old refresh token is correct here.
    const next: TokenPair = {
      access: response.data.data.access,
      refresh: tokens.refresh,
    };
    // The keystore write must succeed before the in-memory copy is used, or a
    // restart would keep a token the next request no longer matches.
    await saveTokens(next);
    tokens = next;
    return next;
  } catch {
    return null;
  }
}

http.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    // A cancellation is not a failure. TanStack Query aborts a request when its
    // observer goes away, and turning that into an `ApiError` would show the
    // user an error for navigating away.
    if (isCancel(error)) {
      throw error;
    }
    if (!isAxiosError(error)) {
      throw new ApiError("The request could not be sent.", 0);
    }

    const config = error.config as
      | (InternalAxiosRequestConfig & QuestlyRequestConfig)
      | undefined;
    const rejected = error.response?.status === 401;

    // One retry, and only for a request that claimed to be authenticated: a
    // login that answers 401 is a wrong password, not an expired session.
    if (rejected && config && config.authenticated !== false && !config.retried) {
      const refreshed = await refreshTokens();
      if (refreshed) {
        // The request interceptor re-attaches the token from `tokens`, which
        // `performRefresh` has already replaced.
        const retry: QuestlyRequestConfig = { ...config, retried: true };
        return http.request(retry);
      }
    }

    throw toApiError(error);
  },
);

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  /** Query values, encoded by axios rather than pasted into the path. */
  params?: Record<string, string | number | boolean | undefined>;
  /** Attach the access token, and refresh it on a 401. Default true. */
  authenticated?: boolean;
  signal?: AbortSignal;
}

/**
 * Call the API and return the payload inside the success envelope.
 *
 * A path is version-relative: pass `/users/me/`, not `/api/v1/users/me/`.
 * Query strings are better passed as `params` than pasted into the path, so
 * axios encodes them:
 *
 * ```ts
 * await request("quests/", { params: { scope: "mine" } });
 * ```
 */
export async function request<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const config: QuestlyRequestConfig = {
    url: withTrailingSlash(path),
    method: options.method ?? "GET",
    data: options.body,
    params: options.params,
    signal: options.signal,
    authenticated: options.authenticated ?? true,
  };

  const response = await http.request<unknown>(config);
  const payload = response.data;

  // The health probe answers `{"status":"ok"}` with no envelope, so a payload
  // without `data` is passed through rather than treated as empty.
  if (payload !== null && typeof payload === "object" && "data" in payload) {
    return (payload as SuccessEnvelope<T>).data;
  }
  return payload as T;
}

/**
 * Turn an unknown thrown value into a sentence worth showing a user.
 *
 * Screens render this directly, so it must never leak a stack trace or a JSON
 * blob — a network failure is the common case on a phone and needs plain words.
 */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    // No response at all: a stopped dev server, a wrong `EXPO_PUBLIC_API_URL`,
    // or a phone with no connection. There is no code to localise from, so this
    // is handled before the code map rather than falling through to "try again".
    if (error.isUnreachable) {
      return "Tidak bisa terhubung ke server. Periksa koneksi internet kamu.";
    }
    // Localised from `code`, never from `message` — see errorMessages.ts.
    return describeApiError(error);
  }
  return "Something went wrong. Please try again.";
}
