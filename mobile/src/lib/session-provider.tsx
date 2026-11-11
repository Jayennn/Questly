import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { ApiError, loadTokens, request, setTokens } from "./api";
import { queryKeys } from "./queries";
import { clearTokens, saveTokens } from "./session";
import type { LoginResponse, TokenPair, User } from "./types";

/**
 * Who is signed in.
 *
 * This provider owns the *tokens* and the coarse auth status, not the user
 * object: the user is server state, so TanStack Query owns it and this provider
 * only seeds the cache on sign-in and clears it on sign-out. One copy, one
 * owner, and a profile update invalidates a single key.
 */

interface SessionState {
  /** "loading" while a stored session is still being checked on cold start. */
  status: "loading" | "signedOut" | "signedIn";
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const SessionContext = createContext<SessionState | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<SessionState["status"]>("loading");
  const queryClient = useQueryClient();

  useEffect(() => {
    let cancelled = false;

    async function restore() {
      const stored = await loadTokens();
      if (!stored) {
        if (!cancelled) {
          setStatus("signedOut");
        }
        return;
      }

      setTokens(stored);
      try {
        // A stored pair is only useful if it still identifies somebody, so it is
        // verified rather than trusted. This also seeds the cache, so the first
        // screen render has the user already.
        const me = await request<User>("/api/users/me/");
        queryClient.setQueryData(queryKeys.me, me);
        if (!cancelled) {
          setStatus("signedIn");
        }
      } catch (error) {
        // An expired or revoked pair is not worth showing as an error: it just
        // means this device is signed out.
        if (error instanceof ApiError && error.isUnauthenticated) {
          await clearTokens();
          setTokens(null);
        }
        if (!cancelled) {
          setStatus("signedOut");
        }
      }
    }

    void restore();
    return () => {
      cancelled = true;
    };
  }, [queryClient]);

  const signIn = useCallback(
    async (email: string, password: string) => {
      const result = await request<LoginResponse>("/api/auth/login/", {
        method: "POST",
        body: { email, password },
        authenticated: false,
      });

      await persist(result.tokens);
      queryClient.setQueryData(queryKeys.me, result.user);
      setStatus("signedIn");
    },
    [queryClient],
  );

  const signOut = useCallback(async () => {
    // Best effort: the local session is cleared even if the server call fails,
    // because somebody who asked to sign out must end up signed out.
    try {
      const tokens = await loadTokens();
      if (tokens) {
        await request<void>("/api/auth/logout/", {
          method: "POST",
          body: { refresh: tokens.refresh },
        });
      }
    } catch {
      // Ignored on purpose; see above.
    }

    await clearTokens();
    setTokens(null);
    queryClient.clear();
    setStatus("signedOut");
  }, [queryClient]);

  const value = useMemo<SessionState>(
    () => ({ status, signIn, signOut }),
    [status, signIn, signOut],
  );

  return <SessionContext value={value}>{children}</SessionContext>;
}

async function persist(tokens: TokenPair): Promise<void> {
  // The keystore write must succeed before the in-memory copy is used, or a
  // request could go out with a token a restart would lose.
  await saveTokens(tokens);
  setTokens(tokens);
}

export function useSession(): SessionState {
  const context = useContext(SessionContext);
  if (!context) {
    throw new Error("useSession must be used inside a SessionProvider");
  }
  return context;
}
