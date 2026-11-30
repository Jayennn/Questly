import { createContext, useContext } from "react";

import { ApiError, request, setAccessToken } from "./api";
import type { AdminUser, LoginPayload } from "./types";

/**
 * The admin session, and the two calls that create and end it.
 *
 * Kept apart from the provider component so this module exports no JSX: the
 * provider lives in `auth-provider.tsx`, and Fast Refresh keeps working.
 *
 * ## Where the session lives
 *
 * The bearer token is held in memory by `api.ts` and mirrored into
 * `sessionStorage` for the duration of one tab — see `session-storage.ts` for why
 * that is the narrowest place a credential may be kept. A reload keeps the
 * operator signed in; closing the tab ends the session.
 */

export interface AuthSession {
  user: AdminUser;
  refreshToken: string;
  accessToken: string;
}

export interface AuthContextValue {
  user: AdminUser | null;
  /** Sign in, refusing an account without the `admin` role. */
  signIn: (email: string, password: string) => Promise<AdminUser>;
  /**
   * Sign out locally, and revoke the tokens server-side when possible.
   *
   * Returns the failure when revocation could not be performed, so the shell can
   * say so: the local session is gone either way, but an access token that is
   * still valid for up to an hour is a fact the operator should not have to
   * discover.
   */
  signOut: () => Promise<ApiError | null>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

/** The session, for a screen inside the guarded layout. */
export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (value === null) {
    // A screen rendered outside the provider is a wiring mistake, not a state to
    // recover from: rendering it with a null user would show an empty console.
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return value;
}

/**
 * Authenticate, and refuse an account that is not an administrator.
 *
 * The API is the authority — `IsAdmin` refuses every admin route regardless of
 * what this returns — so this check is for the operator, not for security: a
 * non-admin who signs in here would otherwise meet a 403 on the first queue with
 * no explanation. `role` comes from the login response, read from the row at
 * sign-in time.
 *
 * The token is set only after the role check, so a refused sign-in leaves no
 * credential behind.
 */
export async function authenticate(
  email: string,
  password: string,
): Promise<AuthSession> {
  const payload = await request<LoginPayload>("/auth/login/", {
    method: "POST",
    data: { email, password },
  });

  if (payload.user.role !== "admin") {
    setAccessToken(null);
    throw new ApiError("That account is not an administrator.", 403, {
      code: "PERMISSION_DENIED",
    });
  }

  setAccessToken(payload.tokens.access);
  return {
    user: payload.user,
    refreshToken: payload.tokens.refresh,
    accessToken: payload.tokens.access,
  };
}

/**
 * Revoke the refresh token server-side.
 *
 * The endpoint requires both tokens: the access token is attached by the client
 * interceptor, and the refresh token names the session to end. A failure is
 * returned rather than thrown, because the operator has to be signed out locally
 * either way.
 */
export async function revokeSession(refreshToken: string): Promise<ApiError | null> {
  try {
    await request("/auth/logout/", {
      method: "POST",
      data: { refresh: refreshToken },
    });
    return null;
  } catch (error) {
    return error instanceof ApiError
      ? error
      : new ApiError("The session could not be revoked.", 0);
  }
}
