import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { setAccessToken, setUnauthorizedHandler } from "@/lib/api";
import {
  authenticate,
  AuthContext,
  revokeSession,
  type AuthContextValue,
  type AuthSession,
} from "@/lib/auth";
import {
  clearSession,
  readSession,
  writeSession,
} from "@/lib/session-storage";

/**
 * Holds the signed-in operator for the lifetime of the tab.
 *
 * The state is one object: a `user` without its refresh token would be a session
 * that cannot be ended, and two pieces of state that can disagree is how a
 * console ends up showing a name beside a token for somebody else.
 *
 * The session is hydrated in the `useState` initializer, not in an effect. The
 * first query a guarded screen fires must already carry the token, and an effect
 * runs after that render — which is one round of 401s on every reload.
 *
 * Signing out clears the query cache as well as the credential. Without that, the
 * next operator on the same tab would see the previous one's queues until every
 * query refetched — which is exactly the window a shared machine does not have.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(() => readSession());
  const queryClient = useQueryClient();

  const endSession = useCallback(() => {
    setAccessToken(null);
    clearSession();
    setSession(null);
    queryClient.clear();
  }, [queryClient]);

  // A 401 from any request ends the session here, so an expired or revoked token
  // cannot leave a console rendering empty queues beside a stale name.
  useEffect(() => {
    setUnauthorizedHandler(endSession);
    return () => setUnauthorizedHandler(null);
  }, [endSession]);

  const signIn = useCallback(async (email: string, password: string) => {
    const next = await authenticate(email, password);
    writeSession(next);
    setSession(next);
    return next.user;
  }, []);

  const signOut = useCallback(async () => {
    const refreshToken = session?.refreshToken ?? null;
    // Cleared before the request is awaited, so a slow or failing logout cannot
    // leave the operator signed in locally while the screen says otherwise.
    endSession();

    return refreshToken === null ? null : await revokeSession(refreshToken);
  }, [endSession, session]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user: session?.user ?? null,
      signIn,
      signOut,
    }),
    [session, signIn, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
