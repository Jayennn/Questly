import { setAccessToken } from "./api";
import type { AdminUser } from "./types";

/**
 * Where a signed-in session is kept between page loads.
 *
 * **`sessionStorage`, not `localStorage`.** The token can sanction, ban and read
 * identity documents, so the question that matters is how long a copy of it
 * lives on a shared machine:
 *
 * - `localStorage` survives closing the tab, which means it survives the operator
 *   walking away from a kiosk.
 * - `sessionStorage` dies with the tab. A reload — which an operator does
 *   constantly — keeps the session, and closing the window ends it.
 *
 * So this is the narrowest persistence that still makes the console usable. The
 * credential is never written anywhere a browser keeps it past the tab, and
 * `clearSession()` is called on sign-out and on any `401`.
 *
 * The stored user is the login response's own profile, kept so a reload can
 * render the shell before the first request. It is not an authorization claim:
 * every admin route reads `role` from the row server-side, so a demoted operator
 * still sees the screens and is refused by the API.
 */

const KEY = "questly.admin.session";

export interface StoredSession {
  user: AdminUser;
  refreshToken: string;
  accessToken: string;
}

/** Read the session, and put its token back on the client. */
export function readSession(): StoredSession | null {
  try {
    const raw = window.sessionStorage.getItem(KEY);
    if (raw === null) {
      return null;
    }
    const parsed: unknown = JSON.parse(raw);
    if (!isStoredSession(parsed)) {
      window.sessionStorage.removeItem(KEY);
      return null;
    }
    // Restored here rather than in an effect: the first query a screen fires must
    // already carry the token, and an effect runs after that render.
    setAccessToken(parsed.accessToken);
    return parsed;
  } catch {
    // A storage that throws (private mode, a quota, a disabled API) is a console
    // that signs in for this tab only. That is a working console, not an error.
    return null;
  }
}

export function writeSession(session: StoredSession): void {
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify(session));
  } catch {
    // Nothing to do: the in-memory session is the one that matters.
  }
}

export function clearSession(): void {
  try {
    window.sessionStorage.removeItem(KEY);
  } catch {
    // See `writeSession`.
  }
}

/**
 * Whether a parsed value is a session this module wrote.
 *
 * Narrowed field by field rather than cast: `sessionStorage` is user-writable
 * through the devtools, so a value read back is untrusted input, and a cast here
 * would let a hand-edited entry become a typed object.
 */
function isStoredSession(value: unknown): value is StoredSession {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  if (!("user" in value) || !("refreshToken" in value) || !("accessToken" in value)) {
    return false;
  }
  const { user, refreshToken, accessToken } = value;
  if (typeof refreshToken !== "string" || typeof accessToken !== "string") {
    return false;
  }
  if (typeof user !== "object" || user === null) {
    return false;
  }
  return "username" in user && "role" in user && user.role === "admin";
}
