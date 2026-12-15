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
import type {
  LoginResponse,
  RegisterResponse,
  TokenPair,
  User,
} from "./types";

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
  signUp: (input: SignUpInput) => Promise<RegisterResponse>;
  verifyOtp: (email: string, code: string) => Promise<void>;
  resendOtp: (email: string) => Promise<void>;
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
   * Create an account. No session is started: the backend emails a six-digit
   * code and the screen moves to `/verify-otp` with the address to verify.
   */
  const signUp = useCallback(async (input: SignUpInput) => {
    return request<RegisterResponse>("/auth/register/", {
      method: "POST",
      body: {
        username: input.username,
        email: input.email,
        phone_number: input.phoneNumber,
        password: input.password,
      },
      authenticated: false,
    });
  }, []);

  /**
   * Confirm the emailed code. A valid code answers with the same
   * `{user, tokens}` shape as login, so the session is persisted here and
   * `AuthGate` redirects to the signed-in tabs.
   */
  const verifyOtp = useCallback(
    async (email: string, code: string) => {
      const result = await request<LoginResponse>("/auth/verify-otp/", {
        method: "POST",
        body: { email, code },
        authenticated: false,
      });

      await persist(result.tokens);
      queryClient.setQueryData(queryKeys.me, result.user);
      setStatus("signedIn");
    },
    [queryClient],
  );

  const resendOtp = useCallback(async (email: string) => {
    await request<void>("/auth/resend-otp/", {
      method: "POST",
      body: { email },
      authenticated: false,
    });
  }, []);

  const value = useMemo<SessionState>(
    () => ({ status, signIn, signUp, verifyOtp, resendOtp, signOut }),
    [status, signIn, signUp, verifyOtp, resendOtp, signOut],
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
