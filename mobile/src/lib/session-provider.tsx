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
  signUp: (input: SignUpInput) => Promise<void>;
  signOut: () => Promise<void>;
}

/**
 * What `POST /auth/register/` accepts, already normalised by the form.
 *
 * The phone number is E.164 by the time it gets here: the backend stores what it
 * is given, so a local `0812…` would be saved as a number nothing else on the
 * platform can dial.
 */
export interface SignUpInput {
  username: string;
  email: string;
  /** E.164, e.g. `+628123456789`. */
  phoneNumber: string;
  password: string;
}

/**
 * The account exists, but starting a session for it did not.
 *
 * Registration and login are two requests, so the second can fail on its own —
 * a dropped connection, or the login throttle. That is not a registration
 * failure: the account is real, and telling the user to fix their form would
 * send them into a duplicate-email refusal they cannot get out of. The screen
 * names this case so it can point at the login form instead.
 */
export class AccountCreatedButNotSignedIn extends Error {
  constructor(readonly reason: unknown) {
    super("The account was created, but signing in failed.");
    this.name = "AccountCreatedButNotSignedIn";
  }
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
        const me = await request<User>("/users/me/");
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
      const result = await request<LoginResponse>("/auth/login/", {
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
        await request<void>("/auth/logout/", {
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

  /**
   * Create an account, then sign in as it.
   *
   * Two calls on purpose: `POST /auth/register/` deliberately issues no tokens,
   * so one code path — `signIn` — stays responsible for starting a session. A
   * registration that fails leaves the caller signed out and nothing behind; a
   * sign-in that fails after a successful registration is reported as
   * `AccountCreatedButNotSignedIn`, because the account does exist and retrying
   * the form would only answer "that email is taken".
   */
  const signUp = useCallback(
    async (input: SignUpInput) => {
      await request<User>("/auth/register/", {
        method: "POST",
        body: {
          username: input.username,
          email: input.email,
          phone_number: input.phoneNumber,
          password: input.password,
        },
        authenticated: false,
      });
      try {
        await signIn(input.email, input.password);
      } catch (error) {
        throw new AccountCreatedButNotSignedIn(error);
      }
    },
    [signIn],
  );

  const value = useMemo<SessionState>(
    () => ({ status, signIn, signUp, signOut }),
    [status, signIn, signUp, signOut],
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
