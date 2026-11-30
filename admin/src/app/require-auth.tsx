import { Navigate, Outlet, useLocation } from "react-router";

import { useAuth } from "@/lib/auth";

/**
 * The gate in front of every console screen.
 *
 * A layout route rather than a check inside each screen: one place decides, so a
 * new screen is protected by being a child, and there is no list of routes to
 * keep in step with the router.
 *
 * The redirect carries the path it refused, so signing in returns the operator to
 * what they asked for instead of the dashboard. `replace` matters here — a
 * history entry for a page the operator never saw would make Back land on the
 * login screen again.
 */
export function RequireAuth() {
  const { user } = useAuth();
  const location = useLocation();

  if (user === null) {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    );
  }

  return <Outlet />;
}
