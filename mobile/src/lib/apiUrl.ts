/**
 * The origin the API client talks to.
 *
 * `EXPO_PUBLIC_API_URL` is an *origin*. `api.ts` appends the version itself, so
 * a value that already ends in it — the form a backend README prints, and the
 * form a deployment dashboard tends to hand out — would otherwise become
 * `/api/v1/api/v1`: a 404 on every request that reads like a route that moved.
 * Trimming the suffix here is what lets both spellings mean the same host.
 *
 * Pure and separate from `api.ts` because that module owns an axios instance and
 * token storage; this one is a string transform a test can call directly.
 */

/** Where the app looks when nothing is configured: the local dev server. */
export const DEFAULT_API_ORIGIN = "http://127.0.0.1:8000";

/**
 * The API version, in one place.
 *
 * The backend serves `/api/v1/` and nothing else — there is no unversioned mount
 * to fall back on, so a mismatch here fails loudly at the first request rather
 * than quietly answering from an older contract. Bumping this is the whole
 * client-side change for a v2.
 */
export const API_PREFIX = "/api/v1";

/**
 * `EXPO_PUBLIC_API_URL`, as the origin `api.ts` prefixes.
 *
 * Accepts `https://host`, `https://host/`, `https://host/api/v1` and
 * `https://host/api/v1/`; an empty or missing value is the local default rather
 * than an empty base URL, which would send every request to the app bundle.
 */
export function apiBaseUrl(raw: string | undefined): string {
  const value = (raw ?? "").trim().replace(/\/+$/, "");
  if (value === "") {
    return DEFAULT_API_ORIGIN;
  }
  if (value.endsWith(API_PREFIX)) {
    // `value === API_PREFIX` would leave "", which is not an origin — fall back
    // instead of building a URL out of nothing.
    return value.slice(0, -API_PREFIX.length) || DEFAULT_API_ORIGIN;
  }
  return value;
}
