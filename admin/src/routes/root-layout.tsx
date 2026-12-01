import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { cn } from "cn";

/**
 * The shell every signed-in page renders inside.
 *
 * A layout route rather than a component each page imports: navigation stays
 * mounted across route changes, so the header does not flash and the scroll
 * position of the page body is the only thing that resets.
 *
 * The nav is the list of queues the API actually serves. Every entry is a
 * `NavLink`, so the current screen is marked without any screen saying so.
 */

const NAV = [
  { to: "/", label: "Dashboard", end: true },
  { to: "/verifications", label: "Verifications", end: false },
  { to: "/moderation", label: "Moderation", end: false },
  { to: "/users", label: "Accounts", end: false },
  { to: "/withdrawals", label: "Withdrawals", end: false },
  { to: "/audit-logs", label: "Audit log", end: false },
];

export function RootLayout() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState<string | null>(null);

  const handleSignOut = async () => {
    setSigningOut(true);
    setSignOutError(null);
    const failure = await signOut();
    setSigningOut(false);

    if (failure !== null) {
      // The local session is already gone — the token is cleared before the
      // request — so the operator is signed out either way. What they are owed is
      // the fact that the token stays valid server-side until it expires.
      setSignOutError(
        `Signed out here, but the server could not revoke the token: ${failure.message}`,
      );
      return;
    }

    void navigate("/login", { replace: true });
  };

  return (
    <div className="flex min-h-svh flex-col">
      <header className="border-b">
        <div className="mx-auto flex h-14 w-full max-w-6xl items-center gap-6 px-6">
          <Link to="/" className="text-sm font-semibold tracking-tight">
            Questly Admin
          </Link>
          <nav className="flex items-center gap-1 text-sm">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "rounded-lg px-2.5 py-1 transition-colors",
                    isActive
                      ? "bg-muted text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="text-muted-foreground">{user?.username}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void handleSignOut()}
              disabled={signingOut}
            >
              {signingOut ? "Signing out…" : "Sign out"}
            </Button>
          </div>
        </div>
      </header>

      {signOutError !== null ? (
        <div
          role="alert"
          className="border-b border-destructive/30 bg-destructive/10 px-6 py-2 text-sm text-destructive"
        >
          {signOutError}
        </div>
      ) : null}

      <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-8">
        <Outlet />
      </main>
    </div>
  );
}
