import axios, {
  type AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from "axios";

/**
 * The only place that talks to the backend.
 *
 * Three rules from the API's contract live here so no screen repeats them:
 *
 * 1. **Every path is under `/api/v1/` and ends with a slash.** There is no
 *    unversioned mount to fall back on, so a missing version is a 404 rather
 *    than a silent downgrade. `APPEND_SLASH` can only redirect a GET, so a POST
 *    without the slash answers 500.
 * 2. **A refusal carries a code, not just a message.** `message` is English
 *    prose written for a log and may be reworded; `code` is the stable
 *    identifier a screen branches on. See `config/errors.py` in the backend.
 * 3. **Every failure is an `ApiError`.** A screen never sees an `AxiosError`,
 *    a `TypeError` from `fetch`, or a raw status number: one class, one shape,
 *    so error handling is written once.
 *
 * Callers pass a version-relative path (`/users/me/`). A v2 is one constant.
 */

export const API_PREFIX = "/api/v1";

/**
 * The base URL every request is resolved against.
 *
 * Unset (development, or a same-origin deployment behind a proxy) means the
 * relative `/api/v1` prefix, so the Vite dev proxy keeps working unchanged.
 * A cross-origin deployment such as Vercel sets `VITE_API_URL` at build time to
 * the full API base, for example
 * `https://api-production-bfdcdb3a.up.railway.app/api/v1`.
 */
const API_BASE_URL =
  import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, "") || API_PREFIX;

/** How long a request may take before it is treated as unreachable. */
const TIMEOUT_MS = 15_000;

/**
 * The bearer token, in memory only.
 *
 * Not `localStorage`: an admin token is a capability to sanction and ban, and a
 * copy that survives a tab close is a copy that survives a shared machine. The
 * session is restored by signing in again. A screen that wants persistence has
 * to decide that deliberately, here, where the token is written.
 */
let accessToken: string | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

/**
 * Called when the API refuses a request with `401`.
 *
 * Registered by the auth provider, so a session that has expired — or was
 * revoked elsewhere — ends in one place instead of leaving a console that renders
 * empty queues beside a stale name. A module-level callback rather than an import
 * because `api.ts` must not know about React.
 */
let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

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
  /** Stable identifier from the backend's `ErrorCode`; absent on a non-envelope failure. */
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

  /** True when the session is gone and the operator has to sign in again. */
  get isUnauthenticated(): boolean {
    return this.status === 401;
  }

  /** True when nothing answered: the backend is down, or the proxy target is wrong. */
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
 * Put the slash before the query, not after it.
 *
 * Appending blindly turns `?status=pending` into `?status=pending/`, which the
 * server reads as a value — a filter that silently matches nothing.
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
    // A status with no envelope: a proxy error page, a Django debug page, or a
    // route that never reached the exception handler. The status is all there is.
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

export const http = axios.create({
  // Relative by default, so the browser resolves it against whatever origin
  // serves the console and the dev proxy forwards `/api`. A deployment where
  // the console and API are on different origins sets `VITE_API_URL`.
  baseURL: API_BASE_URL,
  timeout: TIMEOUT_MS,
  headers: { Accept: "application/json" },
});

http.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

http.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    // A cancellation is not a failure. TanStack Query aborts a request when its
    // observer goes away, and turning that into an `ApiError` would show the
    // operator an error for navigating away.
    if (axios.isCancel(error)) {
      return Promise.reject(error);
    }
    if (axios.isAxiosError(error)) {
      const refusal = toApiError(error);
      if (refusal.status === 401) {
        unauthorizedHandler?.();
      }
      return Promise.reject(refusal);
    }
    return Promise.reject(new ApiError("The request could not be sent.", 0));
  },
);

/**
 * Call the API and return the payload inside the success envelope.
 *
 * A path is version-relative: pass `/users/me/`, not `/api/v1/users/me/`.
 * Query strings are better passed as `params` than pasted into the path, so
 * axios encodes them:
 *
 * ```ts
 * await request("admin/verifications/", { params: { status: "pending" } });
 * ```
 */
export async function request<T>(
  path: string,
  config: AxiosRequestConfig = {},
): Promise<T> {
  const response = await http.request<unknown>({
    ...config,
    url: withTrailingSlash(path),
  });

  const body = response.data;
  // The health probe answers `{"status":"ok"}` with no envelope, so a payload
  // without `data` is passed through rather than treated as empty.
  if (body !== null && typeof body === "object" && "data" in body) {
    return (body as SuccessEnvelope<T>).data;
  }
  return body as T;
}
